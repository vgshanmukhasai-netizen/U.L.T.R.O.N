import SwiftUI

struct MainHUDView: View {
    @EnvironmentObject private var appState: AppState
    @State private var searchText: String = ""
    @State private var idleDimTask: Task<Void, Never>?

    var body: some View {
        ZStack {
            // Pure #000000 OLED black background for cool operation & battery efficiency
            UltronTheme.oledBlack
                .ignoresSafeArea()
                .allowsHitTesting(false)

            // Subtle static ambient gold/crimson core aura behind HUD
            RadialGradient(
                gradient: Gradient(colors: [
                    UltronTheme.gold.opacity(appState.ecoActive ? 0.03 : 0.11),
                    UltronTheme.crimson.opacity(appState.ecoActive ? 0.015 : 0.05),
                    Color.clear,
                ]),
                center: .center,
                startRadius: 20,
                endRadius: 340
            )
            .ignoresSafeArea()
            .allowsHitTesting(false)

            VStack(spacing: 14) {
                // Top HUD crimson crown arc + Ask/Search pill + Settings gear & route badge
                VStack(spacing: 10) {
                    TopCrimsonArc()
                        .frame(height: 16)
                        .opacity(appState.isScreensaverDimmed ? 0.30 : 0.95)
                        .allowsHitTesting(false)

                    HStack(spacing: 10) {
                        Image(systemName: "magnifyingglass")
                            .font(.system(size: 13, weight: .semibold))
                            .foregroundColor(UltronTheme.goldBright)

                        TextField("Search or Ask U.L.T.R.O.N...", text: $searchText)
                            .font(.system(size: 13.5, weight: .medium))
                            .foregroundColor(UltronTheme.textPrimary)
                            .tint(UltronTheme.goldBright)
                            .submitLabel(.send)
                            .onSubmit {
                                let q = searchText
                                searchText = ""
                                registerTouch()
                                appState.showAssistSheet = true
                                Task { await appState.sendUserQuery(q) }
                            }

                        if !searchText.isEmpty {
                            Button {
                                let q = searchText
                                searchText = ""
                                registerTouch()
                                appState.showAssistSheet = true
                                Task { await appState.sendUserQuery(q) }
                            } label: {
                                Image(systemName: "arrow.up.circle.fill")
                                    .font(.system(size: 18))
                                    .foregroundColor(UltronTheme.goldBright)
                                    .frame(width: 28, height: 28)
                                    .contentShape(Circle())
                            }
                            .buttonStyle(.plain)
                        }
                    }
                    .padding(.horizontal, 16)
                    .padding(.vertical, 10)
                    .background(
                        Capsule()
                            .fill(UltronTheme.panelDark)
                            .overlay(Capsule().stroke(UltronTheme.glassBorder, lineWidth: 1.2))
                    )
                    .padding(.horizontal, 32)
                    .opacity(appState.isScreensaverDimmed ? 0.32 : 1.0)

                    HStack(spacing: 12) {
                        Button {
                            registerTouch()
                            appState.showSettingsSheet = true
                        } label: {
                            Image(systemName: "gearshape.fill")
                                .font(.system(size: 15))
                                .foregroundColor(UltronTheme.goldBright)
                                .frame(width: 44, height: 44)
                                .background(Circle().fill(UltronTheme.panelDark).frame(width: 34, height: 34))
                                .overlay(Circle().stroke(UltronTheme.glassBorder, lineWidth: 1).frame(width: 34, height: 34))
                                .contentShape(Circle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("Settings")

                        Button {
                            if appState.isScreensaverDimmed {
                                registerTouch()
                            } else {
                                idleDimTask?.cancel()
                                appState.setScreensaverDimmed(true)
                            }
                        } label: {
                            HStack(spacing: 5) {
                                Image(systemName: appState.ecoActive ? "leaf.fill" : "sparkles")
                                    .font(.system(size: 11))
                                Text(appState.isScreensaverDimmed ? "ECO SCREENSAVER" : appState.activeModel.uppercased())
                                    .font(.system(size: 10, weight: .bold, design: .monospaced))
                            }
                            .foregroundColor(UltronTheme.goldBright)
                            .padding(.horizontal, 12)
                            .padding(.vertical, 7)
                            .background(Capsule().fill(UltronTheme.panelDark))
                            .overlay(Capsule().stroke(UltronTheme.glassBorder, lineWidth: 1))
                            .contentShape(Capsule())
                        }
                        .buttonStyle(.plain)
                    }
                    .opacity(appState.isScreensaverDimmed ? 0.40 : 1.0)
                }
                .padding(.top, 8)
                .zIndex(20)

                Spacer(minLength: 4)

                // Center ULTRON HUD Dial (OLED eco-aware, zero continuous animations)
                UltronCoreDialView(
                    phase: appState.phase,
                    audioLevel: appState.voice.audioLevel,
                    dimmed: appState.isScreensaverDimmed,
                    ecoActive: appState.ecoActive,
                    batteryPercent: appState.batteryPercent,
                    isCharging: appState.isCharging,
                    pcOnline: appState.pcOnline,
                    alwaysOn: appState.settings.alwaysOnScreensaver,
                    unreadEmails: appState.unreadEmails,
                    slots: radialSlots,
                    onTapCenter: {
                        registerTouch()
                        appState.wakeFromScreensaverAndAssist(startListening: true)
                    }
                )
                .zIndex(15)

                Spacer(minLength: 4)

                // Latest one-line live response preview when awake
                if !appState.isScreensaverDimmed, let last = appState.messages.last {
                    Button {
                        registerTouch()
                        appState.showAssistSheet = true
                    } label: {
                        Text(last.content)
                            .font(.system(size: 12.5, weight: .medium))
                            .foregroundColor(UltronTheme.textPrimary)
                            .lineLimit(2)
                            .multilineTextAlignment(.center)
                            .padding(.horizontal, 14)
                            .padding(.vertical, 8)
                            .frame(maxWidth: 320)
                            .background(
                                RoundedRectangle(cornerRadius: 12)
                                    .fill(UltronTheme.panelDark)
                                    .overlay(
                                        RoundedRectangle(cornerRadius: 12)
                                            .stroke(UltronTheme.glassBorder, lineWidth: 1)
                                    )
                            )
                            .contentShape(RoundedRectangle(cornerRadius: 12))
                    }
                    .buttonStyle(.plain)
                    .zIndex(20)
                }

                // Bottom HUD crimson bracket + instant tap power core button
                ZStack {
                    BottomCrimsonBracket()
                        .frame(height: 26)
                        .padding(.horizontal, 60)
                        .opacity(appState.isScreensaverDimmed ? 0.30 : 0.95)
                        .allowsHitTesting(false)

                    Button {
                        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
                        if appState.isScreensaverDimmed {
                            registerTouch()
                            appState.wakeFromScreensaverAndAssist(startListening: false)
                        } else {
                            idleDimTask?.cancel()
                            appState.setScreensaverDimmed(true)
                        }
                    } label: {
                        ZStack {
                            Circle()
                                .fill(Color.black)
                                .frame(width: 40, height: 40)
                                .overlay(
                                    Circle().stroke(
                                        appState.isScreensaverDimmed ? UltronTheme.crimsonBright : UltronTheme.goldBright,
                                        lineWidth: 1.5
                                    )
                                )
                            Image(systemName: "power")
                                .font(.system(size: 15, weight: .bold))
                                .foregroundColor(appState.isScreensaverDimmed ? UltronTheme.crimsonBright : UltronTheme.goldBright)
                        }
                        .frame(width: 46, height: 46)
                        .contentShape(Circle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Toggle OLED Eco Screensaver")
                }
                .padding(.bottom, 12)
                .zIndex(20)
            }

            // Full-screen tap catcher rendered ONLY while screensaver is dimmed so any touch wakes ULTRON
            if appState.isScreensaverDimmed {
                Color.black.opacity(0.01)
                    .ignoresSafeArea()
                    .contentShape(Rectangle())
                    .onTapGesture {
                        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
                        registerTouch()
                        appState.wakeFromScreensaverAndAssist(startListening: true)
                    }
                    .zIndex(50)
            }
        }
        .statusBarHidden(appState.isScreensaverDimmed)
        .onAppear {
            scheduleIdleDim()
        }
        .onDisappear {
            idleDimTask?.cancel()
            idleDimTask = nil
        }
        .onChange(of: appState.showAssistSheet) { _, isOpen in
            if !isOpen { scheduleIdleDim() }
        }
        .onChange(of: appState.showAppsSheet) { _, isOpen in
            if !isOpen { scheduleIdleDim() }
        }
        .onChange(of: appState.showSettingsSheet) { _, isOpen in
            if !isOpen { scheduleIdleDim() }
        }
        .sheet(isPresented: $appState.showAssistSheet) {
            AssistSheetView()
                .environmentObject(appState)
                .presentationDetents([.medium, .large])
                .presentationBackground(Color.black)
        }
        .sheet(isPresented: $appState.showAppsSheet) {
            QuickAppsSheetView()
                .environmentObject(appState)
                .presentationDetents([.medium])
                .presentationBackground(Color.black)
        }
        .sheet(isPresented: $appState.showSettingsSheet) {
            UltronSettingsView()
                .environmentObject(appState)
                .presentationDetents([.large])
                .presentationBackground(Color.black)
        }
    }

    private func registerTouch() {
        appState.setScreensaverDimmed(false)
        scheduleIdleDim()
    }

    private func scheduleIdleDim() {
        idleDimTask?.cancel()
        guard appState.settings.alwaysOnScreensaver,
              !appState.showAssistSheet,
              !appState.showAppsSheet,
              !appState.showSettingsSheet else {
            return
        }
        let delaySeconds = max(10, Int(appState.settings.autoDimSeconds))
        idleDimTask = Task {
            try? await Task.sleep(nanoseconds: UInt64(delaySeconds) * 1_000_000_000)
            guard !Task.isCancelled else { return }
            await MainActor.run {
                if appState.settings.alwaysOnScreensaver,
                   !appState.showAssistSheet,
                   !appState.showAppsSheet,
                   !appState.showSettingsSheet,
                   appState.phase == .idle,
                   !appState.isScreensaverDimmed {
                    withAnimation(.easeInOut(duration: 0.4)) {
                        appState.setScreensaverDimmed(true)
                    }
                }
            }
        }
    }

    private var radialSlots: [RadialSlot] {
        [
            RadialSlot(id: "briefing", angleDegrees: -90, icon: "alarm.fill", label: "Briefing & Calendar", accentCrimson: false) {
                registerTouch()
                Task { await appState.triggerSkill("skill-morning-briefing", label: "Morning Briefing") }
            },
            RadialSlot(id: "music", angleDegrees: -30, icon: "music.note", label: "Music", accentCrimson: false) {
                registerTouch()
                _ = PhoneActionRouter.openMusic()
            },
            RadialSlot(id: "mic", angleDegrees: 35, icon: "mic.fill", label: "Voice Assist", accentCrimson: true) {
                registerTouch()
                appState.toggleVoiceCapture()
            },
            RadialSlot(id: "apps", angleDegrees: 90, icon: "circle.grid.3x3.fill", label: "Apps & Skills", accentCrimson: false) {
                registerTouch()
                appState.showAppsSheet = true
            },
            RadialSlot(id: "whatsapp", angleDegrees: 145, icon: "message.circle.fill", label: "Read WhatsApp", accentCrimson: false) {
                registerTouch()
                Task { await appState.readWhatsAppMessages() }
            },
            RadialSlot(id: "study", angleDegrees: -145, icon: "bolt.fill", label: "Study Mode", accentCrimson: false) {
                registerTouch()
                Task { await appState.triggerSkill("skill-study-mode", label: "Study Mode") }
            },
        ]
    }
}

struct TopCrimsonArc: View {
    var body: some View {
        GeometryReader { geo in
            Path { path in
                let w = geo.size.width
                path.move(to: CGPoint(x: w * 0.24, y: 12))
                path.addQuadCurve(
                    to: CGPoint(x: w * 0.76, y: 12),
                    control: CGPoint(x: w * 0.5, y: 0)
                )
            }
            .stroke(UltronTheme.crimsonBright, style: StrokeStyle(lineWidth: 2.5, lineCap: .round))
        }
        .allowsHitTesting(false)
    }
}

struct BottomCrimsonBracket: View {
    var body: some View {
        GeometryReader { geo in
            let w = geo.size.width
            let h = geo.size.height
            Path { path in
                path.move(to: CGPoint(x: 0, y: 0))
                path.addLine(to: CGPoint(x: w * 0.14, y: h * 0.55))
                path.addLine(to: CGPoint(x: w * 0.86, y: h * 0.55))
                path.addLine(to: CGPoint(x: w, y: 0))
            }
            .stroke(UltronTheme.crimson, style: StrokeStyle(lineWidth: 1.8, lineCap: .round, lineJoin: .round))
        }
        .allowsHitTesting(false)
    }
}

struct AssistSheetView: View {
    @EnvironmentObject private var appState: AppState
    @State private var draft: String = ""

    private let chips = ["Read WhatsApp", "Check my Gmail", "What's on my calendar?", "Study Mode", "Play Music"]

    var body: some View {
        VStack(spacing: 12) {
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    Text("U.L.T.R.O.N ASSIST")
                        .font(.system(size: 13, weight: .bold, design: .monospaced))
                        .foregroundColor(UltronTheme.goldBright)
                    Text("\(appState.routeState.rawValue) · \(appState.pcOnline ? "PC Voice" : "iPhone 15")")
                        .font(.system(size: 11))
                        .foregroundColor(UltronTheme.textSecondary)
                }
                Spacer()
                Button {
                    appState.toggleVoiceCapture()
                } label: {
                    HStack(spacing: 6) {
                        Image(systemName: appState.voice.isListening ? "waveform" : "mic.fill")
                        Text(appState.voice.isListening ? "Listening" : "Speak")
                            .font(.system(size: 12, weight: .semibold))
                    }
                    .padding(.horizontal, 12)
                    .padding(.vertical, 7)
                    .background(Capsule().fill(appState.voice.isListening ? UltronTheme.crimsonBright : UltronTheme.gold))
                    .foregroundColor(.black)
                    .contentShape(Capsule())
                }
                .buttonStyle(.plain)
            }
            .padding(.horizontal)
            .padding(.top, 14)

            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(chips, id: \.self) { chip in
                        Button(chip) {
                            Task { await appState.sendUserQuery(chip) }
                        }
                        .buttonStyle(.plain)
                        .font(.system(size: 11.5, weight: .medium))
                        .padding(.horizontal, 11)
                        .padding(.vertical, 6)
                        .background(Capsule().fill(UltronTheme.panelDark))
                        .overlay(Capsule().stroke(UltronTheme.glassBorder, lineWidth: 1))
                        .foregroundColor(UltronTheme.goldBright)
                    }
                }
                .padding(.horizontal)
            }

            if !appState.quickCommandPrompt.isEmpty {
                Text("\"\(appState.quickCommandPrompt)\"")
                    .font(.system(size: 12, design: .monospaced))
                    .foregroundColor(UltronTheme.crimsonBright)
                    .padding(.horizontal)
            }

            ScrollViewReader { proxy in
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 10) {
                        ForEach(appState.messages) { msg in
                            VStack(alignment: msg.role == .user ? .trailing : .leading, spacing: 3) {
                                Text(msg.badge)
                                    .font(.system(size: 9.5, weight: .bold, design: .monospaced))
                                    .foregroundColor(msg.role == .user ? UltronTheme.goldBright : UltronTheme.crimsonBright)
                                Text(msg.content)
                                    .font(.system(size: 13.5))
                                    .foregroundColor(UltronTheme.textPrimary)
                                    .padding(10)
                                    .background(
                                        RoundedRectangle(cornerRadius: 12)
                                            .fill(msg.role == .user ? UltronTheme.gold.opacity(0.16) : Color.black.opacity(0.82))
                                            .overlay(
                                                RoundedRectangle(cornerRadius: 12)
                                                    .stroke(UltronTheme.glassBorder, lineWidth: 1)
                                            )
                                    )
                            }
                            .frame(maxWidth: .infinity, alignment: msg.role == .user ? .trailing : .leading)
                            .id(msg.id)
                        }
                    }
                    .padding(.horizontal)
                }
                .onChange(of: appState.messages.count) { _, _ in
                    if let last = appState.messages.last {
                        withAnimation { proxy.scrollTo(last.id, anchor: .bottom) }
                    }
                }
            }

