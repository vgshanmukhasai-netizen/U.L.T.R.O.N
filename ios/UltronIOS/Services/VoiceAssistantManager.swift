import AVFoundation
import Foundation
import Speech

@MainActor
final class VoiceAssistantManager: NSObject, ObservableObject, AVSpeechSynthesizerDelegate, AVAudioPlayerDelegate {
    @Published var isListening: Bool = false
    @Published var isSpeaking: Bool = false
    @Published var audioLevel: Double = 0.0
    @Published var transcript: String = ""

    private let speechRecognizer = SFSpeechRecognizer(locale: Locale(identifier: "en-IN")) ?? SFSpeechRecognizer()
    private let audioEngine = AVAudioEngine()
    private let synthesizer = AVSpeechSynthesizer()
    private var audioPlayer: AVAudioPlayer?
    private var recognitionRequest: SFSpeechAudioBufferRecognitionRequest?
    private var recognitionTask: SFSpeechRecognitionTask?
    private var silenceTimer: Timer?
    private var onFinalCallback: ((String) -> Void)?
    private var onSpeakFinish: (() -> Void)?

    override init() {
        super.init()
        synthesizer.delegate = self
    }

    func startListening(
        onPartial: @escaping (String) -> Void,
        onFinal: @escaping (String) -> Void,
        onError: @escaping (String) -> Void
    ) {
        stopSpeaking()
        stopListening()
        onFinalCallback = onFinal
        transcript = ""

        SFSpeechRecognizer.requestAuthorization { [weak self] authStatus in
            Task { @MainActor [weak self] in
                guard let self else { return }
                guard authStatus == .authorized else {
                    onError("Enable Speech Recognition permission in iPhone Settings -> ULTRON.")
                    return
                }
                AVAudioApplication.requestRecordPermission { [weak self] granted in
                    Task { @MainActor [weak self] in
                        guard let self else { return }
                        guard granted else {
                            onError("Enable Microphone access in iPhone Settings -> ULTRON.")
                            return
                        }
                        self.beginAudioSession(onPartial: onPartial, onError: onError)
                    }
                }
            }
        }
    }

    private func beginAudioSession(onPartial: @escaping (String) -> Void, onError: @escaping (String) -> Void) {
        guard let recognizer = speechRecognizer, recognizer.isAvailable else {
            onError("On-device speech recognizer is temporarily unavailable.")
            return
        }

        do {
            let session = AVAudioSession.sharedInstance()
            try session.setCategory(.playAndRecord, mode: .measurement, options: [.duckOthers, .defaultToSpeaker, .allowBluetooth])
            try session.setActive(true, options: .notifyOthersOnDeactivation)

            let req = SFSpeechAudioBufferRecognitionRequest()
            req.shouldReportPartialResults = true
            self.recognitionRequest = req

            let inputNode = audioEngine.inputNode
            let format = inputNode.outputFormat(forBus: 0)
            inputNode.removeTap(onBus: 0)
            inputNode.installTap(onBus: 0, bufferSize: 1024, format: format) { [weak self] buffer, _ in
                req.append(buffer)
                guard let channel = buffer.floatChannelData?[0] else { return }
                let count = Int(buffer.frameLength)
                guard count > 0 else { return }
                var sum: Float = 0
                for i in 0..<count {
                    let s = channel[i]
                    sum += s * s
                }
                let rms = sqrt(sum / Float(count))
                let normalized = min(1.0, max(0.0, Double(rms) * 8.0))
                Task { @MainActor [weak self] in
                    self?.audioLevel = normalized
                }
            }

            audioEngine.prepare()
            try audioEngine.start()
            isListening = true
            resetSilenceTimer()

            recognitionTask = recognizer.recognitionTask(with: req) { [weak self] result, error in
                Task { @MainActor [weak self] in
                    guard let self else { return }
                    if let result {
                        let text = result.bestTranscription.formattedString
                        self.transcript = text
                        onPartial(text)
                        self.resetSilenceTimer()
                        if result.isFinal {
                            self.finalizeSpeech()
                        }
                    } else if error != nil && self.isListening {
                        self.finalizeSpeech()
                    }
                }
            }
        } catch {
            stopListening()
            onError("Could not start iPhone microphone: \(error.localizedDescription)")
        }
    }

