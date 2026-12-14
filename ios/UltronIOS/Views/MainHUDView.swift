import MapKit
import SwiftUI

struct MainHUDView: View {
    @EnvironmentObject private var appState: AppState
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

                    HudSearchBarView { query in
                        registerTouch()
                        appState.showAssistSheet = true
                        Task { await appState.sendUserQuery(query) }
                    }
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

                        Button {
                            registerTouch()
                            appState.showTrackerSheet = true
                        } label: {
                            HStack(spacing: 4) {
                                Image(systemName: "location.viewfinder")
                                    .font(.system(size: 11))
                                Text("TRACK")
                                    .font(.system(size: 10, weight: .bold, design: .monospaced))
                            }
                            .foregroundColor(UltronTheme.crimsonBright)
                            .padding(.horizontal, 10)
                            .padding(.vertical, 7)
                            .frame(minHeight: 44)
                            .background(Capsule().fill(UltronTheme.panelDark).frame(height: 30))
                            .overlay(Capsule().stroke(UltronTheme.crimson.opacity(0.65), lineWidth: 1).frame(height: 30))
                            .contentShape(Capsule())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("Track Devices")

                        Button {
                            registerTouch()
                            appState.showActivitySheet = true
                            Task { await appState.syncCommsActivity() }
                        } label: {
                            HStack(spacing: 4) {
                                Image(systemName: "phone.bubble.left.fill")
                                    .font(.system(size: 11))
                                Text("LOGS")
                                    .font(.system(size: 10, weight: .bold, design: .monospaced))
                            }
                            .foregroundColor(UltronTheme.goldBright)
                            .padding(.horizontal, 10)
                            .padding(.vertical, 7)
                            .frame(minHeight: 44)
                            .background(Capsule().fill(UltronTheme.panelDark).frame(height: 30))
                            .overlay(Capsule().stroke(UltronTheme.glassBorder, lineWidth: 1).frame(height: 30))
                            .contentShape(Capsule())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("Calls and WhatsApp Activity")
                    }
                    .opacity(appState.isScreensaverDimmed ? 0.40 : 1.0)
                }
                .padding(.top, 8)
                .zIndex(20)

                Spacer(minLength: 4)

