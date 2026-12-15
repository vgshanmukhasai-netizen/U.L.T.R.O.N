import ReplayKit
import SwiftUI
import UIKit

enum RemoteDeskTab: String, CaseIterable, Identifiable {
    case controlPc = "Control PC"
    case mirrorIphone = "Mirror iPhone"

    var id: String { rawValue }
}

private struct HotkeyButtonSpec: Identifiable {
    let id: String
    let label: String
    let combo: String
    let isSingleKey: Bool
}

private let kRemoteHotkeys: [HotkeyButtonSpec] = [
    HotkeyButtonSpec(id: "alt_tab", label: "Alt+Tab", combo: "alt+tab", isSingleKey: false),
    HotkeyButtonSpec(id: "win_d", label: "Desktop", combo: "win+d", isSingleKey: false),
    HotkeyButtonSpec(id: "win_tab", label: "Task View", combo: "win+tab", isSingleKey: false),
    HotkeyButtonSpec(id: "copy", label: "Copy", combo: "ctrl+c", isSingleKey: false),
    HotkeyButtonSpec(id: "paste", label: "Paste", combo: "ctrl+v", isSingleKey: false),
    HotkeyButtonSpec(id: "undo", label: "Undo", combo: "ctrl+z", isSingleKey: false),
    HotkeyButtonSpec(id: "esc", label: "Esc", combo: "esc", isSingleKey: true),
    HotkeyButtonSpec(id: "enter", label: "Enter", combo: "enter", isSingleKey: true),
    HotkeyButtonSpec(id: "win_l", label: "Lock PC", combo: "win+l", isSingleKey: false),
]

struct RemoteDesktopView: View {
    @EnvironmentObject var appState: AppState

    @State private var selectedTab: RemoteDeskTab = .controlPc
    @State private var pcImage: UIImage? = nil
    @State private var screenWidth: Int = 1920
    @State private var screenHeight: Int = 1080
    @State private var frameCount: Int = 0
    @State private var streamActive: Bool = true
    @State private var targetFps: Int = 4
    @State private var rightClickArmed: Bool = false
    @State private var dragModeArmed: Bool = false
    @State private var dragStartNorm: CGPoint? = nil
    @State private var typeTextInput: String = ""
    @State private var statusBanner: String = ""
    @State private var streamTask: Task<Void, Never>? = nil

    var body: some View {
        VStack(spacing: 12) {
            tabBar

            if selectedTab == .controlPc {
                controlPcPane
            } else {
                IphoneMirrorPaneView(
                    mirror: appState.screenMirror,
                    onStart: { appState.startMirroringIphoneToPC(fps: 2.0) },
                    onStop: { appState.stopMirroringIphoneToPC() }
                )
            }
        }
        .onAppear {
            appState.syncBroadcastExtensionConfig()
            if selectedTab == .controlPc && streamActive {
                startPcStreamLoop()
            }
        }
        .onDisappear {
            stopPcStreamLoop()
        }
    }

    private var tabBar: some View {
        HStack(spacing: 8) {
            ForEach(RemoteDeskTab.allCases) { tab in
                Button {
                    selectedTab = tab
                    if tab == .controlPc && streamActive {
                        startPcStreamLoop()
                    } else if tab == .mirrorIphone {
                        stopPcStreamLoop()
                    }
                } label: {
                    HStack(spacing: 6) {
                        Image(systemName: tab == .controlPc ? "desktopcomputer" : "iphone.and.arrow.forward")
                            .font(.system(size: 12, weight: .semibold))
                        Text(tab.rawValue)
                            .font(.system(size: 12, weight: .semibold))
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 8)
                    .background(
                        RoundedRectangle(cornerRadius: 10)
                            .fill(selectedTab == tab ? UltronTheme.goldBright.opacity(0.22) : Color.white.opacity(0.05))
                    )
                    .overlay(
                        RoundedRectangle(cornerRadius: 10)
                            .stroke(selectedTab == tab ? UltronTheme.goldBright : Color.white.opacity(0.12), lineWidth: 1)
                    )
                    .foregroundColor(selectedTab == tab ? UltronTheme.goldBright : .white.opacity(0.75))
                }
            }
        }
    }

