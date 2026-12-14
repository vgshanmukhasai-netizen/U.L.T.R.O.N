import ActivityKit
import SwiftUI
import WidgetKit

struct UltronWidgetEntry: TimelineEntry {
    let date: Date
}

struct UltronWidgetProvider: TimelineProvider {
    func placeholder(in context: Context) -> UltronWidgetEntry {
        UltronWidgetEntry(date: Date())
    }

    func getSnapshot(in context: Context, completion: @escaping (UltronWidgetEntry) -> Void) {
        completion(UltronWidgetEntry(date: Date()))
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<UltronWidgetEntry>) -> Void) {
        let now = Date()
        let nextRefresh = Calendar.current.date(byAdding: .minute, value: 30, to: now) ?? now.addingTimeInterval(1800)
        completion(Timeline(entries: [UltronWidgetEntry(date: now)], policy: .after(nextRefresh)))
    }
}

private struct WidgetDialSlot: Identifiable {
    let id: String
    let angleDegrees: Double
    let icon: String
    let url: String
    let crimsonAccent: Bool
}

struct UltronWidgetEntryView: View {
    @Environment(\.widgetFamily) private var family
    let entry: UltronWidgetEntry

    private let gold = Color(red: 1.0, green: 0.72, blue: 0.25)
    private let goldBright = Color(red: 1.0, green: 0.84, blue: 0.42)
    private let crimson = Color(red: 0.88, green: 0.18, blue: 0.24)
    private let crimsonBright = Color(red: 1.0, green: 0.28, blue: 0.34)
    private let textSecondary = Color.white.opacity(0.66)

    private static let dateFormatter: DateFormatter = {
        let f = DateFormatter()
        f.dateFormat = "EEEE, MMM d"
        return f
    }()

    private let largeSlots: [WidgetDialSlot] = [
        WidgetDialSlot(id: "briefing", angleDegrees: -90, icon: "alarm.fill", url: "ultron://briefing", crimsonAccent: false),
        WidgetDialSlot(id: "music", angleDegrees: -30, icon: "music.note", url: "ultron://music", crimsonAccent: false),
        WidgetDialSlot(id: "mic", angleDegrees: 35, icon: "mic.fill", url: "ultron://assist", crimsonAccent: true),
        WidgetDialSlot(id: "activity", angleDegrees: 90, icon: "phone.bubble.left.fill", url: "ultron://activity", crimsonAccent: false),
        WidgetDialSlot(id: "whatsapp", angleDegrees: 145, icon: "message.circle.fill", url: "ultron://whatsapp", crimsonAccent: false),
        WidgetDialSlot(id: "tracker", angleDegrees: -145, icon: "location.viewfinder", url: "ultron://tracker", crimsonAccent: false),
    ]

    var body: some View {
        Group {
            switch family {
            case .accessoryCircular:
                accessoryCircularView
            case .accessoryRectangular:
                accessoryRectangularView
            case .systemMedium:
                mediumHudWidgetView
            case .systemLarge:
                largeDialWidgetView
            default:
                smallDialWidgetView
            }
        }
        .widgetURL(URL(string: "ultron://assist"))
        .containerBackground(Color.black, for: .widget)
    }

    private var accessoryCircularView: some View {
        ZStack {
            Circle()
                .stroke(gold, style: StrokeStyle(lineWidth: 2, dash: [4, 3]))
                .padding(3)
            Circle()
                .stroke(crimson, lineWidth: 1.5)
                .padding(8)
            VStack(spacing: 1) {
                Text("ULTRON")
                    .font(.system(size: 7.5, weight: .bold, design: .monospaced))
                Image(systemName: "mic.fill")
                    .font(.system(size: 13))
            }
        }
    }

    private var accessoryRectangularView: some View {
        HStack(spacing: 8) {
            Image(systemName: "circle.hexagongrid.fill")
                .font(.system(size: 20))
            VStack(alignment: .leading, spacing: 2) {
                Text("U.L.T.R.O.N OS")
                    .font(.system(size: 12, weight: .bold, design: .monospaced))
                Text("Tap to Assist · Ready")
                    .font(.system(size: 10.5))
            }
        }
    }

