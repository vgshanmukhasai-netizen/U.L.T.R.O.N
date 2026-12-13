import SwiftUI
import UIKit

@MainActor
final class AppState: ObservableObject {
    @Published var settings = UltronSettingsStore()
    @Published var messages: [UltronMessage] = [
        UltronMessage(
            role: .assistant,
            content: "Online, Shannu. Instant Dataset active — warming API routes now.",
            badge: "DATASET · READY"
        )
    ]
    @Published var phase: AssistantPhase = .idle
    @Published var routeState: BrainRouteState = .datasetOnly
    @Published var pcOnline: Bool = false
    @Published var unreadEmails: Int = 0
    @Published var upcomingEvents: Int = 0
    @Published var activeModel: String = "INSTANT DATASET"
    @Published var geminiError: String = ""
    @Published var batteryPercent: Int = 100
    @Published var isCharging: Bool = false
    @Published var isScreensaverDimmed: Bool = false
    @Published var customBackdropImage: UIImage? = BackdropStorage.load()
    @Published var showAssistSheet: Bool = false
    @Published var showAppsSheet: Bool = false
    @Published var showSettingsSheet: Bool = false
    @Published var quickCommandPrompt: String = ""

    let client = UltronClient()
    let voice = VoiceAssistantManager()
    let dataset = InstantDatasetEngine()
    let liveActivity = LiveActivityManager()

    private var savedBrightness: CGFloat?

    var ecoActive: Bool {
        isScreensaverDimmed || (settings.lowBatteryEcoMode && batteryPercent <= 25 && !isCharging) || ProcessInfo.processInfo.isLowPowerModeEnabled
    }

    init() {
        UIDevice.current.isBatteryMonitoringEnabled = true
        refreshBatteryState()
        NotificationCenter.default.addObserver(
            forName: UIDevice.batteryLevelDidChangeNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            Task { @MainActor [weak self] in self?.refreshBatteryState() }
        }
        NotificationCenter.default.addObserver(
            forName: UIDevice.batteryStateDidChangeNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            Task { @MainActor [weak self] in self?.refreshBatteryState() }
        }
        applyIdleTimerPolicy()
    }

    func refreshBatteryState() {
        let lvl = UIDevice.current.batteryLevel
        if lvl >= 0 {
            batteryPercent = Int((lvl * 100).rounded())
        }
        let st = UIDevice.current.batteryState
        isCharging = (st == .charging || st == .full)
        syncLiveActivity()
    }

    func applyIdleTimerPolicy() {
        UIApplication.shared.isIdleTimerDisabled = settings.alwaysOnScreensaver
    }

    func updateBackdropImage(from data: Data?) {
        guard let data, let saved = BackdropStorage.save(data: data) else { return }
        customBackdropImage = saved
        settings.backdropMode = .frostedGlass
    }

    func clearBackdropImage() {
        BackdropStorage.clear()
        customBackdropImage = nil
    }

    func syncLiveActivity() {
        guard settings.liveActivityEnabled else {
            liveActivity.stop()
            return
        }
        let statusLabel: String
        switch phase {
        case .listening: statusLabel = "LISTENING"
        case .thinking: statusLabel = "PROCESSING"
        case .speaking: statusLabel = "SPEAKING"
        case .screensaver: statusLabel = "ECO HUD"
        case .idle: statusLabel = isScreensaverDimmed ? "ECO HUD" : "READY"
        }
        liveActivity.startOrUpdate(
            operatorName: settings.operatorName,
            status: statusLabel,
            routeLabel: activeModel,
            pcOnline: pcOnline,
            batteryPercent: batteryPercent,
            unreadEmails: unreadEmails
        )
    }

    func setScreensaverDimmed(_ dimmed: Bool) {
        isScreensaverDimmed = dimmed
        guard settings.lowBatteryEcoMode else {
            restoreBrightness()
            return
        }
        if dimmed {
            if savedBrightness == nil {
                savedBrightness = UIScreen.main.brightness
            }
            UIScreen.main.brightness = 0.10
        } else {
            restoreBrightness()
        }
    }

    func restoreBrightness() {
        if let prev = savedBrightness {
            UIScreen.main.brightness = prev
            savedBrightness = nil
        }
    }

    func refreshStatus() async {
        if !settings.geminiApiKey.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !pcOnline {
            routeState = .warming
            activeModel = "WARMING API..."
        }

        let status = await client.fetchStatus(settings: settings)
        pcOnline = status.pcOnline
        unreadEmails = status.unreadEmails
        upcomingEvents = status.upcomingEvents

        if status.pcOnline {
            routeState = .pcReady
            activeModel = status.activeModel
            geminiError = ""
            syncLiveActivity()
            return
        }

        let trimmedKey = settings.geminiApiKey.trimmingCharacters(in: .whitespacesAndNewlines)
        if !trimmedKey.isEmpty {
            routeState = .warming
            activeModel = "VERIFYING GEMINI..."
            let verify = await client.verifyGeminiKey(settings: settings)
            if verify.ok {
                routeState = .geminiReady
                activeModel = verify.model.uppercased()
                geminiError = ""
            } else {
                routeState = .datasetOnly
                activeModel = "INSTANT DATASET"
                geminiError = verify.error ?? "Gemini verification failed"
            }
        } else {
            routeState = .datasetOnly
            activeModel = "INSTANT DATASET"
            geminiError = ""
        }
        syncLiveActivity()
    }