    private var controlPcPane: some View {
        VStack(spacing: 10) {
            // Stream Header + FPS + Start/Stop
            HStack(spacing: 8) {
                Circle()
                    .fill(streamActive ? Color.green : UltronTheme.crimsonBright)
                    .frame(width: 8, height: 8)
                Text(streamActive ? "PC LIVE · \(screenWidth)×\(screenHeight) (#\(frameCount))" : "PC STREAM PAUSED")
                    .font(.system(size: 10, weight: .bold, design: .monospaced))
                    .foregroundColor(.white.opacity(0.85))
                Spacer()
                Menu {
                    ForEach([2, 4, 6, 8], id: \.self) { fps in
                        Button("\(fps) FPS") {
                            targetFps = fps
                            Task {
                                await appState.client.setRemoteDeskSession(
                                    settings: appState.settings,
                                    pcStreamActive: streamActive,
                                    targetFps: fps
                                )
                            }
                            if streamActive {
                                startPcStreamLoop()
                            }
                        }
                    }
                } label: {
                    Text("\(targetFps) FPS")
                        .font(.system(size: 10, weight: .bold, design: .monospaced))
                        .padding(.horizontal, 8)
                        .padding(.vertical, 4)
                        .background(RoundedRectangle(cornerRadius: 6).fill(Color.white.opacity(0.08)))
                        .foregroundColor(UltronTheme.goldBright)
                }

                Button {
                    streamActive.toggle()
                    if streamActive {
                        startPcStreamLoop()
                    } else {
                        stopPcStreamLoop()
                    }
                } label: {
                    Image(systemName: streamActive ? "pause.fill" : "play.fill")
                        .font(.system(size: 11, weight: .bold))
                        .padding(6)
                        .background(Circle().fill(UltronTheme.goldBright.opacity(0.2)))
                        .foregroundColor(UltronTheme.goldBright)
                }
            }

            // Live PC Screen Touch Canvas
            let aspect = CGFloat(max(1, screenWidth)) / CGFloat(max(1, screenHeight))
            ZStack {
                RoundedRectangle(cornerRadius: 12)
                    .fill(Color.black)
                    .overlay(
                        RoundedRectangle(cornerRadius: 12)
                            .stroke(UltronTheme.gold.opacity(0.4), lineWidth: 1)
                    )

                if let img = pcImage {
                    GeometryReader { geo in
                        Image(uiImage: img)
                            .resizable()
                            .scaledToFit()
                            .frame(width: geo.size.width, height: geo.size.height)
                            .contentShape(Rectangle())
                            .gesture(
                                SpatialTapGesture(count: 2)
                                    .onEnded { value in
                                        let norm = normalizePoint(value.location, in: geo.size)
                                        sendInput(["action": "click", "x": norm.x, "y": norm.y, "button": "left", "clicks": 2])
                                    }
                            )
                            .simultaneousGesture(
                                SpatialTapGesture(count: 1)
                                    .onEnded { value in
                                        let norm = normalizePoint(value.location, in: geo.size)
                                        let btn = rightClickArmed ? "right" : "left"
                                        rightClickArmed = false
                                        sendInput(["action": "click", "x": norm.x, "y": norm.y, "button": btn, "clicks": 1])
                                    }
                            )
                            .simultaneousGesture(
                                DragGesture(minimumDistance: 14)
                                    .onChanged { value in
                                        if dragStartNorm == nil {
                                            dragStartNorm = normalizePoint(value.startLocation, in: geo.size)
                                        }
                                    }
                                    .onEnded { value in
                                        let start = dragStartNorm ?? normalizePoint(value.startLocation, in: geo.size)
                                        let end = normalizePoint(value.location, in: geo.size)
                                        dragStartNorm = nil
                                        if dragModeArmed {
                                            sendInput([
                                                "action": "drag",
                                                "x1": start.x,
                                                "y1": start.y,
                                                "x2": end.x,
                                                "y2": end.y,
                                                "button": "left",
                                            ])
                                        } else {
                                            let dy = value.translation.height
                                            if abs(dy) > 20 {
                                                let clicks = dy > 0 ? 3 : -3
                                                sendInput(["action": "scroll", "clicks": clicks])
                                            }
                                        }
                                    }
                            )
                    }
                } else {
                    VStack(spacing: 8) {
                        ProgressView()
                            .tint(UltronTheme.goldBright)
                        Text("Connecting to Windows Desktop...")
                            .font(.system(size: 12))
                            .foregroundColor(.white.opacity(0.65))
                    }
                    .padding(32)
                }
            }
            .aspectRatio(aspect, contentMode: .fit)

            // Touch Mode & Scroll Controls
            HStack(spacing: 8) {
                Button {
                    rightClickArmed.toggle()
                } label: {
                    Label("Right Click", systemImage: "computermouse.fill")
                        .font(.system(size: 11, weight: .semibold))
                        .padding(.horizontal, 10)
                        .padding(.vertical, 7)
                        .background(
                            RoundedRectangle(cornerRadius: 8)
                                .fill(rightClickArmed ? UltronTheme.crimsonBright.opacity(0.35) : Color.white.opacity(0.06))
                        )
                        .foregroundColor(rightClickArmed ? .white : UltronTheme.goldBright)
                }

                Button {
                    dragModeArmed.toggle()
                } label: {
                    Label(dragModeArmed ? "Drag ON" : "Drag/Select", systemImage: "hand.draw.fill")
                        .font(.system(size: 11, weight: .semibold))
                        .padding(.horizontal, 10)
                        .padding(.vertical, 7)
                        .background(
                            RoundedRectangle(cornerRadius: 8)
                                .fill(dragModeArmed ? UltronTheme.goldBright.opacity(0.3) : Color.white.opacity(0.06))
                        )
                        .foregroundColor(dragModeArmed ? .white : UltronTheme.goldBright)
                }

                Spacer()

                Button {
                    sendInput(["action": "scroll", "clicks": 4])
                } label: {
                    Image(systemName: "arrow.up")
                        .font(.system(size: 12, weight: .bold))
                        .padding(8)
                        .background(RoundedRectangle(cornerRadius: 8).fill(Color.white.opacity(0.06)))
                        .foregroundColor(UltronTheme.goldBright)
                }

                Button {
                    sendInput(["action": "scroll", "clicks": -4])
                } label: {
                    Image(systemName: "arrow.down")
                        .font(.system(size: 12, weight: .bold))
                        .padding(8)
                        .background(RoundedRectangle(cornerRadius: 8).fill(Color.white.opacity(0.06)))
                        .foregroundColor(UltronTheme.goldBright)
                }
            }

            // Windows Hotkey Strip
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 6) {
                    ForEach(kRemoteHotkeys) { spec in
                        Button(spec.label) {
                            if spec.isSingleKey {
                                sendInput(["action": "key", "key": spec.combo, "presses": 1])
                            } else {
                                sendInput(["action": "hotkey", "combo": spec.combo])
                            }
                        }
                        .font(.system(size: 10.5, weight: .semibold, design: .monospaced))
                        .padding(.horizontal, 10)
                        .padding(.vertical, 6)
                        .background(RoundedRectangle(cornerRadius: 8).fill(Color.white.opacity(0.07)))
                        .overlay(RoundedRectangle(cornerRadius: 8).stroke(UltronTheme.gold.opacity(0.3), lineWidth: 1))
                        .foregroundColor(UltronTheme.goldBright)
                    }
                }
            }

