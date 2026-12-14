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
    @Published var showAssistSheet: Bool = false
    @Published var showAppsSheet: Bool = false
    @Published var showSettingsSheet: Bool = false
    @Published var showTrackerSheet: Bool = false
    @Published var showActivitySheet: Bool = false
    @Published var quickCommandPrompt: String = ""

    let client = UltronClient()
    let voice = VoiceAssistantManager()
    let dataset = InstantDatasetEngine()
    let liveActivity = LiveActivityManager()
    let tracker = DeviceTrackerManager()
    let comms = CommsActivityManager()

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
    }

    func applyIdleTimerPolicy() {
        UIApplication.shared.isIdleTimerDisabled = settings.alwaysOnScreensaver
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
            await syncDeviceTracking()
            await comms.syncWithPC(client: client, settings: settings)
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
        await voice.speakWithUltronVoice(text, client: client, settings: settings, pcOnline: pcOnline) { [weak self] in
            self?.phase = .idle
        }
    }

    func syncCommsActivity() async {
        if pcOnline {
            await comms.syncWithPC(client: client, settings: settings)
        }
    }

    /// Manual on-command call screening: speaks Shannu's busy greeting, plays tone, records caller message, and logs it.
    func runOnCommandBusyScreening(caller: String = "", phone: String = "") async {
        setScreensaverDimmed(false)
        showActivitySheet = true
        let greeting = comms.buildBusyGreeting(caller: caller, operatorName: settings.operatorName)
        messages.append(UltronMessage(role: .assistant, content: greeting, badge: "CALL SCREEN · ON COMMAND"))

        phase = .speaking
        await withCheckedContinuation { (cont: CheckedContinuation<Void, Never>) in
            Task { @MainActor in
                await voice.speakWithUltronVoice(greeting, client: client, settings: settings, pcOnline: pcOnline) {
                    cont.resume()
                }
            }
        }
        voice.playBusyTone()
        try? await Task.sleep(nanoseconds: 350_000_000)

        phase = .listening
        voice.startListening(
            onPartial: { [weak self] partial in
                self?.quickCommandPrompt = partial
            },
            onFinal: { [weak self] callerMsg in
                guard let self else { return }
                self.quickCommandPrompt = ""
                let who = caller.isEmpty ? "Caller" : caller
                self.comms.addCallLog(
                    caller: who,
                    phone: phone,
                    direction: "incoming",
                    status: "screened",
                    note: callerMsg,
                    source: "iphone_screen"
                )
                Task {
                    _ = await self.client.logCallToPC(
                        settings: self.settings,
                        caller: who,
                        phone: phone,
                        direction: "incoming",
                        status: "screened",
                        note: callerMsg
                    )
                    let confirm = "Message from \(who) recorded and saved: \(callerMsg)"
                    self.messages.append(UltronMessage(role: .assistant, content: confirm, badge: "CALL LOG · SAVED"))
                    await self.speakReply(confirm)
                }
            },
            onError: { [weak self] errMsg in
                guard let self else { return }
                self.phase = .idle
                let who = caller.isEmpty ? "Caller" : caller
                self.comms.addCallLog(
                    caller: who,
                    phone: phone,
                    direction: "incoming",
                    status: "busy_replied",
                    note: greeting,
                    source: "iphone_screen"
                )
                self.messages.append(UltronMessage(role: .assistant, content: errMsg, badge: "CALL SCREEN · LOGGED"))
            }
        )
    }

    func syncDeviceTracking() async {
        await tracker.syncNow(
            client: client,
            settings: settings,
            batteryPercent: batteryPercent,
            isCharging: isCharging
        ) { [weak self] ringMsg in
            guard let self else { return }
            let alertText = ringMsg.isEmpty ? "Locator beacon received from your Windows laptop, \(self.settings.operatorName)." : ringMsg
            self.setScreensaverDimmed(false)
            self.showTrackerSheet = true
            self.messages.append(UltronMessage(role: .assistant, content: alertText, badge: "TRACKER · LOCATOR PING"))
            await self.speakReply(alertText)
        }
    }

    func testUltronVoice() async {
        setScreensaverDimmed(false)
        let line = "ULTRON neural voice systems online, \(settings.operatorName). Loud and clear on your iPhone 15."
        await speakReply(line)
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

        let relayed = pcOnline ? await client.fetchWhatsAppMessages(settings: settings) : []
        let responseText: String
        let badge: String
        if !relayed.isEmpty {
            let formatted = relayed.prefix(3).map { "\($0.sender) says: \($0.text)" }.joined(separator: "\n")
            responseText = "Latest WhatsApp messages, Shannu:\n\(formatted)"
            badge = "WHATSAPP · RELAY"
            for msg in relayed.prefix(3) {
                comms.addWhatsAppEntry(sender: msg.sender, text: msg.text, source: "relay")
            }
        } else if let copied = PhoneActionRouter.readCopiedMessage() {
            responseText = "Reading copied message, Shannu: \(copied)"
            badge = "WHATSAPP · CLIPBOARD"
            comms.addWhatsAppEntry(sender: "Clipboard WhatsApp", text: copied, source: "clipboard")
            Task { _ = await client.logWhatsappToPC(settings: settings, sender: "Clipboard WhatsApp", text: copied) }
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

        if ["tell caller i am busy", "tell them i am busy", "answer busy", "screen call", "ultron handle call", "handle this call"].contains(norm) {
            messages.append(UltronMessage(role: .user, content: cleaned, badge: "SHANNU"))
            await runOnCommandBusyScreening()
            return
        }

        if ["show call logs", "my call logs", "recent calls", "missed calls", "show activity", "recent activities", "open activity hub", "calls and whatsapp"].contains(norm) {
            messages.append(UltronMessage(role: .user, content: cleaned, badge: "SHANNU"))
            await syncCommsActivity()
            showActivitySheet = true
            let summaryReply = "Opening your Calls and WhatsApp Activity Hub, \(settings.operatorName). \(comms.unreadWhatsapp) unread WhatsApp and \(comms.missedCalls) missed calls."
            messages.append(UltronMessage(role: .assistant, content: summaryReply, badge: "COMMS · HUB"))
            if shouldSpeak {
                await speakReply(summaryReply)
            } else {
                phase = .idle
            }
            return
        }

        if ["where is my laptop", "find my laptop", "track my laptop", "locate my laptop", "open tracker", "track devices", "device tracker"].contains(norm) {
            messages.append(UltronMessage(role: .user, content: cleaned, badge: "SHANNU"))
            await syncDeviceTracking()
            showTrackerSheet = true
            let replyText: String
            if let laptop = tracker.laptopDevice {
                let addr = laptop.address ?? "Local Workstation"
                let dist = tracker.distanceMeters != nil ? " (\(tracker.formattedDistanceText()))" : ""
                let batt = laptop.battery_percent != nil ? " at \(laptop.battery_percent!)% battery" : ""
                replyText = "Your laptop \(laptop.name) was tracked at \(addr)\(dist)\(batt), \(settings.operatorName)."
            } else {
                replyText = "Opening Device Tracker, \(settings.operatorName). Pair your PC URL in Settings to sync live laptop GPS & battery."
            }
            messages.append(UltronMessage(role: .assistant, content: replyText, badge: "TRACKER · LAPTOP"))
            if shouldSpeak {
                await speakReply(replyText)
            } else {
                phase = .idle
            }
            return
        }

        if ["ring my laptop", "ping my laptop", "beep my laptop", "find laptop sound"].contains(norm) {
            messages.append(UltronMessage(role: .user, content: cleaned, badge: "SHANNU"))
            let ok = await client.ringLaptop(settings: settings)
            let replyText = ok
                ? "Activating the locator beacon on your Windows laptop right now, \(settings.operatorName)."
                : "Could not reach your Windows laptop on Wi-Fi to trigger the chime, \(settings.operatorName)."
            messages.append(UltronMessage(role: .assistant, content: replyText, badge: "TRACKER · BEACON"))
            if shouldSpeak {
                await speakReply(replyText)
            } else {
                phase = .idle
            }
            return
        }

        if ["lock my laptop", "lock my pc", "lock laptop"].contains(norm) {
            messages.append(UltronMessage(role: .user, content: cleaned, badge: "SHANNU"))
            let ok = await client.lockLaptop(settings: settings)
            let replyText = ok
                ? "Windows laptop screen locked remotely, \(settings.operatorName)."
                : "Could not reach your Windows laptop to lock it — verify Wi-Fi pairing in Settings."
            messages.append(UltronMessage(role: .assistant, content: replyText, badge: "SECURITY · LOCK"))
            if shouldSpeak {
                await speakReply(replyText)
            } else {
                phase = .idle
            }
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

        // 1. Try paired PC ULTRON only if currently online (never block 5G+ waiting on LAN IP)
        if pcOnline, let pcReply = await client.sendViaPC(cleaned, settings: settings) {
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
        case "tracker":
            setScreensaverDimmed(false)
            showTrackerSheet = true
            Task { await syncDeviceTracking() }
        case "activity":
            setScreensaverDimmed(false)
            showActivitySheet = true
            Task { await syncCommsActivity() }
        case "busyscreen":
            let caller = queryItems.first(where: { $0.name == "caller" })?.value ?? ""
            let phone = queryItems.first(where: { $0.name == "phone" })?.value ?? ""
            Task { await runOnCommandBusyScreening(caller: caller, phone: phone) }
        case "logcall":
            let caller = queryItems.first(where: { $0.name == "caller" })?.value ?? "Caller"
            let phone = queryItems.first(where: { $0.name == "phone" })?.value ?? ""
            let status = queryItems.first(where: { $0.name == "status" })?.value ?? "missed"
            comms.addCallLog(caller: caller, phone: phone, direction: "incoming", status: status, source: "shortcut")
            setScreensaverDimmed(false)
            showActivitySheet = true
            Task {
                _ = await client.logCallToPC(settings: settings, caller: caller, phone: phone, direction: "incoming", status: status)
            }
        case "read":
            let sender = queryItems.first(where: { $0.name == "sender" })?.value ?? ""
            let msgText = queryItems.first(where: { $0.name == "text" })?.value ?? PhoneActionRouter.readCopiedMessage() ?? ""
            if !msgText.isEmpty {
                setScreensaverDimmed(false)
                showAssistSheet = true
                let spoken = sender.isEmpty ? "Message: \(msgText)" : "WhatsApp from \(sender): \(msgText)"
                comms.addWhatsAppEntry(sender: sender.isEmpty ? "WhatsApp" : sender, text: msgText, source: "shortcut")
                messages.append(UltronMessage(role: .assistant, content: spoken, badge: "WHATSAPP · ULTRON"))
                Task {
                    _ = await client.logWhatsappToPC(settings: settings, sender: sender.isEmpty ? "WhatsApp" : sender, text: msgText)
                    await speakReply(spoken)
                }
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
