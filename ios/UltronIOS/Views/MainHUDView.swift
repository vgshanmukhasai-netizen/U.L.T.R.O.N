import SwiftUI

struct MainHUDView: View {
    @EnvironmentObject private var appState: AppState
    @State private var searchText: String = ""
    @State private var lastTouchAt: Date = Date()

    var body: some View {
        ZStack {
            UltronTheme.oledBlack
                .ignoresSafeArea()

            // Subtle ambient gold/crimson core aura behind OLED screen
            RadialGradient(
                gradient: Gradient(colors: [
                    UltronTheme.gold.opacity(appState.isScreensaverDimmed ? 0.04 : 0.12),
                    UltronTheme.crimson.opacity(appState.isScreensaverDimmed ? 0.02 : 0.06),
                    Color.clear,
                ]),
                center: .center,
                startRadius: 20,
                endRadius: 340
            )
            .ignoresSafeArea()

            VStack(spacing: 14) {
                // Top HUD crimson crown arc + Ask/Search pill + Settings gear
                VStack(spacing: 10) {
                    TopCrimsonArc()
                        .frame(height: 16)
                        .opacity(appState.isScreensaverDimmed ? 0.35 : 0.95)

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
                            }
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
                    .opacity(appState.isScreensaverDimmed ? 0.38 : 1.0)

                    HStack(spacing: 18) {
                        Button {
                            registerTouch()
                            appState.showSettingsSheet = true
                        } label: {
                            Image(systemName: "gearshape.fill")
                                .font(.system(size: 15))
                                .foregroundColor(UltronTheme.goldBright)
                                .padding(8)
                                .background(Circle().fill(UltronTheme.panelDark))
                                .overlay(Circle().stroke(UltronTheme.glassBorder, lineWidth: 1))
                        }

                        Button {
                            registerTouch()
                            appState.isScreensaverDimmed.toggle()
                        } label: {
                            HStack(spacing: 5) {
                                Image(systemName: appState.isScreensaverDimmed ? "sun.max.fill" : "sparkles")
                                    .font(.system(size: 11))
                                Text(appState.isScreensaverDimmed ? "SCREENSAVER" : appState.activeModel.uppercased())
                                    .font(.system(size: 10, weight: .bold, design: .monospaced))
                            }
                            .foregroundColor(UltronTheme.goldBright)
                            .padding(.horizontal, 10)
                            .padding(.vertical, 5)
                            .background(Capsule().fill(UltronTheme.panelDark))
                            .overlay(Capsule().stroke(UltronTheme.glassBorder, lineWidth: 1))
                        }
                    }
                    .opacity(appState.isScreensaverDimmed ? 0.45 : 1.0)
                }
                .padding(.top, 8)

                Spacer(minLength: 4)

                // Center ULTRON HUD Dial (matching reference image layout in Gold & Crimson)
                UltronCoreDialView(
                    phase: appState.phase,
                    audioLevel: appState.voice.audioLevel,
                    dimmed: appState.isScreensaverDimmed,
                    pcOnline: appState.pcOnline,
                    alwaysOn: appState.settings.alwaysOnScreensaver,
                    unreadEmails: appState.unreadEmails,
                    slots: radialSlots,
                    onTapCenter: {
                        registerTouch()
                        appState.wakeFromScreensaverAndAssist(startListening: true)
                    }
                )

                Spacer(minLength: 4)

                // Latest one-line live response preview when screensaver is awake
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
                    }
                    .buttonStyle(.plain)
                }

                // Bottom HUD crimson bracket + power core button
                ZStack {
                    BottomCrimsonBracket()
                        .frame(height: 26)
                        .padding(.horizontal, 60)
                        .opacity(appState.isScreensaverDimmed ? 0.35 : 0.95)

                    Button {
                        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
                        if appState.isScreensaverDimmed {
                            registerTouch()
                            appState.wakeFromScreensaverAndAssist(startListening: false)
                        } else {
                            appState.isScreensaverDimmed = true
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
                    }
                    .simultaneousGesture(
                        LongPressGesture(minimumDuration: 0.6).onEnded { _ in
                            appState.settings.alwaysOnScreensaver.toggle()
                            appState.applyIdleTimerPolicy()
                            UIImpactFeedbackGenerator(style: .heavy).impactOccurred()
                        }
                    )
                }
                .padding(.bottom, 12)
            }