            HStack(spacing: 8) {
                TextField("Ask U.L.T.R.O.N anything...", text: $draft)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 10)
                    .background(RoundedRectangle(cornerRadius: 12).fill(Color.black))
                    .overlay(RoundedRectangle(cornerRadius: 12).stroke(UltronTheme.glassBorder, lineWidth: 1))
                    .foregroundColor(UltronTheme.textPrimary)
                    .onSubmit {
                        let q = draft
                        draft = ""
                        Task { await appState.sendUserQuery(q) }
                    }

                Button {
                    let q = draft
                    draft = ""
                    Task { await appState.sendUserQuery(q) }
                } label: {
                    Image(systemName: "paperplane.fill")
                        .font(.system(size: 15, weight: .bold))
                        .padding(11)
                        .background(Circle().fill(UltronTheme.goldBright))
                        .foregroundColor(.black)
                        .contentShape(Circle())
                }
                .buttonStyle(.plain)
            }
            .padding(.horizontal)
            .padding(.bottom, 14)
        }
        .background(Color.black)
    }
}

struct QuickAppsSheetView: View {
    @EnvironmentObject private var appState: AppState
    @Environment(\.dismiss) private var dismiss

    private let columns = [GridItem(.adaptive(minimum: 84), spacing: 14)]

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("IPHONE LAUNCHPAD & SKILLS")
                .font(.system(size: 12.5, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.goldBright)
                .padding(.top, 16)

            LazyVGrid(columns: columns, spacing: 14) {
                ForEach(PhoneActionRouter.quickApps) { item in
                    Button {
                        _ = PhoneActionRouter.openScheme(item.scheme)
                        dismiss()
                    } label: {
                        VStack(spacing: 7) {
                            ZStack {
                                Circle()
                                    .fill(Color.black)
                                    .frame(width: 52, height: 52)
                                    .overlay(Circle().stroke(item.accent.opacity(0.65), lineWidth: 1.3))
                                Image(systemName: item.icon)
                                    .font(.system(size: 20))
                                    .foregroundColor(item.accent)
                            }
                            Text(item.name)
                                .font(.system(size: 11, weight: .medium))
                                .foregroundColor(UltronTheme.textPrimary)
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                }
            }

            Divider().overlay(UltronTheme.glassBorder)

            HStack(spacing: 10) {
                Button("Read WhatsApp") {
                    dismiss()
                    Task { await appState.readWhatsAppMessages() }
                }
                .buttonStyle(.borderedProminent)
                .tint(UltronTheme.gold)

                Button("Study Mode") {
                    dismiss()
                    Task { await appState.triggerSkill("skill-study-mode", label: "Study Mode") }
                }
                .buttonStyle(.borderedProminent)
                .tint(UltronTheme.crimson)
            }
            Spacer()
        }
        .padding(.horizontal, 18)
        .background(Color.black)
    }
}

struct UltronSettingsView: View {
    @EnvironmentObject private var appState: AppState
    @Environment(\.dismiss) private var dismiss
    @State private var statusBanner: String = ""
    @State private var geminiBanner: String = ""
    @State private var verifyingGemini: Bool = false

