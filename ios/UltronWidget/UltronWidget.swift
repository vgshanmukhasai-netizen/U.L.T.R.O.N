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
        let nextMinute = Calendar.current.date(byAdding: .minute, value: 1, to: now) ?? now.addingTimeInterval(60)
        completion(Timeline(entries: [UltronWidgetEntry(date: now)], policy: .after(nextMinute)))
    }
}

struct UltronWidgetEntryView: View {
    @Environment(\.widgetFamily) private var family
    let entry: UltronWidgetEntry

    private let gold = Color(red: 1.0, green: 0.72, blue: 0.25)
    private let crimson = Color(red: 0.88, green: 0.18, blue: 0.24)

    var body: some View {
        Group {
            switch family {
            case .accessoryCircular:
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
            case .accessoryRectangular:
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
            default:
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
        }
        .widgetURL(URL(string: "ultron://assist"))
        .containerBackground(Color.black, for: .widget)
    }
}

@main
struct UltronWidget: Widget {
    let kind: String = "UltronHUDWidget"

    var body: some WidgetConfiguration {
        StaticConfiguration(kind: kind, provider: UltronWidgetProvider()) { entry in
            UltronWidgetEntryView(entry: entry)
        }
        .configurationDisplayName("U.L.T.R.O.N HUD")
        .description("Always-on clock dial & one-tap touch assist for Lock Screen and StandBy.")
        .supportedFamilies([.systemSmall, .accessoryCircular, .accessoryRectangular])
    }
}