    private var smallDialWidgetView: some View {
        ZStack {
            Color.black
            Circle()
                .stroke(gold.opacity(0.65), style: StrokeStyle(lineWidth: 2, dash: [6, 5]))
                .padding(10)
            Circle()
                .stroke(crimson.opacity(0.9), lineWidth: 2)
                .padding(20)
            VStack(spacing: 4) {
                Text("U.L.T.R.O.N")
                    .font(.system(size: 10, weight: .bold, design: .monospaced))
                    .foregroundColor(gold)
                Text(entry.date, style: .time)
                    .font(.system(size: 22, weight: .bold, design: .rounded))
                    .foregroundColor(.white)
                Text("TAP TO ASSIST")
                    .font(.system(size: 8.5, weight: .semibold, design: .monospaced))
                    .foregroundColor(crimson)
            }
        }
    }

    private var mediumHudWidgetView: some View {
        ZStack {
            Color.black
            HStack(spacing: 14) {
                Link(destination: URL(string: "ultron://assist")!) {
                    ZStack {
                        Circle()
                            .stroke(gold.opacity(0.65), style: StrokeStyle(lineWidth: 1.8, dash: [5, 4]))
                            .frame(width: 118, height: 118)
                        Circle()
                            .stroke(crimsonBright, lineWidth: 2)
                            .frame(width: 96, height: 96)
                        Circle()
                            .fill(Color.black)
                            .frame(width: 90, height: 90)
                        VStack(spacing: 2) {
                            Text("U.L.T.R.O.N")
                                .font(.system(size: 7.5, weight: .bold, design: .monospaced))
                                .tracking(1.3)
                                .foregroundColor(goldBright)
                            Text(entry.date, style: .time)
                                .font(.system(size: 18, weight: .bold, design: .rounded))
                                .monospacedDigit()
                                .foregroundColor(.white)
                            Text("ASSIST")
                                .font(.system(size: 7.5, weight: .bold, design: .monospaced))
                                .foregroundColor(crimsonBright)
                        }
                    }
                }

                VStack(spacing: 8) {
                    HStack(spacing: 8) {
                        mediumTile(title: "Voice", icon: "mic.fill", url: "ultron://assist", accent: crimsonBright)
                        mediumTile(title: "WhatsApp", icon: "message.circle.fill", url: "ultron://whatsapp", accent: goldBright)
                    }
                    HStack(spacing: 8) {
                        mediumTile(title: "Track PC", icon: "location.viewfinder", url: "ultron://tracker", accent: gold)
                        mediumTile(title: "Call Logs", icon: "phone.bubble.left.fill", url: "ultron://activity", accent: crimsonBright)
                    }
                }
            }
            .padding(14)
        }
    }