    var body: some View {
        NavigationStack {
            Form {
                Section("Gemini AI Key (Dataset -> Live API Auto-Shift)") {
                    HStack {
                        Text("Active Route")
                        Spacer()
                        Text(appState.routeState.rawValue)
                            .font(.caption.monospaced())
                            .foregroundColor(appState.routeState == .geminiReady || appState.routeState == .pcReady ? UltronTheme.goldBright : UltronTheme.crimsonBright)
                    }
                    SecureField("Paste AIza... Gemini API Key", text: $appState.settings.geminiApiKey)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    Picker("Gemini Model", selection: $appState.settings.geminiModel) {
                        Text("gemini-2.5-flash").tag("gemini-2.5-flash")
                        Text("gemini-2.0-flash").tag("gemini-2.0-flash")
                        Text("gemini-2.5-flash-lite").tag("gemini-2.5-flash-lite")
                    }
                    Button {
                        verifyingGemini = true
                        geminiBanner = ""
                        Task {
                            let res = await appState.verifyAndShiftToGemini()
                            verifyingGemini = false
                            geminiBanner = res.ok
                                ? "Verified! Shifted from Instant Dataset -> \(res.model)."
                                : (res.error ?? "Verification failed — staying on Instant Dataset.")
                        }
                    } label: {
                        Text(verifyingGemini ? "Verifying Gemini Key..." : "Connect & Verify Gemini Key")
                    }
                    .disabled(verifyingGemini)

                    if !geminiBanner.isEmpty || !appState.geminiError.isEmpty {
                        Text(geminiBanner.isEmpty ? appState.geminiError : geminiBanner)
                            .font(.caption)
                            .foregroundColor(appState.routeState == .geminiReady ? UltronTheme.goldBright : UltronTheme.crimsonBright)
                    }
                    TextField("Operator Name", text: $appState.settings.operatorName)
                }

                Section("Windows PC ULTRON Link (Wi-Fi)") {
                    TextField("PC URL (e.g. http://192.168.1.24:8765)", text: $appState.settings.pcBaseUrl)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    SecureField("Mobile Pairing Token (from PC Settings)", text: $appState.settings.pcToken)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    Button("Test PC Connection") {
                        Task {
                            await appState.refreshStatus()
                            statusBanner = appState.pcOnline
                                ? "Connected to PC ULTRON (\(appState.activeModel))."
                                : "Could not reach PC URL — check LAN IP & token."
                        }
                    }
                    if !statusBanner.isEmpty {
                        Text(statusBanner)
                            .font(.caption)
                            .foregroundColor(appState.pcOnline ? UltronTheme.goldBright : UltronTheme.crimsonBright)
                    }
                }

                Section("iPhone 15 OLED Always-On & Battery") {
                    Toggle("Use Exact PC ULTRON Voice (Edge TTS)", isOn: $appState.settings.usePcNeuralVoice)
                    Toggle("Speak ULTRON Replies Out Loud", isOn: $appState.settings.speakResponses)
                    Toggle("Keep Screen Always-On (HUD Screensaver)", isOn: $appState.settings.alwaysOnScreensaver)
                        .onChange(of: appState.settings.alwaysOnScreensaver) { _, _ in
                            appState.applyIdleTimerPolicy()
                        }
                    Toggle("Ultra-Low Battery Eco Mode (Dim + 1m OLED Tick)", isOn: $appState.settings.lowBatteryEcoMode)
                    VStack(alignment: .leading) {
                        Text("Auto-Dim Screensaver Delay: \(Int(appState.settings.autoDimSeconds))s")
                            .font(.subheadline)
                        Slider(value: $appState.settings.autoDimSeconds, in: 15...180, step: 15)
                            .tint(UltronTheme.gold)
                    }
                    Toggle("Pin ULTRON to Dynamic Island (Optional)", isOn: $appState.settings.liveActivityEnabled)
                        .onChange(of: appState.settings.liveActivityEnabled) { _, _ in
                            appState.syncLiveActivity()
                        }
                }

                Section("iPhone 15 Calls, WhatsApp & Auto-Start Setup") {
                    Text("• Auto-Start on Unlock/Dock/Back-Tap: Shortcuts app -> Automation (or Accessibility -> Touch -> Back Tap) -> run 'Start ULTRON HUD' or 'Ask ULTRON'.")
                        .font(.caption)
                    Text("• Hands-Free Answering Calls: iPhone Settings -> Accessibility -> Touch -> Call Audio Routing -> Auto-Answer Calls (set delay, e.g. 3s).")
                        .font(.caption)
                    Text("• Read WhatsApp Messages: Enable Settings -> Siri & Search -> Announce Notifications -> WhatsApp, or copy/share a message with 'Read Message with ULTRON'.")
                        .font(.caption)
                }
            }
            .navigationTitle("ULTRON iPhone 15")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
        }
    }
}