            // Remote Keyboard Typing Bar
            HStack(spacing: 8) {
                TextField("Type text on Windows PC...", text: $typeTextInput)
                    .textFieldStyle(.plain)
                    .font(.system(size: 12))
                    .padding(.horizontal, 10)
                    .padding(.vertical, 8)
                    .background(RoundedRectangle(cornerRadius: 8).fill(Color.white.opacity(0.06)))
                    .foregroundColor(.white)

                Button("Type") {
                    let txt = typeTextInput
                    guard !txt.isEmpty else { return }
                    typeTextInput = ""
                    sendInput(["action": "type_text", "text": txt, "press_enter": false])
                }
                .font(.system(size: 11, weight: .bold))
                .padding(.horizontal, 10)
                .padding(.vertical, 8)
                .background(RoundedRectangle(cornerRadius: 8).fill(UltronTheme.goldBright.opacity(0.22)))
                .foregroundColor(UltronTheme.goldBright)

                Button("Enter") {
                    let txt = typeTextInput
                    typeTextInput = ""
                    if txt.isEmpty {
                        sendInput(["action": "key", "key": "enter", "presses": 1])
                    } else {
                        sendInput(["action": "type_text", "text": txt, "press_enter": true])
                    }
                }
                .font(.system(size: 11, weight: .bold))
                .padding(.horizontal, 10)
                .padding(.vertical, 8)
                .background(RoundedRectangle(cornerRadius: 8).fill(UltronTheme.crimsonBright.opacity(0.28)))
                .foregroundColor(.white)
            }