                // Center ULTRON HUD Dial (OLED eco-aware, zero continuous animations)
                UltronCoreDialView(
                    phase: appState.phase,
                    audioLevel: appState.phase == .listening ? appState.voice.audioLevel : 0.0,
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
        .onChange(of: appState.showTrackerSheet) { _, isOpen in
            if !isOpen { scheduleIdleDim() }
        }
        .onChange(of: appState.showActivitySheet) { _, isOpen in
            if !isOpen { scheduleIdleDim() }
        }
        .onChange(of: appState.showCommandCenterSheet) { _, isOpen in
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
        .sheet(isPresented: $appState.showTrackerSheet) {
            DeviceTrackerSheetView()
                .environmentObject(appState)
                .presentationDetents([.large])
                .presentationBackground(Color.black)
        }
        .sheet(isPresented: $appState.showActivitySheet) {
            CommsActivitySheetView()
                .environmentObject(appState)
                .presentationDetents([.large])
                .presentationBackground(Color.black)
        }
        .sheet(isPresented: $appState.showCommandCenterSheet) {
            UltronCommandCenterView()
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
              !appState.showSettingsSheet,
              !appState.showTrackerSheet,
              !appState.showActivitySheet,
              !appState.showCommandCenterSheet else {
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
                   !appState.showTrackerSheet,
                   !appState.showActivitySheet,
                   !appState.showCommandCenterSheet,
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
            RadialSlot(id: "apps", angleDegrees: 90, icon: "circle.grid.3x3.fill", label: "ULTRON OS Suite", accentCrimson: false) {
                registerTouch()
                appState.selectedFeatureModule = .launcher
                appState.showCommandCenterSheet = true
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

private struct HudSearchBarView: View {
    let onSubmitQuery: (String) -> Void
    @State private var searchText: String = ""

    var body: some View {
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
                    onSubmitQuery(q)
                }

            if !searchText.isEmpty {
                Button {
                    let q = searchText
                    searchText = ""
                    onSubmitQuery(q)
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
                    appState.toggleLiveVoiceMode()
                } label: {
                    HStack(spacing: 4) {
                        Image(systemName: appState.voice.liveVoiceActive ? "phone.connection.fill" : "waveform.circle")
                        Text(appState.voice.liveVoiceActive ? "LIVE CALL" : "Live")
                            .font(.system(size: 11, weight: .bold, design: .monospaced))
                    }
                    .padding(.horizontal, 10)
                    .padding(.vertical, 7)
                    .background(Capsule().fill(appState.voice.liveVoiceActive ? UltronTheme.crimson : UltronTheme.panelDark))
                    .overlay(Capsule().stroke(UltronTheme.glassBorder, lineWidth: 1))
                    .foregroundColor(appState.voice.liveVoiceActive ? .white : UltronTheme.goldBright)
                    .contentShape(Capsule())
                }
                .buttonStyle(.plain)

                Button {
                    if appState.phase == .speaking {
                        appState.interruptAndListen()
                    } else {
                        appState.toggleVoiceCapture()
                    }
                } label: {
                    HStack(spacing: 6) {
                        Image(systemName: appState.phase == .speaking ? "hand.raised.fill" : (appState.voice.isListening ? "waveform" : "mic.fill"))
                        Text(appState.phase == .speaking ? "Interrupt" : (appState.voice.isListening ? "Listening" : "Speak"))
                            .font(.system(size: 12, weight: .semibold))
                    }
                    .padding(.horizontal, 12)
                    .padding(.vertical, 7)
                    .background(Capsule().fill(appState.voice.isListening || appState.phase == .speaking ? UltronTheme.crimsonBright : UltronTheme.gold))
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
                        ForEach(Array(appState.messages.suffix(40))) { msg in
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
                        proxy.scrollTo(last.id, anchor: .bottom)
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

            HStack(spacing: 8) {
                Button("WhatsApp") {
                    dismiss()
                    Task { await appState.readWhatsAppMessages() }
                }
                .buttonStyle(.borderedProminent)
                .tint(UltronTheme.gold)

                Button("Track") {
                    dismiss()
                    appState.showTrackerSheet = true
                    Task { await appState.syncDeviceTracking() }
                }
                .buttonStyle(.borderedProminent)
                .tint(Color(red: 75 / 255, green: 140 / 255, blue: 220 / 255))

                Button("Activity Hub") {
                    dismiss()
                    appState.showActivitySheet = true
                    Task { await appState.syncCommsActivity() }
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
    @State private var wallpaperBanner: String = ""
    @State private var verifyingGemini: Bool = false
    @State private var initialGeminiKey: String = ""
    @State private var initialPcUrl: String = ""
    @State private var initialPcRemoteUrl: String = ""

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
                        Text("gemini-2.0-flash-lite").tag("gemini-2.0-flash-lite")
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

                Section("Windows PC ULTRON Link (Wi-Fi + Anywhere on 5G)") {
                    TextField("PC LAN URL (e.g. http://192.168.1.24:8765)", text: $appState.settings.pcBaseUrl)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    TextField("5G Secure Tunnel URL (Tailscale / Cloudflare HTTPS)", text: $appState.settings.pcRemoteUrl)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    SecureField("Mobile Pairing Token (from PC Settings)", text: $appState.settings.pcToken)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    Button("Test PC Connection") {
                        Task {
                            await appState.refreshStatus(force: true)
                            await appState.connectDirectLinkAndLiveLocation()
                            statusBanner = appState.pcOnline
                                ? "Connected to PC ULTRON (\(appState.activeModel)) · \(appState.directLink.directStatusLabel)."
                                : "Could not reach PC URL — check LAN IP & token."
                        }
                    }
                    Button {
                        Task {
                            statusBanner = await appState.autoDiscoverAndConnectDirect()
                        }
                    } label: {
                        Label("Auto-Discover PC (Instant Direct P2P)", systemImage: "antenna.radiowaves.left.and.right")
                    }
                    Toggle("Auto Direct P2P Link (Zero-Reload)", isOn: $appState.settings.autoDirectLink)
                    Toggle("Volume Button Instant Voicemail Greeting", isOn: $appState.settings.volumeButtonVoicemailTrigger)
                        .onChange(of: appState.settings.volumeButtonVoicemailTrigger) { _, _ in
                            appState.updateVolumeTriggerPolicy()
                        }
                    if !appState.pcOnline && appState.client.isPrivateLanUrl(appState.settings.pcBaseUrl) {
                        Text("Private Wi-Fi IP detected — only reachable on the same Wi-Fi as your PC. On 5G+, Gemini AI & Cloud Neural Voice work directly without PC.")
                            .font(.caption2)
                            .foregroundColor(UltronTheme.gold)
                    }
                    if !statusBanner.isEmpty {
                        Text(statusBanner)
                            .font(.caption)
                            .foregroundColor(appState.pcOnline ? UltronTheme.goldBright : UltronTheme.crimsonBright)
                    }
                }

                Section("ULTRON Neural Voice Engine (No Siri)") {
                    HStack {
                        Text("Active Voice Source")
                        Spacer()
                        Text(appState.voice.activeVoiceSource)
                            .font(.caption.monospaced())
                            .foregroundColor(UltronTheme.goldBright)
                    }
                    Toggle("Use Exact PC ULTRON Voice (Edge TTS)", isOn: $appState.settings.usePcNeuralVoice)
                    Toggle("Use Gemini Cloud ULTRON Voice (Works on 5G)", isOn: $appState.settings.useGeminiNeuralVoice)
                    Picker("Cloud ULTRON Voice", selection: $appState.settings.geminiVoiceName) {
                        Text("Charon (Deep Calm)").tag("Charon")
                        Text("Fenrir (Commanding)").tag("Fenrir")
                        Text("Orus (Warm Deep)").tag("Orus")
                    }
                    Toggle("Speak ULTRON Replies Out Loud", isOn: $appState.settings.speakResponses)
                    Button("Test ULTRON Voice") {
                        Task { await appState.testUltronVoice() }
                    }
                    if !appState.voice.lastVoiceError.isEmpty {
                        Text(appState.voice.lastVoiceError)
                            .font(.caption)
                            .foregroundColor(UltronTheme.crimsonBright)
                    }
                }

                Section("iPhone 15 OLED Always-On & Battery") {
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
                    Toggle("Require Face ID for PC Lock / Sleep", isOn: $appState.settings.requireFaceIdForSensitive)
                    Toggle("CoreHaptics Neural Heartbeat", isOn: $appState.settings.hapticsEnabled)
                }

                Section("iPhone 15 Calls, WhatsApp & Auto-Start Setup") {
                    Text("• On-Command Call Screening ONLY: ULTRON never answers calls on its own. Answer on speaker (or say 'tell caller I am busy' / tap Busy Greeting in LOGS) to play Shannu's busy message and record their reply.")
                        .font(.caption)
                    Text("• Call Back / Log Call: Use LOGS -> Call Logs or the 'Log Call to ULTRON' Shortcut so recent calls & WhatsApp appear across both iPhone 15 and PC.")
                        .font(.caption)
                    Text("• Read WhatsApp Messages: Copy/share a message with 'Read Message with ULTRON' or tap Read Aloud inside LOGS.")
                        .font(.caption)
                    Text("• Auto-Start on Unlock/Dock/Back-Tap: Shortcuts app -> Automation (or Accessibility -> Touch -> Back Tap) -> run 'Start ULTRON HUD'.")
                        .font(.caption)
                }

                Section("Home Screen & Lock Screen Wallpaper") {
                    Button {
                        Task {
                            let img = WallpaperGenerator.generateHomeScreenWallpaper()
                            let (_, msg) = await WallpaperGenerator.saveImageToPhotos(img)
                            wallpaperBanner = msg
                        }
                    } label: {
                        Label("Save Seamless Home Screen Wallpaper", systemImage: "iphone")
                    }

                    Button {
                        Task {
                            let img = WallpaperGenerator.generateLockScreenWallpaper()
                            let (_, msg) = await WallpaperGenerator.saveImageToPhotos(img)
                            wallpaperBanner = msg
                        }
                    } label: {
                        Label("Save Matching Lock Screen Wallpaper", systemImage: "lock.iphone")
                    }

                    if !wallpaperBanner.isEmpty {
                        Text(wallpaperBanner)
                            .font(.caption)
                            .foregroundColor(UltronTheme.goldBright)
                    }

                    Text("Set the saved black wallpaper on your Home Screen, then long-press Home Screen -> + -> U.L.T.R.O.N HUD (Large) so the interactive AI dial blends invisibly into your wallpaper.")
                        .font(.caption)
                        .foregroundColor(.secondary)
                }
            }
            .navigationTitle("ULTRON iPhone 15")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
            .onAppear {
                initialGeminiKey = appState.settings.geminiApiKey
                initialPcUrl = appState.settings.pcBaseUrl
                initialPcRemoteUrl = appState.settings.pcRemoteUrl
            }
            .onDisappear {
                if appState.settings.geminiApiKey != initialGeminiKey || appState.settings.pcBaseUrl != initialPcUrl || appState.settings.pcRemoteUrl != initialPcRemoteUrl {
                    Task { await appState.refreshStatus(force: true) }
                }
            }
        }
    }
}

struct DeviceTrackerSheetView: View {
    @EnvironmentObject private var appState: AppState
    @Environment(\.dismiss) private var dismiss
    @State private var cameraPosition: MapCameraPosition = .automatic
    @State private var actionNotice: String = ""

    private var laptopCoord: CLLocationCoordinate2D? {
        guard let lat = appState.tracker.laptopDevice?.lat,
              let lon = appState.tracker.laptopDevice?.lon else { return nil }
        return CLLocationCoordinate2D(latitude: lat, longitude: lon)
    }

    private var phoneCoord: CLLocationCoordinate2D? {
        guard let lat = appState.tracker.phoneDevice?.lat,
              let lon = appState.tracker.phoneDevice?.lon else { return nil }
        return CLLocationCoordinate2D(latitude: lat, longitude: lon)
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 14) {
                    // Distance + Status Header
                    HStack {
                        VStack(alignment: .leading, spacing: 3) {
                            HStack(spacing: 6) {
                                Text("IPHONE 15 <-> WINDOWS LAPTOP")
                                    .font(.system(size: 11, weight: .bold, design: .monospaced))
                                    .foregroundColor(UltronTheme.goldBright)
                                Text(appState.directLink.isDirectConnected ? "LIVE P2P" : "STANDBY")
                                    .font(.system(size: 8.5, weight: .bold, design: .monospaced))
                                    .padding(.horizontal, 6)
                                    .padding(.vertical, 2)
                                    .background(Capsule().fill(appState.directLink.isDirectConnected ? Color.green.opacity(0.24) : UltronTheme.panelDark))
                                    .foregroundColor(appState.directLink.isDirectConnected ? .green : UltronTheme.crimsonBright)
                            }
                            Text(appState.tracker.formattedDistanceText())
                                .font(.system(size: 17, weight: .bold))
                                .foregroundColor(UltronTheme.textPrimary)
                            Text(appState.tracker.liveTrackingActive ? "\(appState.directLink.directStatusLabel) · Auto-Updating (0-Reload)" : appState.tracker.statusText)
                                .font(.system(size: 11.5))
                                .foregroundColor(UltronTheme.textSecondary)
                        }
                        Spacer()
                        Button {
                            Task { await appState.syncDeviceTracking() }
                        } label: {
                            HStack(spacing: 5) {
                                Image(systemName: "arrow.triangle.2.circlepath")
                                Text(appState.tracker.isSyncing ? "Syncing..." : "Sync Now")
                                    .font(.system(size: 12, weight: .semibold))
                            }
                            .padding(.horizontal, 12)
                            .padding(.vertical, 8)
                            .background(Capsule().fill(UltronTheme.gold))
                            .foregroundColor(.black)
                            .contentShape(Capsule())
                        }
                        .buttonStyle(.plain)
                        .disabled(appState.tracker.isSyncing)
                    }
                    .padding(14)
                    .background(RoundedRectangle(cornerRadius: 14).fill(UltronTheme.panelDark))
                    .overlay(RoundedRectangle(cornerRadius: 14).stroke(UltronTheme.glassBorder, lineWidth: 1))

                    // Native MapKit Live Map
                    if laptopCoord != nil || phoneCoord != nil {
                        Map(position: $cameraPosition) {
                            if let laptopCoord {
                                Marker(appState.tracker.laptopDevice?.name ?? "Windows Laptop", systemImage: "laptopcomputer", coordinate: laptopCoord)
                                    .tint(.orange)
                            }
                            if let phoneCoord {
                                Marker(appState.tracker.phoneDevice?.name ?? "iPhone 15", systemImage: "iphone", coordinate: phoneCoord)
                                    .tint(.red)
                            }
                        }
                        .frame(height: 220)
                        .clipShape(RoundedRectangle(cornerRadius: 14))
                        .overlay(RoundedRectangle(cornerRadius: 14).stroke(UltronTheme.glassBorder, lineWidth: 1))
                    } else {
                        VStack(spacing: 8) {
                            Image(systemName: "location.slash")
                                .font(.system(size: 24))
                                .foregroundColor(UltronTheme.gold)
                            Text("Waiting for GPS coordinates. Tap Sync Now and allow Location Access while using ULTRON.")
                                .font(.caption)
                                .foregroundColor(UltronTheme.textSecondary)
                                .multilineTextAlignment(.center)
                        }
                        .frame(maxWidth: .infinity)
                        .padding(20)
                        .background(RoundedRectangle(cornerRadius: 14).fill(UltronTheme.panelDark))
                        .overlay(RoundedRectangle(cornerRadius: 14).stroke(UltronTheme.glassBorder, lineWidth: 1))
                    }

                    // Device Telemetry Cards
                    deviceTelemetryCard(
                        title: appState.tracker.laptopDevice?.name ?? "Windows Laptop (Not synced yet)",
                        icon: "laptopcomputer",
                        accent: UltronTheme.goldBright,
                        info: appState.tracker.laptopDevice
                    )

                    deviceTelemetryCard(
                        title: appState.tracker.phoneDevice?.name ?? "Shannu's iPhone 15",
                        icon: "iphone",
                        accent: UltronTheme.crimsonBright,
                        info: appState.tracker.phoneDevice
                    )

                    if !actionNotice.isEmpty {
                        Text(actionNotice)
                            .font(.caption)
                            .foregroundColor(UltronTheme.goldBright)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }

                    // Bidirectional Action Controls
                    VStack(spacing: 10) {
                        HStack(spacing: 10) {
                            Button {
                                Task {
                                    let ok = await appState.client.ringLaptop(settings: appState.settings)
                                    actionNotice = ok
                                        ? "Ring beacon & voice alert triggered on your Windows laptop!"
                                        : "Could not reach Windows laptop — verify Wi-Fi PC URL in Settings."
                                }
                            } label: {
                                Label("Ring My Laptop", systemImage: "bell.and.waves.left.and.right.fill")
                                    .font(.system(size: 13, weight: .semibold))
                                    .frame(maxWidth: .infinity)
                                    .padding(.vertical, 11)
                                    .background(RoundedRectangle(cornerRadius: 12).fill(UltronTheme.gold))
                                    .foregroundColor(.black)
                                    .contentShape(RoundedRectangle(cornerRadius: 12))
                            }
                            .buttonStyle(.plain)

                            Button {
                                if !appState.tracker.openLaptopInAppleMaps() {
                                    actionNotice = "No laptop coordinates available yet — sync while laptop is online first."
                                }
                            } label: {
                                Label("Apple Maps", systemImage: "map.fill")
                                    .font(.system(size: 13, weight: .semibold))
                                    .frame(maxWidth: .infinity)
                                    .padding(.vertical, 11)
                                    .background(RoundedRectangle(cornerRadius: 12).fill(UltronTheme.panelDark))
                                    .overlay(RoundedRectangle(cornerRadius: 12).stroke(UltronTheme.glassBorder, lineWidth: 1))
                                    .foregroundColor(UltronTheme.goldBright)
                                    .contentShape(RoundedRectangle(cornerRadius: 12))
                            }
                            .buttonStyle(.plain)
                        }

                        Button {
                            Task {
                                let (_, msg) = await appState.lockLaptopSecurely()
                                actionNotice = msg
                            }
                        } label: {
                            Label("Lock My Windows Laptop", systemImage: "lock.fill")
                                .font(.system(size: 13, weight: .semibold))
                                .frame(maxWidth: .infinity)
                                .padding(.vertical, 11)
                                .background(RoundedRectangle(cornerRadius: 12).fill(UltronTheme.crimson.opacity(0.25)))
                                .overlay(RoundedRectangle(cornerRadius: 12).stroke(UltronTheme.crimsonBright, lineWidth: 1))
                                .foregroundColor(UltronTheme.crimsonBright)
                                .contentShape(RoundedRectangle(cornerRadius: 12))
                        }
                        .buttonStyle(.plain)
                    }
                }
                .padding()
            }
            .background(Color.black.ignoresSafeArea())
            .navigationTitle("Device Tracker")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
            .onAppear {
                appState.tracker.requestLocationPermissionIfNeeded()
                Task { await appState.syncDeviceTracking() }
            }
        }
    }

    @ViewBuilder
    private func deviceTelemetryCard(title: String, icon: String, accent: Color, info: TrackedDeviceInfo?) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Image(systemName: icon)
                    .foregroundColor(accent)
                Text(title)
                    .font(.system(size: 13.5, weight: .bold))
                    .foregroundColor(UltronTheme.textPrimary)
                Spacer()
                Text((info?.status ?? "standby").uppercased())
                    .font(.system(size: 9.5, weight: .bold, design: .monospaced))
                    .foregroundColor(info != nil ? UltronTheme.goldBright : UltronTheme.textSecondary)
            }
            Text(info?.address ?? "Tap Sync Now when paired to fetch location")
                .font(.system(size: 12))
                .foregroundColor(UltronTheme.textSecondary)
            HStack(spacing: 14) {
                if let batt = info?.battery_percent {
                    Label("\(batt)%\(info?.is_charging == true ? " ⚡" : "")", systemImage: "battery.75")
                        .font(.caption2.monospaced())
                        .foregroundColor(UltronTheme.gold)
                }
                if let net = info?.network_name, !net.isEmpty {
                    Label(net, systemImage: "wifi")
                        .font(.caption2.monospaced())
                        .foregroundColor(UltronTheme.textSecondary)
                }
                if let lat = info?.lat, let lon = info?.lon {
                    Text(String(format: "%.4f, %.4f", lat, lon))
                        .font(.caption2.monospaced())
                        .foregroundColor(UltronTheme.textSecondary)
                }
            }
        }
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 12).fill(UltronTheme.panelDark))
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(UltronTheme.glassBorder, lineWidth: 1))
    }
}


