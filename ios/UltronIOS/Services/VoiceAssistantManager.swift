import AudioToolbox
import AVFoundation
import Foundation
import Speech

private final class AudioTapThrottle: @unchecked Sendable {
    var lastEmitAt: TimeInterval = 0
}

@MainActor
final class VoiceAssistantManager: NSObject, ObservableObject, AVSpeechSynthesizerDelegate, AVAudioPlayerDelegate {
    @Published var isListening: Bool = false
    @Published var isSpeaking: Bool = false
    @Published var liveVoiceActive: Bool = false
    @Published var audioLevel: Double = 0.0
    @Published var transcript: String = ""
    @Published var activeVoiceSource: String = "READY"
    @Published var lastVoiceError: String = ""

    private let speechRecognizer = SFSpeechRecognizer(locale: Locale(identifier: "en-IN")) ?? SFSpeechRecognizer()
    private let audioEngine = AVAudioEngine()
    private let synthesizer = AVSpeechSynthesizer()
    private var audioPlayer: AVAudioPlayer?
    private var tempAudioFileUrl: URL?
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
            let throttle = AudioTapThrottle()
            inputNode.removeTap(onBus: 0)
            inputNode.installTap(onBus: 0, bufferSize: 4096, format: format) { [weak self] buffer, _ in
                req.append(buffer)
                let nowTs = Date.timeIntervalSinceReferenceDate
                guard (nowTs - throttle.lastEmitAt) >= 0.10 else { return }
                throttle.lastEmitAt = nowTs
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
        pcOnline: Bool = false,
        onFinish: (() -> Void)? = nil
    ) async {
        stopSpeaking()
        lastVoiceError = ""
        let cleaned = text.replacingOccurrences(of: "**", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleaned.isEmpty else {
            onFinish?()
            return
        }

        // Tier 1: Exact Windows PC ULTRON Edge TTS neural MP3 (only when PC is actually reachable on Wi-Fi)
        if pcOnline && settings.usePcNeuralVoice && !settings.pcBaseUrl.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            if let mp3Data = await client.synthesizeUltronVoice(cleaned, settings: settings) {
                if playAudioData(mp3Data, fileExtension: "mp3", fileTypeHint: AVFileType.mp3.rawValue, onFinish: onFinish) {
                    activeVoiceSource = "PC ULTRON NEURAL"
                    return
                }
            }
        }

        // Tier 2: Gemini 2.5 Flash Cloud Neural Voice (Charon / Fenrir / Orus) — works standalone on 5G
        if settings.useGeminiNeuralVoice && !settings.geminiApiKey.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            let (wavData, errMsg) = await client.synthesizeGeminiUltronVoice(cleaned, settings: settings)
            if let wavData,
               playAudioData(wavData, fileExtension: "wav", fileTypeHint: AVFileType.wav.rawValue, onFinish: onFinish) {
                activeVoiceSource = "GEMINI NEURAL (\(settings.geminiVoiceName.uppercased()))"
                return
            } else if let errMsg, !errMsg.isEmpty {
                lastVoiceError = errMsg
            }
        }

        // Tier 3: Offline deep male voice (explicitly excluding Siri / default female voices)
        activeVoiceSource = "OFFLINE DEEP VOICE"
        speakLocally(cleaned, onFinish: onFinish)
    }

    func playBusyTone() {
        AudioServicesPlaySystemSound(1057)
    }

    private func cleanupTempAudioFile() {
        if let url = tempAudioFileUrl {
            try? FileManager.default.removeItem(at: url)
            tempAudioFileUrl = nil
        }
    }

    private func playAudioData(
        _ data: Data,
        fileExtension: String,
        fileTypeHint: String,
        onFinish: (() -> Void)?
    ) -> Bool {
        cleanupTempAudioFile()
        let tmpUrl = FileManager.default.temporaryDirectory
            .appendingPathComponent("ultron_voice_\(UUID().uuidString).\(fileExtension)")
        do {
            try data.write(to: tmpUrl, options: .atomic)
            let session = AVAudioSession.sharedInstance()
            try session.setCategory(.playback, mode: .spokenAudio, options: [.duckOthers])
            try session.setActive(true)

            let player = try AVAudioPlayer(contentsOf: tmpUrl, fileTypeHint: fileTypeHint)
            player.delegate = self
            player.volume = 1.0
            player.prepareToPlay()
            self.tempAudioFileUrl = tmpUrl
            self.audioPlayer = player
            self.onSpeakFinish = onFinish
            self.isSpeaking = true
            if player.play() {
                return true
            }
            cleanupTempAudioFile()
            self.audioPlayer = nil
            self.isSpeaking = false
            return false
        } catch {
            try? FileManager.default.removeItem(at: tmpUrl)
            self.tempAudioFileUrl = nil
            self.audioPlayer = nil
            self.isSpeaking = false
            self.lastVoiceError = error.localizedDescription
            return false
        }
    }

    private func isSiriOrDefaultFemaleVoice(_ voice: AVSpeechSynthesisVoice) -> Bool {
        let haystack = "\(voice.name) \(voice.identifier)".lowercased()
        let blocked = ["siri", "samantha", "nicky", "karen", "moira", "tessa", "victoria", "allison", "ava", "zoe"]
        return blocked.contains(where: { haystack.contains($0) })
    }

    private func selectDeepNonSiriMaleVoice() -> AVSpeechSynthesisVoice? {
        let voices = AVSpeechSynthesisVoice.speechVoices().filter {
            $0.language.hasPrefix("en") && !isSiriOrDefaultFemaleVoice($0)
        }
        let preferredNames = ["Daniel", "Arthur", "Aaron", "Evan", "Rishi", "Gordon", "Oliver", "Alex", "Fred"]
        if let enhancedMale = voices.first(where: { v in
            (v.quality == .enhanced || v.quality == .premium)
                && (v.gender == .male || preferredNames.contains(where: { v.name.contains($0) }))
        }) {
            return enhancedMale
        }
        if let male = voices.first(where: { v in
            v.gender == .male || preferredNames.contains(where: { v.name.contains($0) })
        }) {
            return male
        }
        return voices.first ?? AVSpeechSynthesisVoice(identifier: "com.apple.speech.synthesis.voice.Alex") ?? AVSpeechSynthesisVoice(language: "en-GB")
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
        utterance.voice = selectDeepNonSiriMaleVoice()
        utterance.rate = 0.47
        utterance.pitchMultiplier = 0.72
        onSpeakFinish = onFinish
        isSpeaking = true
        synthesizer.speak(utterance)
    }

    func interruptSpeaking() {
        stopSpeaking()
    }

    func stopSpeaking() {
        if let player = audioPlayer, player.isPlaying {
            player.stop()
        }
        audioPlayer = nil
        cleanupTempAudioFile()
        if synthesizer.isSpeaking {
            synthesizer.stopSpeaking(at: .immediate)
        }
        isSpeaking = false
        onSpeakFinish = nil
    }

    nonisolated func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) {
        Task { @MainActor [weak self] in
            self?.audioPlayer = nil
            self?.cleanupTempAudioFile()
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