            if !statusBanner.isEmpty {
                Text(statusBanner)
                    .font(.system(size: 10.5))
                    .foregroundColor(UltronTheme.goldBright)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
        }
    }

    private func normalizePoint(_ pt: CGPoint, in size: CGSize) -> CGPoint {
        let w = max(1.0, size.width)
        let h = max(1.0, size.height)
        return CGPoint(
            x: max(0.0, min(1.0, pt.x / w)),
            y: max(0.0, min(1.0, pt.y / h))
        )
    }

    private func sendInput(_ payload: [String: Any]) {
        appState.playHaptic(.neuralPulse)
        Task {
            if appState.directLink.isDirectConnected {
                await appState.directLink.sendPcInput(payload)
            } else {
                let res = await appState.client.sendPcRemoteInput(settings: appState.settings, payload: payload)
                if let blocked = res?["blocked"] as? Bool, blocked {
                    statusBanner = "Input locked by laptop Security Gate."
                }
            }
        }
    }

    private func startPcStreamLoop() {
        stopPcStreamLoop()
        appState.directLink.onPcFrame = { data, sw, sh, fc in
            if let uiImg = UIImage(data: data) {
                self.pcImage = uiImg
                self.screenWidth = sw > 0 ? sw : self.screenWidth
                self.screenHeight = sh > 0 ? sh : self.screenHeight
                self.frameCount = fc
                self.statusBanner = ""
            }
        }

        let fps = max(1, min(8, targetFps))
        let intervalNs = UInt64((1_000_000_000.0 / Double(fps)).rounded())
        streamTask = Task {
            while !Task.isCancelled && streamActive && selectedTab == .controlPc {
                if appState.directLink.isDirectConnected {
                    await appState.directLink.requestPcFrame(maxWidth: 960, quality: 55)
                } else if let frame = await appState.client.fetchPcRemoteFrame(settings: appState.settings, maxWidth: 960, quality: 55),
                          let uiImg = UIImage(data: frame.data) {
                    self.pcImage = uiImg
                    self.screenWidth = frame.screenWidth
                    self.screenHeight = frame.screenHeight
                    self.frameCount += 1
                    self.statusBanner = ""
                }
                try? await Task.sleep(nanoseconds: intervalNs)
            }
        }
    }

    private func stopPcStreamLoop() {
        streamTask?.cancel()
        streamTask = nil
        appState.directLink.onPcFrame = nil
    }
}

private struct SystemBroadcastPickerRepresentable: UIViewRepresentable {
    func makeUIView(context: Context) -> RPSystemBroadcastPickerView {
        let picker = RPSystemBroadcastPickerView(frame: CGRect(x: 0, y: 0, width: 52, height: 52))
        picker.preferredExtension = UltronBroadcastConfig.broadcastBundleId
        picker.showsMicrophoneButton = false
        for subview in picker.subviews {
            if let btn = subview as? UIButton {
                btn.imageView?.tintColor = UIColor(red: 1.0, green: 202.0 / 255.0, blue: 100.0 / 255.0, alpha: 1.0)
            }
        }
        return picker
    }

    func updateUIView(_ uiView: RPSystemBroadcastPickerView, context: Context) {
        uiView.preferredExtension = UltronBroadcastConfig.broadcastBundleId
    }
}

private struct IphoneMirrorPaneView: View {
    @ObservedObject var mirror: ScreenStreamManager
    let onStart: () -> Void
    let onStop: () -> Void