            // Full-screen transparent tap catcher when dimmed in screensaver mode so any touch wakes ULTRON
            if appState.isScreensaverDimmed {
                Color.black.opacity(0.01)
                    .ignoresSafeArea()
                    .onTapGesture {
                        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
                        registerTouch()
                        appState.wakeFromScreensaverAndAssist(startListening: true)
                    }
            }
        }
        .statusBarHidden(appState.isScreensaverDimmed)
        .onReceive(Timer.publish(every: 5, on: .main, in: .common).autoconnect()) { _ in
            if appState.settings.alwaysOnScreensaver,
               !appState.showAssistSheet,
               !appState.showAppsSheet,
               !appState.showSettingsSheet,
               appState.phase == .idle,
               Date().timeIntervalSince(lastTouchAt) > appState.settings.autoDimSeconds {
                withAnimation(.easeInOut(duration: 0.6)) {
                    appState.isScreensaverDimmed = true
                }
            }
        }
        .sheet(isPresented: $appState.showAssistSheet) {
            AssistSheetView()
                .environmentObject(appState)
                .presentationDetents([.medium, .large])
                .presentationBackground(.ultraThinMaterial)
        }
        .sheet(isPresented: $appState.showAppsSheet) {
            QuickAppsSheetView()
                .environmentObject(appState)
                .presentationDetents([.medium])
                .presentationBackground(.ultraThinMaterial)
        }
        .sheet(isPresented: $appState.showSettingsSheet) {
            UltronSettingsView()
                .environmentObject(appState)
                .presentationDetents([.large])
                .presentationBackground(.ultraThinMaterial)
        }
    }

    private func registerTouch() {
        lastTouchAt = Date()
        appState.isScreensaverDimmed = false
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
            RadialSlot(id: "mail", angleDegrees: 145, icon: "envelope.fill", label: "Check Gmail", accentCrimson: false) {
                registerTouch()
                appState.showAssistSheet = true
                Task { await appState.sendUserQuery("check my gmail") }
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
            .shadow(color: UltronTheme.crimsonBright, radius: 5)
        }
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
    }
}

struct AssistSheetView: View {
    @EnvironmentObject private var appState: AppState
    @State private var draft: String = ""

    private let chips = ["Check my Gmail", "What's on my calendar?", "Study Mode", "Coding Mode", "Play Music"]

    var body: some View {
        VStack(spacing: 12) {
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    Text("U.L.T.R.O.N ASSIST")
                        .font(.system(size: 13, weight: .bold, design: .monospaced))
                        .foregroundColor(UltronTheme.goldBright)
                    Text(appState.pcOnline ? "Linked to Windows PC Command Core" : "Standalone iPhone 15 Intelligence")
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
                }
            }
            .padding(.horizontal)
            .padding(.top, 14)

            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(chips, id: \.self) { chip in
                        Button(chip) {
                            Task { await appState.sendUserQuery(chip) }
                        }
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
                                            .fill(msg.role == .user ? UltronTheme.gold.opacity(0.16) : Color.black.opacity(0.62))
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
                    .background(RoundedRectangle(cornerRadius: 12).fill(Color.black.opacity(0.7)))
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
                }
            }
            .padding(.horizontal)
            .padding(.bottom, 14)
        }
        .background(Color.black.opacity(0.88))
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
                                    .fill(Color.black.opacity(0.75))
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
                    }
                    .buttonStyle(.plain)
                }
            }

            Divider().overlay(UltronTheme.glassBorder)

            HStack(spacing: 10) {
                Button("Study Mode") {
                    dismiss()
                    Task { await appState.triggerSkill("skill-study-mode", label: "Study Mode") }
                }
                .buttonStyle(.borderedProminent)
                .tint(UltronTheme.gold)

                Button("Coding Mode") {
                    dismiss()
                    Task { await appState.triggerSkill("skill-coding-mode", label: "Coding Mode") }
                }
                .buttonStyle(.borderedProminent)
                .tint(UltronTheme.crimson)
            }
            Spacer()
        }
        .padding(.horizontal, 18)
        .background(Color.black.opacity(0.9))
    }
}

struct UltronSettingsView: View {
    @EnvironmentObject private var appState: AppState
    @Environment(\.dismiss) private var dismiss
    @State private var statusBanner: String = ""

    var body: some View {
        NavigationStack {
            Form {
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

                Section("Standalone 5G / Cellular Fallback") {
                    SecureField("Gemini API Key (when away from PC)", text: $appState.settings.geminiApiKey)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    TextField("Operator Name", text: $appState.settings.operatorName)
                }

                Section("Always-On OLED Screensaver & Voice") {
                    Toggle("Keep Screen Always-On (HUD Screensaver)", isOn: $appState.settings.alwaysOnScreensaver)
                        .onChange(of: appState.settings.alwaysOnScreensaver) { _, _ in
                            appState.applyIdleTimerPolicy()
                        }
                    VStack(alignment: .leading) {
                        Text("Auto-Dim Screensaver Delay: \(Int(appState.settings.autoDimSeconds))s")
                            .font(.subheadline)
                        Slider(value: $appState.settings.autoDimSeconds, in: 15...180, step: 15)
                            .tint(UltronTheme.gold)
                    }
                    Toggle("Speak ULTRON Replies Out Loud", isOn: $appState.settings.speakResponses)
                }

                Section("iPhone 15 Lock Screen, StandBy & Back-Tap") {
                    Text("1. StandBy / Lock Screen: Long-press Lock Screen or dock iPhone sideways while charging -> add the U.L.T.R.O.N Widget.")
                        .font(.caption)
                    Text("2. Summon From Anywhere: iPhone Settings -> Accessibility -> Touch -> Back Tap -> Double Tap -> select 'Ask ULTRON'.")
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