    func verifyAndShiftToGemini() async -> GeminiVerifyResult {
        routeState = .warming
        activeModel = "VERIFYING GEMINI..."
        let verify = await client.verifyGeminiKey(settings: settings)
        if verify.ok {
            routeState = .geminiReady
            activeModel = verify.model.uppercased()
            geminiError = ""
        } else {
            routeState = pcOnline ? .pcReady : .datasetOnly
            activeModel = pcOnline ? activeModel : "INSTANT DATASET"
            geminiError = verify.error ?? "Gemini verification failed."
        }
        return verify
    }

    func wakeFromScreensaverAndAssist(startListening: Bool = false) {
        setScreensaverDimmed(false)
        showAssistSheet = true
        if startListening {
            toggleVoiceCapture()
        }
    }

    private func speakReply(_ text: String) async {
        guard settings.speakResponses else {
            phase = .idle
            return
        }
        phase = .speaking
        await voice.speakWithUltronVoice(text, client: client, settings: settings) { [weak self] in
            self?.phase = .idle
        }
    }

    func toggleVoiceCapture() {
        if voice.isListening {
            voice.stopListening()
            phase = .idle
            return
        }
        setScreensaverDimmed(false)
        showAssistSheet = true
        phase = .listening
        voice.startListening(
            onPartial: { [weak self] text in
                self?.quickCommandPrompt = text
            },
            onFinal: { [weak self] spoken in
                guard let self else { return }
                self.quickCommandPrompt = ""
                Task {
                    await self.sendUserQuery(spoken, speakReply: self.settings.speakResponses)
                }
            },
            onError: { [weak self] msg in
                guard let self else { return }
                self.phase = .idle
                self.messages.append(
                    UltronMessage(role: .assistant, content: msg, badge: "VOICE · NOTICE")
                )
            }
        )
    }

    func readWhatsAppMessages() async {
        setScreensaverDimmed(false)
        showAssistSheet = true
        phase = .thinking

        let relayed = await client.fetchWhatsAppMessages(settings: settings)
        let responseText: String
        let badge: String
        if !relayed.isEmpty {
            let formatted = relayed.prefix(3).map { "\($0.sender) says: \($0.text)" }.joined(separator: "\n")
            responseText = "Latest WhatsApp messages, Shannu:\n\(formatted)"
            badge = "WHATSAPP · RELAY"
        } else if let copied = PhoneActionRouter.readCopiedMessage() {
            responseText = "Reading copied message, Shannu: \(copied)"
            badge = "WHATSAPP · CLIPBOARD"
        } else {
            responseText = "No relayed WhatsApp message yet, Shannu. Copy any WhatsApp message or use the 'Read with ULTRON' Share Shortcut and I'll speak it right away."
            badge = "WHATSAPP · READY"
        }

        messages.append(UltronMessage(role: .assistant, content: responseText, badge: badge))
        await speakReply(responseText)
    }