    var body: some View {
        VStack(spacing: 14) {
            VStack(spacing: 10) {
                HStack {
                    Image(systemName: "record.circle")
                        .foregroundColor(UltronTheme.crimsonBright)
                    Text("Whole iPhone Broadcast (All Apps)")
                        .font(.system(size: 14, weight: .bold))
                        .foregroundColor(.white)
                    Spacer()
                    Text("REPLAYKIT")
                        .font(.system(size: 9.5, weight: .bold, design: .monospaced))
                        .padding(.horizontal, 8)
                        .padding(.vertical, 3)
                        .background(Capsule().fill(UltronTheme.goldBright.opacity(0.2)))
                        .foregroundColor(UltronTheme.goldBright)
                }

                Text("Streams your entire iPhone 15 screen — Home Screen, WhatsApp, Safari, and every app — live to your Windows laptop over Wi-Fi or 5G Tailscale. Apple displays a visible red broadcast indicator in the Dynamic Island while active.")
                    .font(.system(size: 11.5))
                    .foregroundColor(.white.opacity(0.75))
                    .frame(maxWidth: .infinity, alignment: .leading)

                HStack(spacing: 12) {
                    ZStack {
                        RoundedRectangle(cornerRadius: 12)
                            .fill(UltronTheme.goldBright.opacity(0.16))
                            .overlay(
                                RoundedRectangle(cornerRadius: 12)
                                    .stroke(UltronTheme.goldBright.opacity(0.7), lineWidth: 1)
                            )
                        SystemBroadcastPickerRepresentable()
                            .frame(width: 48, height: 48)
                    }
                    .frame(width: 54, height: 54)

                    VStack(alignment: .leading, spacing: 3) {
                        Text("Tap Icon to Start / Stop System Broadcast")
                            .font(.system(size: 12.5, weight: .bold))
                            .foregroundColor(UltronTheme.goldBright)
                        Text("Pick \"U.L.T.R.O.N Screen\" in the iOS sheet, then tap Start Broadcast.")
                            .font(.system(size: 11))
                            .foregroundColor(.white.opacity(0.7))
                    }
                    Spacer(minLength: 0)
                }
            }
            .padding(14)
            .background(RoundedRectangle(cornerRadius: 14).fill(Color.white.opacity(0.06)))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(UltronTheme.goldBright.opacity(0.45), lineWidth: 1))

            VStack(spacing: 8) {
                HStack {
                    Image(systemName: "iphone.radiowaves.left.and.right")
                        .foregroundColor(UltronTheme.goldBright)
                    Text("ULTRON HUD Only (Lightweight)")
                        .font(.system(size: 13.5, weight: .bold))
                        .foregroundColor(.white)
                    Spacer()
                    Text(mirror.isMirroring ? "LIVE" : "STANDBY")
                        .font(.system(size: 10, weight: .bold, design: .monospaced))
                        .padding(.horizontal, 8)
                        .padding(.vertical, 3)
                        .background(
                            Capsule().fill(mirror.isMirroring ? Color.green.opacity(0.25) : Color.white.opacity(0.08))
                        )
                        .foregroundColor(mirror.isMirroring ? .green : .white.opacity(0.7))
                }

                Text("Quickly mirrors ULTRON app screens directly without opening the iOS ReplayKit system prompt.")
                    .font(.system(size: 11.5))
                    .foregroundColor(.white.opacity(0.7))
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            .padding(12)
            .background(RoundedRectangle(cornerRadius: 14).fill(Color.white.opacity(0.04)))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(UltronTheme.gold.opacity(0.25), lineWidth: 1))

            HStack(spacing: 12) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("HUD FRAMES SENT")
                        .font(.system(size: 9.5, weight: .bold, design: .monospaced))
                        .foregroundColor(.white.opacity(0.55))
                    Text("\(mirror.framesSent)")
                        .font(.system(size: 20, weight: .bold))
                        .foregroundColor(UltronTheme.goldBright)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(12)
                .background(RoundedRectangle(cornerRadius: 12).fill(Color.white.opacity(0.04)))

                VStack(alignment: .leading, spacing: 2) {
                    Text("HUD RATE")
                        .font(.system(size: 9.5, weight: .bold, design: .monospaced))
                        .foregroundColor(.white.opacity(0.55))
                    Text("\(Int(mirror.mirrorFps)) FPS")
                        .font(.system(size: 20, weight: .bold))
                        .foregroundColor(.white)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(12)
                .background(RoundedRectangle(cornerRadius: 12).fill(Color.white.opacity(0.04)))
            }

            Button {
                if mirror.isMirroring {
                    onStop()
                } else {
                    onStart()
                }
            } label: {
                HStack(spacing: 8) {
                    Image(systemName: mirror.isMirroring ? "stop.circle.fill" : "iphone.and.arrow.forward")
                    Text(mirror.isMirroring ? "Stop HUD Mirror" : "Mirror ULTRON HUD Only")
                        .font(.system(size: 13, weight: .bold))
                }
                .frame(maxWidth: .infinity)
                .padding(.vertical, 12)
                .background(
                    RoundedRectangle(cornerRadius: 12)
                        .fill(mirror.isMirroring ? UltronTheme.crimsonBright : UltronTheme.gold.opacity(0.85))
                )
                .foregroundColor(mirror.isMirroring ? .white : .black)
            }
        }
    }
}
