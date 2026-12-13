import SwiftUI

struct RadialSlot: Identifiable {
    let id: String
    let angleDegrees: Double
    let icon: String
    let label: String
    let accentCrimson: Bool
    let action: () -> Void
}

struct UltronCoreDialView: View {
    let phase: AssistantPhase
    let audioLevel: Double
    let dimmed: Bool
    let ecoActive: Bool
    let batteryPercent: Int
    let isCharging: Bool
    let pcOnline: Bool
    let alwaysOn: Bool
    let unreadEmails: Int
    let slots: [RadialSlot]
    let onTapCenter: () -> Void

    @State private var burnInOffset: CGSize = .zero

    private static let dateFormatter: DateFormatter = {
        let f = DateFormatter()
        f.dateFormat = "EEEE, MMM d"
        return f
    }()

    private static let timeFormatter: DateFormatter = {
        let f = DateFormatter()
        f.dateFormat = "h:mm a"
        return f
    }()

    private var activityScale: CGFloat {
        switch phase {
        case .listening:
            return 1.0 + CGFloat(min(0.06, audioLevel * 0.06))
        case .speaking:
            return 1.02
        case .thinking:
            return 1.01
        default:
            return 1.0
        }
    }

    var body: some View {
        TimelineView(.periodic(from: .now, by: 60.0)) { timeline in
            let now = timeline.date
            ZStack {
                // Soft core ambient glow (zero blur shadows, pure radial gradient)
                Circle()
                    .fill(
                        RadialGradient(
                            gradient: Gradient(colors: [
                                (phase == .listening ? UltronTheme.crimson : UltronTheme.gold).opacity(ecoActive ? 0.08 : 0.24),
                                UltronTheme.crimson.opacity(ecoActive ? 0.03 : 0.10),
                                Color.clear,
                            ]),
                            center: .center,
                            startRadius: 20,
                            endRadius: 170
                        )
                    )
                    .frame(width: 340, height: 340)
                    .allowsHitTesting(false)

                // Outer segmented dashed gold arc (static for zero heat)
                Circle()
                    .trim(from: 0.06, to: 0.94)
                    .stroke(
                        UltronTheme.gold.opacity(ecoActive ? 0.24 : 0.55),
                        style: StrokeStyle(lineWidth: 2, lineCap: .round, dash: [8, 10])
                    )
                    .frame(width: 318, height: 318)
                    .allowsHitTesting(false)

                // Top crimson cardinal halo arc
                Circle()
                    .trim(from: 0.64, to: 0.86)
                    .stroke(
                        LinearGradient(
                            colors: [Color.clear, UltronTheme.crimsonBright, Color.clear],
                            startPoint: .leading,
                            endPoint: .trailing
                        ),
                        style: StrokeStyle(lineWidth: 4.0, lineCap: .round)
                    )
                    .frame(width: 326, height: 326)
                    .allowsHitTesting(false)

                // Translucent outer orbital band holding the 6 radial quick buttons
                Circle()
                    .stroke(
                        LinearGradient(
                            colors: [
                                UltronTheme.gold.opacity(ecoActive ? 0.12 : 0.30),
                                UltronTheme.crimson.opacity(ecoActive ? 0.08 : 0.22),
                            ],
                            startPoint: .top,
                            endPoint: .bottom
                        ),
                        lineWidth: 46
                    )
                    .frame(width: 248, height: 248)
                    .allowsHitTesting(false)

                // Outer & Inner ring crisp borders
                Circle()
                    .stroke(UltronTheme.goldBright.opacity(ecoActive ? 0.24 : 0.65), lineWidth: 1.5)
                    .frame(width: 294, height: 294)
                    .allowsHitTesting(false)

                Circle()
                    .stroke(UltronTheme.gold.opacity(ecoActive ? 0.22 : 0.60), lineWidth: 1.5)
                    .frame(width: 202, height: 202)
                    .allowsHitTesting(false)

                // 60-tick precision dial ring rendered in one lightweight static Canvas
                Canvas { ctx, size in
                    let center = CGPoint(x: size.width / 2, y: size.height / 2)
                    let outerR: CGFloat = 97.0
                    for tick in 0..<60 {
                        let angle = (Double(tick) * 6.0 - 90.0) * .pi / 180.0
                        let major = (tick % 5 == 0)
                        let len: CGFloat = major ? 9.0 : 4.5
                        let innerR = outerR - len
                        var p = Path()
                        p.move(to: CGPoint(x: center.x + cos(angle) * innerR, y: center.y + sin(angle) * innerR))
                        p.addLine(to: CGPoint(x: center.x + cos(angle) * outerR, y: center.y + sin(angle) * outerR))
                        ctx.stroke(
                            p,
                            with: .color(major ? UltronTheme.goldBright : UltronTheme.gold.opacity(0.42)),
                            lineWidth: major ? 1.8 : 1.0
                        )
                    }
                }
                .frame(width: 210, height: 210)
                .opacity(ecoActive ? 0.40 : 0.95)
                .allowsHitTesting(false)

                // Diagonal crimson pointer beam toward voice mic (matching 4 o'clock pointer)
                Rectangle()
                    .fill(
                        LinearGradient(
                            colors: [UltronTheme.crimsonBright.opacity(0.0), UltronTheme.crimsonBright],
                            startPoint: .leading,
                            endPoint: .trailing
                        )
                    )
                    .frame(width: 72, height: 2.2)
                    .offset(x: 68)
                    .rotationEffect(.degrees(35))
                    .opacity(ecoActive ? 0.35 : 0.95)
                    .allowsHitTesting(false)

                // Top crimson diamond indicator
                Image(systemName: "arrowtriangle.up.fill")
                    .font(.system(size: 11))
                    .foregroundColor(UltronTheme.crimsonBright)
                    .offset(y: -104)
                    .allowsHitTesting(false)

                // 6 radial touch buttons inside the orbital band (46x46 hit targets)
                ForEach(slots) { slot in
                    let rad = slot.angleDegrees * .pi / 180.0
                    let r: CGFloat = 124
                    Button {
                        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
                        slot.action()
                    } label: {
                        ZStack {
                            Circle()
                                .fill(Color.black.opacity(0.85))
                                .frame(width: 40, height: 40)
                                .overlay(
                                    Circle().stroke(
                                        (slot.accentCrimson ? UltronTheme.crimsonBright : UltronTheme.goldBright)
                                            .opacity(phase == .listening && slot.id == "mic" ? 1.0 : 0.70),
                                        lineWidth: phase == .listening && slot.id == "mic" ? 2.2 : 1.2
                                    )
                                )
                            Image(systemName: slot.icon)
                                .font(.system(size: 15, weight: .semibold))
                                .foregroundColor(slot.accentCrimson ? UltronTheme.crimsonBright : UltronTheme.goldBright)
                        }
                        .frame(width: 46, height: 46)
                        .contentShape(Circle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel(slot.label)
                    .offset(x: cos(rad) * r, y: sin(rad) * r)
                }
                .zIndex(10)
                .opacity(ecoActive ? 0.48 : 1.0)

                // Center OLED interactive core (clock + U.L.T.R.O.N status + tap to assist)
                Button {
                    UIImpactFeedbackGenerator(style: .heavy).impactOccurred()
                    onTapCenter()
                } label: {
                    ZStack {
                        Circle()
                            .fill(Color.black)
                            .frame(width: 170, height: 170)
                            .overlay(
                                Circle().stroke(
                                    phase == .listening ? UltronTheme.crimsonBright : UltronTheme.goldBright.opacity(0.45),
                                    lineWidth: phase == .listening ? 2.5 : 1.0
                                )
                            )

                        VStack(spacing: 4) {
                            Text("U.L.T.R.O.N")
                                .font(.system(size: 8.5, weight: .bold, design: .monospaced))
                                .tracking(2.2)
                                .lineLimit(1)
                                .minimumScaleFactor(0.75)
                                .padding(.horizontal, 18)
                                .foregroundColor(UltronTheme.goldBright)

                            Text(Self.dateFormatter.string(from: now))
                                .font(.system(size: 10, weight: .medium))
                                .foregroundColor(UltronTheme.textSecondary)
                                .multilineTextAlignment(.center)

                            Text(Self.timeFormatter.string(from: now))
                                .font(.system(size: 32, weight: .bold, design: .rounded))
                                .monospacedDigit()
                                .foregroundColor(UltronTheme.textPrimary)

                            Text(statusCaption)
                                .font(.system(size: 9.5, weight: .semibold, design: .monospaced))
                                .foregroundColor(phase == .listening ? UltronTheme.crimsonBright : UltronTheme.gold)

                            HStack(spacing: 10) {
                                HStack(spacing: 3) {
                                    Image(systemName: isCharging ? "bolt.fill" : (ecoActive ? "leaf.fill" : "battery.75"))
                                        .font(.system(size: 9))
                                    Text("\(batteryPercent)%")
                                        .font(.system(size: 9, weight: .bold, design: .monospaced))
                                }
                                .foregroundColor(ecoActive ? UltronTheme.gold : UltronTheme.textSecondary)

                                HStack(spacing: 3) {
                                    Circle()
                                        .fill(pcOnline ? UltronTheme.goldBright : UltronTheme.crimson)
                                        .frame(width: 6, height: 6)
                                    Text(pcOnline ? "PC" : "IOS")
                                        .font(.system(size: 9, weight: .bold, design: .monospaced))
                                        .foregroundColor(UltronTheme.textSecondary)
                                }

                                if unreadEmails > 0 {
                                    HStack(spacing: 2) {
                                        Image(systemName: "envelope.badge")
                                            .font(.system(size: 9))
                                        Text("\(unreadEmails)")
                                            .font(.system(size: 9, weight: .bold, design: .monospaced))
                                    }
                                    .foregroundColor(UltronTheme.goldBright)
                                }
                            }
                            .padding(.top, 2)
                        }
                        .padding(8)
                    }
                    .frame(width: 170, height: 170)
                    .contentShape(Circle())
                }
                .buttonStyle(.plain)
                .zIndex(10)
            }
            .frame(width: 340, height: 340)
            .scaleEffect(activityScale)
            .offset(burnInOffset)
            .onChange(of: now) { _, _ in
                if ecoActive {
                    let t = now.timeIntervalSince1970
                    burnInOffset = CGSize(
                        width: sin(t * 0.08) * 3.0,
                        height: cos(t * 0.06) * 3.0
                    )
                } else if burnInOffset != .zero {
                    burnInOffset = .zero
                }
            }
        }
    }

    private var statusCaption: String {
        switch phase {
        case .listening: return "LISTENING..."
        case .thinking: return "PROCESSING..."
        case .speaking: return "SPEAKING..."
        case .screensaver: return "TOUCH TO ASSIST"
        case .idle: return dimmed ? "TOUCH TO ASSIST" : (ecoActive ? "ECO · ALWAYS ON" : "ALWAYS READY")
        }
    }
}