struct CommsActivitySheetView: View {
    @EnvironmentObject private var appState: AppState
    @Environment(\.dismiss) private var dismiss
    @State private var filterKind: String = "all"
    @State private var callerName: String = ""
    @State private var callerPhone: String = ""
    @State private var notice: String = ""

    private var filteredEntries: [CommsActivityEntry] {
        appState.comms.entries.filter { entry in
            if filterKind == "all" { return true }
            return entry.kind == filterKind
        }
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 14) {
                    // On-Command Call Screening & Callback Card
                    VStack(alignment: .leading, spacing: 10) {
                        HStack {
                            Image(systemName: "phone.arrow.up.right.fill")
                                .foregroundColor(UltronTheme.crimsonBright)
                            Text("ON-COMMAND CALL ASSISTANT")
                                .font(.system(size: 11.5, weight: .bold, design: .monospaced))
                                .foregroundColor(UltronTheme.goldBright)
                            Spacer()
                            Text("MANUAL ONLY")
                                .font(.system(size: 9, weight: .bold, design: .monospaced))
                                .foregroundColor(UltronTheme.crimsonBright)
                        }

                        Text("ULTRON never answers calls on its own. Click Speak Busy & Record — or press the iPhone Volume button while ULTRON is open for instant voicemail-style screening — and caller notes are saved straight to your PC Database.")
                            .font(.caption)
                            .foregroundColor(UltronTheme.textSecondary)

                        HStack(spacing: 8) {
                            TextField("Caller name (optional)", text: $callerName)
                                .textFieldStyle(.roundedBorder)
                            TextField("Phone (+91...)", text: $callerPhone)
                                .keyboardType(.phonePad)
                                .textFieldStyle(.roundedBorder)
                        }

                        HStack(spacing: 8) {
                            Button {
                                dismiss()
                                Task {
                                    await appState.runOnCommandBusyScreening(caller: callerName, phone: callerPhone)
                                }
                            } label: {
                                Label("Speak Busy & Record", systemImage: "mic.badge.plus")
                                    .font(.system(size: 12, weight: .semibold))
                                    .frame(maxWidth: .infinity)
                                    .padding(.vertical, 10)
                                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.gold))
                                    .foregroundColor(.black)
                                    .contentShape(RoundedRectangle(cornerRadius: 10))
                            }
                            .buttonStyle(.plain)

                            Button {
                                if !appState.comms.openBusyWhatsApp(phone: callerPhone, caller: callerName, operatorName: appState.settings.operatorName) {
                                    notice = "Could not open WhatsApp busy reply."
                                }
                                Task {
                                    _ = await appState.client.triggerBusyCallbackOnPC(settings: appState.settings, caller: callerName, phone: callerPhone)
                                }
                            } label: {
                                Label("Busy WA", systemImage: "message.fill")
                                    .font(.system(size: 12, weight: .semibold))
                                    .padding(.horizontal, 12)
                                    .padding(.vertical, 10)
                                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
                                    .overlay(RoundedRectangle(cornerRadius: 10).stroke(UltronTheme.glassBorder, lineWidth: 1))
                                    .foregroundColor(UltronTheme.goldBright)
                                    .contentShape(RoundedRectangle(cornerRadius: 10))
                            }
                            .buttonStyle(.plain)

                            Button {
                                if !appState.comms.dialNumber(callerPhone) {
                                    notice = "Enter a valid phone number to call back."
                                }
                            } label: {
                                Label("Call", systemImage: "phone.fill")
                                    .font(.system(size: 12, weight: .semibold))
                                    .padding(.horizontal, 12)
                                    .padding(.vertical, 10)
                                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.crimson.opacity(0.28)))
                                    .overlay(RoundedRectangle(cornerRadius: 10).stroke(UltronTheme.crimsonBright, lineWidth: 1))
                                    .foregroundColor(UltronTheme.crimsonBright)
                                    .contentShape(RoundedRectangle(cornerRadius: 10))
                            }
                            .buttonStyle(.plain)
                        }
                    }
                    .padding(14)
                    .background(RoundedRectangle(cornerRadius: 14).fill(UltronTheme.panelDark))
                    .overlay(RoundedRectangle(cornerRadius: 14).stroke(UltronTheme.glassBorder, lineWidth: 1))

                    if !notice.isEmpty {
                        Text(notice)
                            .font(.caption)
                            .foregroundColor(UltronTheme.goldBright)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }

                    // Filter & Actions Row
                    HStack {
                        Picker("Filter", selection: $filterKind) {
                            Text("All (\(appState.comms.entries.count))").tag("all")
                            Text("Voicemails (\(appState.comms.voicemailCount))").tag("voicemail")
                            Text("WhatsApp").tag("whatsapp")
                            Text("Calls").tag("call")
                        }
                        .pickerStyle(.segmented)

                        Button("Paste WA") {
                            if let copied = PhoneActionRouter.readCopiedMessage() {
                                appState.comms.addWhatsAppEntry(sender: callerName.isEmpty ? "Copied WhatsApp" : callerName, text: copied, source: "clipboard")
                                Task {
                                    _ = await appState.client.logWhatsappToPC(settings: appState.settings, sender: callerName.isEmpty ? "Copied WhatsApp" : callerName, text: copied)
                                }
                                notice = "Saved copied WhatsApp message into Activity Hub."
                            } else {
                                notice = "Copy any WhatsApp message first, then tap Paste WA."
                            }
                        }
                        .font(.caption.bold())
                        .foregroundColor(UltronTheme.goldBright)
                    }

                    // Unified Feed
                    if filteredEntries.isEmpty {
                        VStack(spacing: 8) {
                            Image(systemName: "tray")
                                .font(.system(size: 24))
                                .foregroundColor(UltronTheme.gold)
                            Text("No WhatsApp messages or call logs yet. Tap Paste WA, run Speak Busy & Record, or use 'Log Call to ULTRON' in Apple Shortcuts.")
                                .font(.caption)
                                .foregroundColor(UltronTheme.textSecondary)
                                .multilineTextAlignment(.center)
                        }
                        .frame(maxWidth: .infinity)
                        .padding(22)
                        .background(RoundedRectangle(cornerRadius: 14).fill(UltronTheme.panelDark))
                        .overlay(RoundedRectangle(cornerRadius: 14).stroke(UltronTheme.glassBorder, lineWidth: 1))
                    } else {
                        LazyVStack(spacing: 10) {
                            ForEach(filteredEntries) { entry in
                                VStack(alignment: .leading, spacing: 6) {
                                    HStack {
                                        Image(systemName: entry.kind == "whatsapp" ? "message.circle.fill" : (entry.kind == "voicemail" ? "recordingtape" : "phone.fill"))
                                            .foregroundColor(entry.kind == "whatsapp" ? UltronTheme.goldBright : UltronTheme.crimsonBright)
                                        Text(entry.title)
                                            .font(.system(size: 13.5, weight: .bold))
                                            .foregroundColor(UltronTheme.textPrimary)
                                        Spacer()
                                        Text(entry.kind == "whatsapp" ? "WHATSAPP" : (entry.kind == "voicemail" ? "VOICEMAIL DB" : entry.status.uppercased()))
                                            .font(.system(size: 9, weight: .bold, design: .monospaced))
                                            .foregroundColor(UltronTheme.gold)
                                    }

                                    if !entry.body.isEmpty {
                                        Text(entry.body)
                                            .font(.system(size: 12.5))
                                            .foregroundColor(UltronTheme.textSecondary)
                                    }

                                    HStack(spacing: 10) {
                                        Button("Read Aloud") {
                                            Task {
                                                await appState.voice.speakWithUltronVoice(
                                                    "\(entry.title): \(entry.body.isEmpty ? entry.status : entry.body)",
                                                    client: appState.client,
                                                    settings: appState.settings,
                                                    pcOnline: appState.pcOnline
                                                )
                                            }
                                        }
                                        .font(.caption.bold())
                                        .foregroundColor(UltronTheme.goldBright)

                                        if !entry.phone.isEmpty {
                                            Button("Call Back") {
                                                _ = appState.comms.dialNumber(entry.phone)
                                            }
                                            .font(.caption.bold())
                                            .foregroundColor(UltronTheme.crimsonBright)

                                            Button("Busy Reply") {
                                                _ = appState.comms.openBusyWhatsApp(phone: entry.phone, caller: entry.title, operatorName: appState.settings.operatorName)
                                            }
                                            .font(.caption.bold())
                                            .foregroundColor(UltronTheme.textPrimary)
                                        }
                                        Spacer()
                                        Text(entry.source)
                                            .font(.caption2.monospaced())
                                            .foregroundColor(UltronTheme.textSecondary)
                                    }
                                }
                                .padding(12)
                                .background(RoundedRectangle(cornerRadius: 12).fill(UltronTheme.panelDark))
                                .overlay(RoundedRectangle(cornerRadius: 12).stroke(UltronTheme.glassBorder, lineWidth: 1))
                            }
                        }
                    }
                }
                .padding()
            }
            .background(Color.black.ignoresSafeArea())
            .navigationTitle("Calls & WhatsApp Hub")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button("Mark Read") {
                        appState.comms.markAllRead()
                    }
                    .foregroundColor(UltronTheme.goldBright)
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
            .onAppear {
                Task { await appState.syncCommsActivity() }
            }
        }
    }
}