    func sendUserQuery(_ rawText: String, speakReply shouldSpeak: Bool = true) async {
        let cleaned = rawText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleaned.isEmpty else { return }

        setScreensaverDimmed(false)
        let norm = cleaned.lowercased().trimmingCharacters(in: .punctuationCharacters)

        if ["read whatsapp", "read my whatsapp", "read my messages", "read copied message", "whatsapp messages"].contains(norm) {
            messages.append(UltronMessage(role: .user, content: cleaned, badge: "SHANNU"))
            await readWhatsAppMessages()
            return
        }

        messages.append(UltronMessage(role: .user, content: cleaned, badge: "SHANNU"))

        if let localReply = PhoneActionRouter.tryHandleLocally(cleaned) {
            messages.append(
                UltronMessage(role: .assistant, content: localReply, badge: "IPHONE · DIRECT")
            )
            if shouldSpeak {
                await speakReply(localReply)
            } else {
                phase = .idle
            }
            return
        }

        // Strict greetings & dataset-mode replies fire instantly (<5ms); shifts cleanly to API once ready
        if let dsHit = dataset.tryReply(cleaned, routeState: routeState, operatorName: settings.operatorName) {
            messages.append(UltronMessage(role: .assistant, content: dsHit.reply, badge: dsHit.source))
            if shouldSpeak {
                await speakReply(dsHit.reply)
            } else {
                phase = .idle
            }
            return
        }

        phase = .thinking

        // 1. Try paired PC ULTRON first if configured
        if let pcReply = await client.sendViaPC(cleaned, settings: settings) {
            pcOnline = true
            routeState = .pcReady
            messages.append(pcReply)
            dataset.recordLearnedQA(question: cleaned, answer: pcReply.content)
            if shouldSpeak {
                await speakReply(pcReply.content)
            } else {
                phase = .idle
            }
            return
        }

        // 2. Shift directly to Gemini Cloud API
        let (geminiReply, geminiErr) = await client.queryGeminiDirect(cleaned, settings: settings, history: messages)
        if let geminiReply {
            routeState = .geminiReady
            activeModel = settings.geminiModel.uppercased()
            geminiError = ""
            messages.append(geminiReply)
            dataset.recordLearnedQA(question: cleaned, answer: geminiReply.content)
            if shouldSpeak {
                await speakReply(geminiReply.content)
            } else {
                phase = .idle
            }
            return
        }

        // 3. Graceful dataset fallback or exact Gemini diagnostic
        if let fallbackHit = dataset.tryReply(cleaned, routeState: routeState, operatorName: settings.operatorName, forceFallback: true) {
            messages.append(UltronMessage(role: .assistant, content: fallbackHit.reply, badge: fallbackHit.source))
            if shouldSpeak {
                await speakReply(fallbackHit.reply)
            } else {
                phase = .idle
            }
            return
        }

        let errText: String
        if let geminiErr, !settings.geminiApiKey.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            geminiError = geminiErr
            errText = "Gemini API error (\(geminiErr)). Staying on Instant Dataset — open Settings to verify your key."
        } else {
            errText = "Instant Dataset is active for offline chat & phone actions. Add a Gemini API Key (or pair your PC) in Settings so ULTRON can answer complex questions live."
        }
        messages.append(UltronMessage(role: .assistant, content: errText, badge: "DATASET · DIAGNOSTIC"))
        if shouldSpeak {
            await speakReply(errText)
        } else {
            phase = .idle
        }
    }

    func triggerSkill(_ skillId: String, label: String) async {
        setScreensaverDimmed(false)
        showAssistSheet = true
        phase = .thinking
        if let reply = await client.runSkill(skillId, fallbackLabel: label, settings: settings) {
            messages.append(reply)
            await speakReply(reply.content)
        } else {
            let msg = "Connect PC ULTRON or Gemini API in Settings to run \(label), Shannu."
            messages.append(UltronMessage(role: .assistant, content: msg, badge: "SETUP NEEDED"))
            await speakReply(msg)
        }
    }

    func handleDeepLink(_ url: URL) {
        let host = (url.host ?? "").lowercased()
        let queryItems = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? []

        switch host {
        case "assist":
            wakeFromScreensaverAndAssist(startListening: true)
        case "hud":
            setScreensaverDimmed(false)
            Task { await refreshStatus() }
        case "briefing":
            Task { await triggerSkill("skill-morning-briefing", label: "Morning Briefing") }
        case "music":
            if PhoneActionRouter.openMusic() {
                messages.append(
                    UltronMessage(role: .assistant, content: "Launching Music on your iPhone, Shannu.", badge: "IPHONE · MUSIC")
                )
            }
        case "study":
            Task { await triggerSkill("skill-study-mode", label: "Study Mode") }
        case "whatsapp":
            Task { await readWhatsAppMessages() }
        case "read":
            let sender = queryItems.first(where: { $0.name == "sender" })?.value ?? ""
            let msgText = queryItems.first(where: { $0.name == "text" })?.value ?? PhoneActionRouter.readCopiedMessage() ?? ""
            if !msgText.isEmpty {
                setScreensaverDimmed(false)
                showAssistSheet = true
                let spoken = sender.isEmpty ? "Message: \(msgText)" : "WhatsApp from \(sender): \(msgText)"
                messages.append(UltronMessage(role: .assistant, content: spoken, badge: "WHATSAPP · ULTRON"))
                Task { await speakReply(spoken) }
            } else {
                Task { await readWhatsAppMessages() }
            }
        default:
            wakeFromScreensaverAndAssist(startListening: false)
        }
    }
}

@main
struct UltronIOSApp: App {
    @StateObject private var appState = AppState()
    @Environment(\.scenePhase) private var scenePhase

    var body: some Scene {
        WindowGroup {
            MainHUDView()
                .environmentObject(appState)
                .preferredColorScheme(.dark)
                .onOpenURL { url in
                    appState.handleDeepLink(url)
                }
                .onChange(of: scenePhase) { _, newPhase in
                    if newPhase == .active {
                        appState.applyIdleTimerPolicy()
                        appState.refreshBatteryState()
                        Task { await appState.refreshStatus() }
                    } else {
                        appState.restoreBrightness()
                    }
                }
                .task {
                    appState.applyIdleTimerPolicy()
                    await appState.refreshStatus()
                }
        }
    }
}