    @ViewBuilder
    private func mediumTile(title: String, icon: String, url: String, accent: Color) -> some View {
        Link(destination: URL(string: url)!) {
            VStack(spacing: 4) {
                Image(systemName: icon)
                    .font(.system(size: 15, weight: .semibold))
                    .foregroundColor(accent)
                Text(title)
                    .font(.system(size: 9.5, weight: .bold, design: .monospaced))
                    .foregroundColor(.white.opacity(0.9))
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(
                RoundedRectangle(cornerRadius: 12)
                    .fill(Color(red: 14 / 255, green: 14 / 255, blue: 18 / 255))
                    .overlay(
                        RoundedRectangle(cornerRadius: 12)
                            .stroke(gold.opacity(0.28), lineWidth: 1)
                    )
            )
        }
    }

    private var largeDialWidgetView: some View {
        ZStack {
            Color.black

            // Soft center core radial aura matching in-app HUD
            Circle()
                .fill(
                    RadialGradient(
                        gradient: Gradient(colors: [
                            gold.opacity(0.20),
                            crimson.opacity(0.08),
                            Color.clear,
                        ]),
                        center: .center,
                        startRadius: 18,
                        endRadius: 158
                    )
                )
                .frame(width: 312, height: 312)

            // Outer dashed gold ring
            Circle()
                .trim(from: 0.06, to: 0.94)
                .stroke(
                    gold.opacity(0.55),
                    style: StrokeStyle(lineWidth: 1.8, lineCap: .round, dash: [7, 9])
                )
                .frame(width: 294, height: 294)

            // Top crimson cardinal halo arc
            Circle()
                .trim(from: 0.64, to: 0.86)
                .stroke(
                    LinearGradient(
                        colors: [Color.clear, crimsonBright, Color.clear],
                        startPoint: .leading,
                        endPoint: .trailing
                    ),
                    style: StrokeStyle(lineWidth: 3.8, lineCap: .round)
                )
                .frame(width: 302, height: 302)

            // Orbital band holding the 6 radial interactive AI links
            Circle()
                .stroke(
                    LinearGradient(
                        colors: [gold.opacity(0.28), crimson.opacity(0.20)],
                        startPoint: .top,
                        endPoint: .bottom
                    ),
                    lineWidth: 42
                )
                .frame(width: 228, height: 228)

            // Crisp gold orbital ring borders
            Circle()
                .stroke(goldBright.opacity(0.62), lineWidth: 1.3)
                .frame(width: 270, height: 270)

            Circle()
                .stroke(gold.opacity(0.56), lineWidth: 1.3)
                .frame(width: 186, height: 186)

            // 60-tick dial ring in lightweight static Canvas
            Canvas { ctx, size in
                let center = CGPoint(x: size.width / 2, y: size.height / 2)
                let outerR: CGFloat = 89.0
                for tick in 0..<60 {
                    let angle = (Double(tick) * 6.0 - 90.0) * .pi / 180.0
                    let major = (tick % 5 == 0)
                    let len: CGFloat = major ? 8.0 : 4.0
                    let innerR = outerR - len
                    var p = Path()
                    p.move(to: CGPoint(x: center.x + cos(angle) * innerR, y: center.y + sin(angle) * innerR))
                    p.addLine(to: CGPoint(x: center.x + cos(angle) * outerR, y: center.y + sin(angle) * outerR))
                    ctx.stroke(
                        p,
                        with: .color(major ? goldBright : gold.opacity(0.42)),
                        lineWidth: major ? 1.6 : 0.9
                    )
                }
            }
            .frame(width: 192, height: 192)

            // Diagonal crimson pointer beam toward voice mic (35°)
            Rectangle()
                .fill(
                    LinearGradient(
                        colors: [crimsonBright.opacity(0.0), crimsonBright],
                        startPoint: .leading,
                        endPoint: .trailing
                    )
                )
                .frame(width: 64, height: 2.0)
                .offset(x: 62)
                .rotationEffect(.degrees(35))

            // Top crimson triangle marker
            Image(systemName: "arrowtriangle.up.fill")
                .font(.system(size: 10))
                .foregroundColor(crimsonBright)
                .offset(y: -95)

            // Center OLED core interactive trigger
            Link(destination: URL(string: "ultron://assist")!) {
                ZStack {
                    Circle()
                        .fill(Color.black)
                        .frame(width: 156, height: 156)
                        .overlay(
                            Circle().stroke(goldBright.opacity(0.45), lineWidth: 1.0)
                        )
                    VStack(spacing: 3) {
                        Text("U.L.T.R.O.N")
                            .font(.system(size: 8.5, weight: .bold, design: .monospaced))
                            .tracking(2.0)
                            .foregroundColor(goldBright)
                        Text(Self.dateFormatter.string(from: entry.date))
                            .font(.system(size: 9.5, weight: .medium))
                            .foregroundColor(textSecondary)
                        Text(entry.date, style: .time)
                            .font(.system(size: 29, weight: .bold, design: .rounded))
                            .monospacedDigit()
                            .foregroundColor(.white)
                        Text("TAP TO ASSIST")
                            .font(.system(size: 9, weight: .bold, design: .monospaced))
                            .foregroundColor(gold)
                    }
                    .padding(6)
                }
            }

            // 6 independent radial touch Links around the orbital ring
            ForEach(largeSlots) { slot in
                let rad = slot.angleDegrees * .pi / 180.0
                let r: CGFloat = 114
                Link(destination: URL(string: slot.url)!) {
                    ZStack {
                        Circle()
                            .fill(Color.black.opacity(0.88))
                            .frame(width: 38, height: 38)
                            .overlay(
                                Circle().stroke(
                                    (slot.crimsonAccent ? crimsonBright : goldBright).opacity(0.75),
                                    lineWidth: 1.2
                                )
                            )
                        Image(systemName: slot.icon)
                            .font(.system(size: 14, weight: .semibold))
                            .foregroundColor(slot.crimsonAccent ? crimsonBright : goldBright)
                    }
                }
                .offset(x: cos(rad) * r, y: sin(rad) * r)
            }
        }
    }
}

struct UltronWidget: Widget {
    let kind: String = "UltronHUDWidget"

    var body: some WidgetConfiguration {
        StaticConfiguration(kind: kind, provider: UltronWidgetProvider()) { entry in
            UltronWidgetEntryView(entry: entry)
        }
        .configurationDisplayName("U.L.T.R.O.N HUD")
        .description("Interactive Home Screen dial (seamless on black wallpaper), Lock Screen & StandBy HUD.")
        .supportedFamilies([.systemSmall, .systemMedium, .systemLarge, .accessoryCircular, .accessoryRectangular])
        .contentMarginsDisabled()
    }
}

@available(iOS 16.2, *)
struct UltronLiveActivityWidget: Widget {
    private let gold = Color(red: 1.0, green: 0.72, blue: 0.25)
    private let crimson = Color(red: 0.88, green: 0.18, blue: 0.24)

