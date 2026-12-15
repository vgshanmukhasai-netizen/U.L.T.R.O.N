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
    @Published var showCommandCenterSheet: Bool = false
    @Published var selectedFeatureModule: UltronFeatureModule = .launcher
    @Published var quickCommandPrompt: String = ""

    let client = UltronClient()
    let voice = VoiceAssistantManager()
    let dataset = InstantDatasetEngine()
    let liveActivity = LiveActivityManager()
    let tracker = DeviceTrackerManager()
    let comms = CommsActivityManager()
    let features = UltronFeatureStore()
    let haptics = NeuralHapticsEngine()
    let directLink = DirectLinkManager()
    let hardwareTrigger = HardwareButtonTrigger()
    let screenMirror = ScreenStreamManager()

    private var savedBrightness: CGFloat?
    private var lastStatusRefreshAt: Date = .distantPast
    private var lastVerifiedGeminiKey: String = ""
    private var lastVerifiedGeminiModel: String = ""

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
        configureHardwareAndDirectCallbacks()
        syncBroadcastExtensionConfig()
    }

    func syncBroadcastExtensionConfig() {
        UltronBroadcastConfig.save(
            pcBaseUrl: settings.pcBaseUrl,
            pcRemoteUrl: settings.pcRemoteUrl,
            pcToken: settings.pcToken
        )
    }

    func configureHardwareAndDirectCallbacks() {
        directLink.onLiveRegistry = { [weak self] snap in
            self?.tracker.applyDirectSnapshot(snap)
        }
        directLink.onRemoteCommand = { [weak self] cmdId, action, msg in
            guard let self else { return }
            if action == "ring" {
                self.playHaptic(.alert)
                let alertText = msg.isEmpty ? "Locator beacon received directly from your Windows laptop, \(self.settings.operatorName)." : msg
                self.setScreensaverDimmed(false)
                self.showTrackerSheet = true
                self.messages.append(UltronMessage(role: .assistant, content: alertText, badge: "DIRECT · LOCATOR"))
                Task {
                    await self.client.ackDeviceCommand(commandId: cmdId, settings: self.settings)
                    await self.speakReply(alertText)
                }
            }
        }
        directLink.onVoicemailSaved = { [weak self] callerName in
            self?.playHaptic(.lockOn)
            self?.messages.append(UltronMessage(role: .assistant, content: "Voicemail note from \(callerName) saved to PC Database.", badge: "VOICEMAIL · DB"))
        }
        directLink.onIphoneRemoteAction = { [weak self] action, target, text in
            self?.handleIphoneRemoteAction(action: action, target: target, text: text)
        }
        if settings.volumeButtonVoicemailTrigger {
            hardwareTrigger.start { [weak self] in
                guard let self, self.settings.volumeButtonVoicemailTrigger, !self.voice.isListening else { return }
                self.playHaptic(.alert)
                Task { await self.runOnCommandBusyScreening() }
            }
        }
    }

    func updateVolumeTriggerPolicy() {
        if settings.volumeButtonVoicemailTrigger {
            configureHardwareAndDirectCallbacks()
        } else {
            hardwareTrigger.stop()
        }
    }

    func startMirroringIphoneToPC(fps: Double = 2.0) {
        playHaptic(.lockOn)
        screenMirror.start(fps: fps) { [weak self] b64, width, height in
            guard let self else { return }
            if self.directLink.isDirectConnected {
                await self.directLink.sendIphoneFrame(base64: b64, width: width, height: height)
            } else {
                _ = await self.client.pushIphoneMirrorFrame(
                    settings: self.settings,
                    base64: b64,
                    width: width,
                    height: height
                )
            }
        }
        Task {
            _ = await self.client.setRemoteDeskSession(settings: self.settings, iphoneMirrorActive: true)
        }
    }

    func stopMirroringIphoneToPC() {
        screenMirror.stop()
        Task {
            _ = await self.client.setRemoteDeskSession(settings: self.settings, iphoneMirrorActive: false)
        }
    }

    func handleIphoneRemoteAction(action: String, target: String, text: String) {
        let act = action.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        switch act {
        case "start_mirror":
            startMirroringIphoneToPC()
        case "stop_mirror":
            stopMirroringIphoneToPC()
        case "open_whatsapp":
            _ = PhoneActionRouter.openScheme("whatsapp://")
        case "open_yt_music":
            _ = PhoneActionRouter.openMusic()
        case "open_maps":
            _ = PhoneActionRouter.openScheme("maps://")
        case "open_url":
            let clean = target.trimmingCharacters(in: .whitespacesAndNewlines)
            if let url = URL(string: clean), !clean.isEmpty {
                UIApplication.shared.open(url)
            }
        case "voice_assist":
            setScreensaverDimmed(false)
            if !voice.isListening {
                toggleVoiceCapture()
            }
        case "ring_iphone":
            playHaptic(.alert)
            voice.playBusyTone()
            setScreensaverDimmed(false)
        case "speak":
            let clean = text.trimmingCharacters(in: .whitespacesAndNewlines)
            if !clean.isEmpty {
                Task { await self.speakReply(clean) }
            }
        case "open_anydesk":
            selectedFeatureModule = .remoteDesk
            showCommandCenterSheet = true
        default:
            break
        }
    }

    func connectDirectLinkAndLiveLocation() async {
        syncBroadcastExtensionConfig()
        await directLink.connect(settings: settings)
        if directLink.isDirectConnected {
            pcOnline = true
            routeState = .pcReady
        }
        tracker.startLiveTracking { [weak self] loc, addr in
            guard let self else { return }
            Task {
                await self.directLink.sendLocationLive(
                    deviceId: self.tracker.deviceId,
                    name: self.tracker.deviceDisplayName,
                    lat: loc.coordinate.latitude,
                    lon: loc.coordinate.longitude,
                    accuracyM: loc.horizontalAccuracy,
                    address: addr,
                    batteryPercent: self.batteryPercent,
                    isCharging: self.isCharging
                )
            }
        }
    }

    func autoDiscoverAndConnectDirect() async -> String {
        if let found = await directLink.discoverPcOnLan() {
            settings.pcBaseUrl = found
            syncBroadcastExtensionConfig()
            await connectDirectLinkAndLiveLocation()
            await refreshStatus(force: true)
            return "Direct P2P linked to \(found) (\(directLink.latencyMs)ms)"
        }
        syncBroadcastExtensionConfig()
        await connectDirectLinkAndLiveLocation()
        return directLink.isDirectConnected ? "Connected directly to PC!" : "No PC beacon found on this Wi-Fi — ensure ULTRON is running on PC."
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
        let runningMission = features.activeMission?.status == "running" ? features.activeMission : nil
        liveActivity.startOrUpdate(
            operatorName: settings.operatorName,
            status: statusLabel,
            routeLabel: activeModel,
            pcOnline: pcOnline,
            batteryPercent: batteryPercent,
            unreadEmails: unreadEmails,
            missionTitle: runningMission?.goal ?? "",
            missionProgress: runningMission?.progressPercent ?? 0
        )
    }

    func playHaptic(_ pattern: NeuralHapticPattern) {
        if settings.hapticsEnabled {
            haptics.play(pattern)
        }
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

    func refreshStatus(force: Bool = false) async {
        let now = Date()
        if !force && now.timeIntervalSince(lastStatusRefreshAt) < 45.0 {
            return
        }
        lastStatusRefreshAt = now

        let trimmedKey = settings.geminiApiKey.trimmingCharacters(in: .whitespacesAndNewlines)
        if !trimmedKey.isEmpty && !pcOnline && trimmedKey != lastVerifiedGeminiKey {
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

        if !trimmedKey.isEmpty {
            if !force && trimmedKey == lastVerifiedGeminiKey && !lastVerifiedGeminiModel.isEmpty {
                routeState = .geminiReady
                activeModel = lastVerifiedGeminiModel.uppercased()
                geminiError = ""
                syncLiveActivity()
                return
            }

            routeState = .warming
            activeModel = "VERIFYING GEMINI..."
            let verify = await client.verifyGeminiKey(settings: settings)
            if verify.ok {
                lastVerifiedGeminiKey = trimmedKey
                lastVerifiedGeminiModel = verify.model
                routeState = .geminiReady
                activeModel = verify.model.uppercased()
                geminiError = ""
            } else {
                lastVerifiedGeminiKey = ""
                lastVerifiedGeminiModel = ""
                routeState = .datasetOnly
                activeModel = "INSTANT DATASET"
                geminiError = verify.error ?? "Gemini verification failed"
            }
        } else {
            lastVerifiedGeminiKey = ""
            lastVerifiedGeminiModel = ""
            routeState = .datasetOnly
            activeModel = "INSTANT DATASET"
            geminiError = ""
        }
        syncLiveActivity()
    }

    func verifyAndShiftToGemini() async -> GeminiVerifyResult {
        routeState = .warming
        activeModel = "VERIFYING GEMINI..."
        let trimmedKey = settings.geminiApiKey.trimmingCharacters(in: .whitespacesAndNewlines)
        let verify = await client.verifyGeminiKey(settings: settings)
        if verify.ok {
            lastVerifiedGeminiKey = trimmedKey
            lastVerifiedGeminiModel = verify.model
            routeState = .geminiReady
            activeModel = verify.model.uppercased()
            geminiError = ""
        } else {
            lastVerifiedGeminiKey = ""
            lastVerifiedGeminiModel = ""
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
            guard let self else { return }
            self.phase = .idle
            if self.voice.liveVoiceActive && !self.voice.isListening {
                Task { @MainActor [weak self] in
                    try? await Task.sleep(nanoseconds: 250_000_000)
                    guard let self, self.voice.liveVoiceActive else { return }
                    self.toggleVoiceCapture()
                }
            }
        }
    }

    func toggleLiveVoiceMode() {
        voice.liveVoiceActive.toggle()
        settings.liveVoiceMode = voice.liveVoiceActive
        if voice.liveVoiceActive {
            playHaptic(.protocolShift)
            if voice.isSpeaking {
                interruptAndListen()
            } else if !voice.isListening {
                toggleVoiceCapture()
            }
        } else {
            voice.stopListening()
            phase = .idle
        }
    }

    func interruptAndListen() {
        playHaptic(.lockOn)
        voice.interruptSpeaking()
        phase = .idle
        toggleVoiceCapture()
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
                await self.voice.speakWithUltronVoice(greeting, client: self.client, settings: self.settings, pcOnline: self.pcOnline) {
                    cont.resume()
                }
            }
        }
        voice.playBusyTone()

        phase = .listening
        voice.startListening(
            onPartial: { [weak self] partial in
                self?.quickCommandPrompt = partial
            },
            onFinal: { [weak self] callerMsg in
                guard let self else { return }
                self.quickCommandPrompt = ""
                let who = caller.isEmpty ? "Caller" : caller
                self.comms.addVoicemailNote(
                    caller: who,
                    phone: phone,
                    note: callerMsg,
                    source: "iphone_voicemail"
                )
                Task {
                    await self.directLink.sendVoicemailNote(caller: who, phone: phone, note: callerMsg)
                    _ = await self.client.saveVoicemailNoteToPC(
                        settings: self.settings,
                        caller: who,
                        phone: phone,
                        note: callerMsg
                    )
                    let confirm = "Voicemail note from \(who) saved to database: \(callerMsg)"
                    self.messages.append(UltronMessage(role: .assistant, content: confirm, badge: "VOICEMAIL · SAVED TO DB"))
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
                    source: "iphone_voicemail"
                )
                self.messages.append(UltronMessage(role: .assistant, content: errMsg, badge: "VOICEMAIL · LOGGED"))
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

    // MARK: - Full ULTRON OS Feature Parity Sync & Actions

    func syncAllFeatureStoresFromPC() async {
        guard pcOnline else { return }
        async let memTask = client.fetchMemoryFromPC(settings: settings)
        async let tutorTask = client.fetchTutorStatusFromPC(settings: settings)
        async let tasksTask = client.fetchTasksFromPC(settings: settings)
        async let briefingTask = client.fetchGoogleBriefingFromPC(settings: settings)
        async let sysTask = client.fetchPCTelemetry(settings: settings)
        async let continuityTask = client.fetchContinuityStatus(settings: settings)

        let (pcFacts, tutorPair, pcTasks, briefingPair, pcSys) = await (memTask, tutorTask, tasksTask, briefingTask, sysTask)
        let contSnap = await continuityTask
        let (pcLessons, pcSkills) = tutorPair
        let (pcEmails, pcEvents) = briefingPair
        for fact in pcFacts {
            features.addMemoryFact(fact)
        }
        if !pcLessons.isEmpty {
            features.tutorLessons = pcLessons
        }
        if !pcSkills.isEmpty {
            features.tutorSkills = pcSkills
        }
        if !pcTasks.isEmpty {
            features.tasks = pcTasks
        }
        features.emails = pcEmails
        features.events = pcEvents
        features.pcTelemetry = pcSys
        if let protoName = contSnap.activeProtocolName {
            features.activeProtocolName = protoName
        }
        if let actM = contSnap.activeMission {
            features.activeMission = actM
        }
        if !contSnap.missions.isEmpty {
            features.missions = contSnap.missions
        }
        features.clipboardItems = contSnap.clipboard
        syncLiveActivity()
    }

    // MARK: - Phase 17 Protocols, Missions, Universal Clipboard & Face ID Guard

    func activateProtocolEverywhere(_ protocolId: String) async -> String {
        let localProto = features.applyProtocolLocally(protocolId)
        settings.activeProtocolId = localProto.id
        switchPersonality(localProto.personalityId)
        playHaptic(.protocolShift)
        if localProto.id == "night_standby" {
            setScreensaverDimmed(true)
        }
        if pcOnline {
            let (_, msg) = await client.activateProtocolOnPC(localProto.id, settings: settings)
            return msg
        }
        return "Activated \(localProto.name) on iPhone 15."
    }

    func startMissionEverywhere(goal: String, preset: String = "custom") async -> String {
        playHaptic(.neuralPulse)
        let localPending = RemoteMissionItem(
            id: "msn_local_\(UUID().uuidString.prefix(6).lowercased())",
            goal: goal,
            preset: preset,
            status: "running",
            currentStep: 1,
            totalSteps: 4,
            progressPercent: 20,
            currentStepLabel: "Dispatching mission to ULTRON core...",
            resultSummary: ""
        )
        features.activeMission = localPending
        syncLiveActivity()

        if pcOnline, let remoteMission = await client.startMissionOnPC(goal: goal, preset: preset, settings: settings) {
            features.activeMission = remoteMission
            features.missions.insert(remoteMission, at: 0)
            syncLiveActivity()
            return "Mission dispatched to PC: \(remoteMission.goal)"
        }
        return "Mission queued on iPhone HUD: \(goal)"
    }

    func pushIphoneClipboardToPC() async -> String {
        guard let copied = PhoneActionRouter.readCopiedMessage() else {
            return "iPhone clipboard is empty — copy any text first."
        }
        playHaptic(.neuralPulse)
        let ok = await client.pushClipboardToPC(copied, settings: settings)
        let preview = SharedClipboardItem(
            id: "clip_\(UUID().uuidString.prefix(6))",
            text: copied,
            source: "iphone",
            kind: "text",
            title: String(copied.prefix(40)),
            timestamp: "Now"
        )
        features.clipboardItems.insert(preview, at: 0)
        return ok ? "Pushed iPhone clipboard to PC!" : "Saved locally — pair PC to sync."
    }

    func pullPCClipboardToIphone() async -> String {
        guard let latest = await client.fetchLatestClipboardFromPC(settings: settings) else {
            return "No synced clipboard item found on PC."
        }
        UIPasteboard.general.string = latest.text
        playHaptic(.lockOn)
        return "Copied PC clipboard to iPhone: \(latest.text)"
    }

    func lockLaptopSecurely() async -> (Bool, String) {
        if settings.requireFaceIdForSensitive {
            let verified = await BiometricGuard.authorize(reason: "Authorize ULTRON to lock your Windows laptop")
            guard verified else {
                playHaptic(.alert)
                return (false, "Face ID verification cancelled — laptop unchanged.")
            }
        }
        playHaptic(.lockOn)
        let ok = await client.lockLaptop(settings: settings)
        return (ok, ok ? "Windows laptop screen locked securely." : "Could not reach Windows laptop — verify Wi-Fi or 5G Tunnel.")
    }

    func executeSensitivePCAutomation(action: String, target: String = "") async -> (Bool, String) {
        let sensitive = (action == "lock_screen" || action == "sleep_pc")
        if sensitive && settings.requireFaceIdForSensitive {
            let verified = await BiometricGuard.authorize(reason: "Authorize ULTRON sensitive PC command: \(action)")
            guard verified else {
                playHaptic(.alert)
                return (false, "Face ID verification cancelled.")
            }
        }
        playHaptic(.lockOn)
        return await client.executePCAutomation(action: action, target: target, settings: settings)
    }

    func switchPersonality(_ id: String) {
        let persona = UltronPersonality.byId(id)
        settings.personalityId = persona.id
        if pcOnline {
            Task { _ = await client.setPersonalityOnPC(persona.id, settings: settings) }
        }
    }

    func saveMemoryFactEverywhere(_ fact: String) async {
        features.addMemoryFact(fact)
        if pcOnline {
            _ = await client.addMemoryFactToPC(fact, settings: settings)
        }
    }

    func deleteMemoryFactEverywhere(_ keyword: String) async {
        features.deleteMemoryFact(matching: keyword)
        if pcOnline {
            _ = await client.deleteMemoryFactFromPC(keyword, settings: settings)
        }
    }

    func teachLessonEverywhere(title: String, rule: String) async {
        features.addLesson(title: title, rule: rule)
        if pcOnline {
            _ = await client.addTutorLessonToPC(title: title, rule: rule, settings: settings)
        }
    }

    func runMasteryAuditEverywhere() async {
        if pcOnline, let pcReport = await client.runTutorAuditOnPC(settings: settings) {
            features.auditReportText = pcReport
        } else {
            _ = features.computeLocalMasteryAudit()
        }
    }

    func createTaskEverywhere(title: String, delayMinutes: Double) async {
        _ = features.scheduleLocalReminder(title: title, delayMinutes: delayMinutes)
        if pcOnline {
            _ = await client.createTaskOnPC(title: title, delayMinutes: delayMinutes, settings: settings)
        }
    }

    func deleteTaskEverywhere(_ id: String) async {
        features.removeTask(id)
        if pcOnline {
            _ = await client.deleteTaskOnPC(id, settings: settings)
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

        if ["show call logs", "my call logs", "recent calls", "missed calls", "show activity", "recent activities", "open activity hub", "calls and whatsapp", "show voicemails", "voicemail notes", "caller notes"].contains(norm) {
            messages.append(UltronMessage(role: .user, content: cleaned, badge: "SHANNU"))
            await syncCommsActivity()
            showActivitySheet = true
            let summaryReply = "Opening your Calls, WhatsApp & Voicemails Database, \(settings.operatorName). \(comms.voicemailCount) voicemail notes, \(comms.unreadWhatsapp) unread WhatsApp, and \(comms.missedCalls) missed calls."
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
            let (_, replyText) = await lockLaptopSecurely()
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

        // Parity 1: Personality switching
        if let persona = features.parsePersonalitySwitch(cleaned) {
            switchPersonality(persona.id)
            let reply = "Morphed neural core to \(persona.name), \(settings.operatorName). \(persona.tagline)"
            messages.append(UltronMessage(role: .assistant, content: reply, badge: "PERSONALITY · \(persona.shortLabel)"))
            if shouldSpeak { await speakReply(reply) } else { phase = .idle }
            return
        }

        // Parity 2: Permanent Memory saving
        if let fact = features.parseRememberFact(cleaned) {
            await saveMemoryFactEverywhere(fact)
            let reply = "Locked into permanent memory, \(settings.operatorName): \(fact)"
            messages.append(UltronMessage(role: .assistant, content: reply, badge: "MEMORY · SAVED"))
            if shouldSpeak { await speakReply(reply) } else { phase = .idle }
            return
        }

        // Parity 3: Tutor Lesson teaching & Mastery Audit
        if let (lTitle, lRule) = features.parseTeachLesson(cleaned) {
            await teachLessonEverywhere(title: lTitle, rule: lRule)
            let reply = "Taught and saved permanently, \(settings.operatorName): \(lRule)"
            messages.append(UltronMessage(role: .assistant, content: reply, badge: "TUTOR · LEARNED"))
            if shouldSpeak { await speakReply(reply) } else { phase = .idle }
            return
        }
        if ["run tutor audit", "tutor audit", "grade ultron", "check ultron mastery"].contains(norm) {
            await runMasteryAuditEverywhere()
            let reply = features.auditReportText
            messages.append(UltronMessage(role: .assistant, content: reply, badge: "TUTOR · AUDIT"))
            if shouldSpeak { await speakReply(reply) } else { phase = .idle }
            return
        }

        // Parity 4: Timed Reminders / Autonomous Tasks
        if let (remTitle, mins) = features.parseReminderCommand(cleaned) {
            await createTaskEverywhere(title: remTitle, delayMinutes: mins)
            let reply = "Reminder set for \(Int(mins)) minutes, \(settings.operatorName): \(remTitle)"
            messages.append(UltronMessage(role: .assistant, content: reply, badge: "TASK · SCHEDULED"))
            if shouldSpeak { await speakReply(reply) } else { phase = .idle }
            return
        }

        // Parity 5: Open any ULTRON OS Module directly by voice/text
        let moduleRoutes: [String: UltronFeatureModule] = [
            "open command center": .launcher,
            "open suite": .launcher,
            "open neural schema": .neural,
            "show neural schema": .neural,
            "open tutor": .tutor,
            "open tutor studio": .tutor,
            "open memory": .memory,
            "open vision": .vision,
            "open coding": .agents,
            "open agents": .agents,
            "open r&d": .rnd,
            "open rnd": .rnd,
            "open tasks": .tasks,
            "open remote": .automation,
            "open automation": .automation,
            "check my gmail": .briefing,
            "whats on my calendar": .briefing,
            "what's on my calendar": .briefing,
            "open monitor": .monitor,
            "system monitor": .monitor,
            "open continuity": .continuity,
            "open missions": .continuity,
            "open desk console": .desk,
            "desk console": .desk,
            "standby desk": .desk,
            "open remote desktop": .remoteDesk,
            "open anydesk": .remoteDesk,
            "remote desktop": .remoteDesk,
            "control my pc": .remoteDesk,
            "control laptop": .remoteDesk,
        ]
        if let targetMod = moduleRoutes[norm] {
            selectedFeatureModule = targetMod
            showCommandCenterSheet = true
            let reply = "Opening \(targetMod.rawValue) in ULTRON OS Suite, \(settings.operatorName)."
            messages.append(UltronMessage(role: .assistant, content: reply, badge: "SUITE · \(targetMod.rawValue.uppercased())"))
            if shouldSpeak { await speakReply(reply) } else { phase = .idle }
            return
        }
        if norm == "mirror my iphone" || norm == "mirror iphone" || norm == "start iphone mirror" {
            startMirroringIphoneToPC()
            selectedFeatureModule = .remoteDesk
            showCommandCenterSheet = true
            let reply = "Mirroring your iPhone 15 ULTRON screen to your Windows laptop now, \(settings.operatorName)."
            messages.append(UltronMessage(role: .assistant, content: reply, badge: "ANYDESK · MIRROR"))
            if shouldSpeak { await speakReply(reply) } else { phase = .idle }
            return
        }
        if norm == "stop mirroring" || norm == "stop iphone mirror" {
            stopMirroringIphoneToPC()
            let reply = "Stopped iPhone screen mirroring to PC, \(settings.operatorName)."
            messages.append(UltronMessage(role: .assistant, content: reply, badge: "ANYDESK · STOPPED"))
            if shouldSpeak { await speakReply(reply) } else { phase = .idle }
            return
        }

        // Parity 6: Voice PC Remote Controls
        let pcRemoteMap: [String: (String, String)] = [
            "volume up on pc": ("volume_up", ""),
            "volume down on pc": ("volume_down", ""),
            "mute pc": ("volume_mute", ""),
            "pause pc music": ("media_play_pause", ""),
            "next song on pc": ("media_next", ""),
        ]
        if let (act, tgt) = pcRemoteMap[norm] {
            let (_, msg) = await client.executePCAutomation(action: act, target: tgt, settings: settings)
            messages.append(UltronMessage(role: .assistant, content: msg, badge: "PC · REMOTE"))
            if shouldSpeak { await speakReply(msg) } else { phase = .idle }
            return
        }

        // Phase 17: Live Voice Mode, Protocols, Universal Clipboard & Autonomous Missions
        if norm == "start live voice" || norm == "live voice call" {
            voice.liveVoiceActive = true
            settings.liveVoiceMode = true
            playHaptic(.protocolShift)
            let reply = "Full-duplex live voice call armed, \(settings.operatorName). Speak anytime — tap Interrupt if you want to cut in."
            messages.append(UltronMessage(role: .assistant, content: reply, badge: "VOICE · LIVE CALL"))
            if shouldSpeak { await speakReply(reply) } else { phase = .idle }
            return
        }
        if norm == "stop live voice" || norm == "end live voice" {
            voice.liveVoiceActive = false
            settings.liveVoiceMode = false
            let reply = "Ended continuous live voice call, \(settings.operatorName)."
            messages.append(UltronMessage(role: .assistant, content: reply, badge: "VOICE · MANUAL"))
            if shouldSpeak { await speakReply(reply) } else { phase = .idle }
            return
        }

        let protoAliases: [String: String] = [
            "activate deep work protocol": "deep_work",
            "deep work protocol": "deep_work",
            "deep work mode": "deep_work",
            "activate study protocol": "exam_study",
            "activate exam protocol": "exam_study",
            "exam study protocol": "exam_study",
            "activate overdrive protocol": "overdrive",
            "overdrive protocol": "overdrive",
            "activate night standby": "night_standby",
            "night standby protocol": "night_standby",
        ]
        if let protoId = protoAliases[norm] {
            let msg = await activateProtocolEverywhere(protoId)
            messages.append(UltronMessage(role: .assistant, content: msg, badge: "PROTOCOL · SHIFT"))
            if shouldSpeak { await speakReply(msg) } else { phase = .idle }
            return
        }

        if norm == "send clipboard to pc" || norm == "push clipboard" {
            let msg = await pushIphoneClipboardToPC()
            messages.append(UltronMessage(role: .assistant, content: msg, badge: "CLIPBOARD · PUSH"))
            if shouldSpeak { await speakReply(msg) } else { phase = .idle }
            return
        }

        if norm == "get pc clipboard" || norm == "pull clipboard" || norm == "pull pc clipboard" {
            let msg = await pullPCClipboardToIphone()
            messages.append(UltronMessage(role: .assistant, content: msg, badge: "CLIPBOARD · PULL"))
            if shouldSpeak { await speakReply(msg) } else { phase = .idle }
            return
        }

        if norm.hasPrefix("start mission ") || norm.hasPrefix("run mission ") {
            let goal = String(cleaned.dropFirst(14)).trimmingCharacters(in: .whitespacesAndNewlines)
            let msg = await startMissionEverywhere(goal: goal.isEmpty ? "ULTRON Diagnostics" : goal)
            messages.append(UltronMessage(role: .assistant, content: msg, badge: "MISSION · DISPATCH"))
            if shouldSpeak { await speakReply(msg) } else { phase = .idle }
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

        // 2. Shift directly to Gemini Cloud API (injected with active Personality + Memory + Tutor Lessons)
        let dynamicPrompt = features.buildDynamicSystemPrompt(
            operatorName: settings.operatorName,
            personalityId: settings.personalityId
        )
        let (geminiReply, geminiErr) = await client.queryGeminiDirect(
            cleaned,
            settings: settings,
            history: messages,
            customSystemPrompt: dynamicPrompt
        )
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

        // 3. True On-Device Offline Reasoning (Math, Unit Conversions, Memory RAG) + Dataset Fallback
        if let localReasoned = dataset.tryOfflineReasoning(
            cleaned,
            memoryFacts: features.memoryFacts,
            tutorLessons: features.tutorLessons
        ) {
            messages.append(UltronMessage(role: .assistant, content: localReasoned.reply, badge: localReasoned.source))
            if shouldSpeak {
                await speakReply(localReasoned.reply)
            } else {
                phase = .idle
            }
            return
        }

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
        case "suite":
            setScreensaverDimmed(false)
            let modName = queryItems.first(where: { $0.name == "module" })?.value ?? ""
            if let matched = UltronFeatureModule.allCases.first(where: { $0.rawValue.lowercased() == modName.lowercased() }) {
                selectedFeatureModule = matched
            } else {
                selectedFeatureModule = .launcher
            }
            showCommandCenterSheet = true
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
                        Task {
                            await appState.connectDirectLinkAndLiveLocation()
                            await appState.refreshStatus()
                        }
                    } else {
                        appState.restoreBrightness()
                    }
                }
                .task {
                    appState.applyIdleTimerPolicy()
                    await appState.connectDirectLinkAndLiveLocation()
                    await appState.refreshStatus()
                }
        }
    }
}