    private func resetSilenceTimer() {
        silenceTimer?.invalidate()
        silenceTimer = Timer.scheduledTimer(withTimeInterval: 1.7, repeats: false) { [weak self] _ in
            Task { @MainActor [weak self] in
                self?.finalizeSpeech()
            }
        }
    }

    private func finalizeSpeech() {
        let spoken = transcript.trimmingCharacters(in: .whitespacesAndNewlines)
        let cb = onFinalCallback
        stopListening()
        if !spoken.isEmpty {
            cb?(spoken)
        }
    }

    func stopListening() {
        silenceTimer?.invalidate()
        silenceTimer = nil
        if audioEngine.isRunning {
            audioEngine.stop()
            audioEngine.inputNode.removeTap(onBus: 0)
        }
        recognitionRequest?.endAudio()
        recognitionRequest = nil
        recognitionTask?.cancel()
        recognitionTask = nil
        onFinalCallback = nil
        isListening = false
        audioLevel = 0.0
    }

    func speakWithUltronVoice(
        _ text: String,
        client: UltronClient,
        settings: UltronSettingsStore,
        onFinish: (() -> Void)? = nil
    ) async {
        stopSpeaking()
        let cleaned = text.replacingOccurrences(of: "**", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleaned.isEmpty else {
            onFinish?()
            return
        }

        if settings.usePcNeuralVoice && !settings.pcBaseUrl.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            if let mp3Data = await client.synthesizeUltronVoice(cleaned, settings: settings) {
                if playMp3Data(mp3Data, onFinish: onFinish) {
                    return
                }
            }
        }

        speakLocally(cleaned, onFinish: onFinish)
    }

    private func playMp3Data(_ data: Data, onFinish: (() -> Void)?) -> Bool {
        do {
            let session = AVAudioSession.sharedInstance()
            try session.setCategory(.playback, mode: .spokenAudio, options: [.duckOthers])
            try session.setActive(true)

            let player = try AVAudioPlayer(data: data)
            player.delegate = self
            player.volume = 1.0
            player.prepareToPlay()
            self.audioPlayer = player
            self.onSpeakFinish = onFinish
            self.isSpeaking = true
            return player.play()
        } catch {
            self.audioPlayer = nil
            self.isSpeaking = false
            return false
        }
    }

    private func selectBestMaleUltronVoice() -> AVSpeechSynthesisVoice? {
        let voices = AVSpeechSynthesisVoice.speechVoices().filter { $0.language.hasPrefix("en") }
        let preferredNames = ["Aaron", "Evan", "Daniel", "Arthur", "Rishi", "Gordon", "Oliver"]
        if let enhanced = voices.first(where: { v in
            v.quality == .enhanced && (v.gender == .male || preferredNames.contains(where: { v.name.contains($0) }))
        }) {
            return enhanced
        }
        if let male = voices.first(where: { v in
            v.gender == .male || preferredNames.contains(where: { v.name.contains($0) })
        }) {
            return male
        }
        return AVSpeechSynthesisVoice(language: "en-US")
    }

    func speakLocally(_ text: String, onFinish: (() -> Void)? = nil) {
        stopSpeaking()
        let cleaned = text.replacingOccurrences(of: "**", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleaned.isEmpty else {
            onFinish?()
            return
        }

        do {
            let session = AVAudioSession.sharedInstance()
            try session.setCategory(.playback, mode: .spokenAudio, options: [.duckOthers])
            try session.setActive(true)
        } catch {
            // Continue with default audio route
        }

        let utterance = AVSpeechUtterance(string: cleaned)
        utterance.voice = selectBestMaleUltronVoice()
        utterance.rate = 0.48
        utterance.pitchMultiplier = 0.78
        onSpeakFinish = onFinish
        isSpeaking = true
        synthesizer.speak(utterance)
    }

    func stopSpeaking() {
        if let player = audioPlayer, player.isPlaying {
            player.stop()
        }
        audioPlayer = nil
        if synthesizer.isSpeaking {
            synthesizer.stopSpeaking(at: .immediate)
        }
        isSpeaking = false
        onSpeakFinish = nil
    }

    nonisolated func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) {
        Task { @MainActor [weak self] in
            self?.audioPlayer = nil
            self?.isSpeaking = false
            self?.onSpeakFinish?()
            self?.onSpeakFinish = nil
        }
    }

    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        Task { @MainActor [weak self] in
            self?.isSpeaking = false
            self?.onSpeakFinish?()
            self?.onSpeakFinish = nil
        }
    }
}