    var body: some WidgetConfiguration {
        ActivityConfiguration(for: UltronLiveActivityAttributes.self) { context in
            HStack(spacing: 12) {
                ZStack {
                    Circle()
                        .stroke(gold, style: StrokeStyle(lineWidth: 2, dash: [4, 3]))
                        .frame(width: 36, height: 36)
                    Circle()
                        .stroke(crimson, lineWidth: 1.5)
                        .frame(width: 26, height: 26)
                    Image(systemName: "mic.fill")
                        .font(.system(size: 12, weight: .bold))
                        .foregroundColor(gold)
                }

                VStack(alignment: .leading, spacing: 2) {
                    Text("U.L.T.R.O.N · \(context.state.status)")
                        .font(.system(size: 12.5, weight: .bold, design: .monospaced))
                        .foregroundColor(gold)
                    if !context.state.missionTitle.isEmpty {
                        Text("\(context.state.missionTitle) (\(context.state.missionProgress)%)")
                            .font(.system(size: 10.5, weight: .semibold))
                            .foregroundColor(crimson)
                        ProgressView(value: Double(min(100, max(0, context.state.missionProgress))), total: 100.0)
                            .tint(gold)
                    } else {
                        Text("\(context.state.routeLabel) · \(context.state.pcOnline ? "PC Linked" : "iPhone 15")")
                            .font(.system(size: 11))
                            .foregroundColor(.white.opacity(0.78))
                    }
                }

                Spacer()

                VStack(alignment: .trailing, spacing: 2) {
                    Text("\(context.state.batteryPercent)%")
                        .font(.system(size: 11, weight: .bold, design: .monospaced))
                        .foregroundColor(gold)
                    if context.state.unreadEmails > 0 {
                        Text("\(context.state.unreadEmails) mail")
                            .font(.system(size: 10))
                            .foregroundColor(crimson)
                    }
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .background(Color.black.opacity(0.92))
            .widgetURL(URL(string: "ultron://assist"))
            .activityBackgroundTint(Color.black.opacity(0.88))
            .activitySystemActionForegroundColor(gold)
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    HStack(spacing: 6) {
                        Image(systemName: "circle.hexagongrid.fill")
                            .foregroundColor(gold)
                        Text("ULTRON")
                            .font(.system(size: 11.5, weight: .bold, design: .monospaced))
                            .foregroundColor(gold)
                    }
                }
                DynamicIslandExpandedRegion(.trailing) {
                    Text("\(context.state.batteryPercent)%")
                        .font(.system(size: 11.5, weight: .bold, design: .monospaced))
                        .foregroundColor(crimson)
                }
                DynamicIslandExpandedRegion(.bottom) {
                    VStack(alignment: .leading, spacing: 4) {
                        HStack {
                            Text(
                                !context.state.missionTitle.isEmpty
                                    ? "\(context.state.missionTitle) · \(context.state.missionProgress)%"
                                    : "\(context.state.status) · \(context.state.routeLabel)"
                            )
                            .font(.system(size: 11, weight: .medium, design: .monospaced))
                            .foregroundColor(.white.opacity(0.9))
                            Spacer()
                            Label("Assist", systemImage: "mic.fill")
                                .font(.system(size: 11, weight: .semibold))
                                .foregroundColor(gold)
                        }
                        if !context.state.missionTitle.isEmpty {
                            ProgressView(value: Double(min(100, max(0, context.state.missionProgress))), total: 100.0)
                                .tint(gold)
                        }
                    }
                    .padding(.top, 4)
                }
            } compactLeading: {
                Image(systemName: "circle.hexagongrid.fill")
                    .foregroundColor(gold)
            } compactTrailing: {
                Text(context.state.status == "LISTENING" ? "MIC" : "ULTRON")
                    .font(.system(size: 10, weight: .bold, design: .monospaced))
                    .foregroundColor(context.state.status == "LISTENING" ? crimson : gold)
            } minimal: {
                Image(systemName: "circle.hexagongrid.fill")
                    .foregroundColor(gold)
            }
            .widgetURL(URL(string: "ultron://assist"))
            .keylineTint(gold)
        }
    }
}

@main
struct UltronWidgetBundle: WidgetBundle {
    var body: some Widget {
        UltronWidget()
        if #available(iOS 16.2, *) {
            UltronLiveActivityWidget()
        }
    }
}
