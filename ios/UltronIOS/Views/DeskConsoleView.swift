import SwiftUI

struct DeskConsoleView: View {
    @EnvironmentObject private var appState: AppState

    private static let timeFmt: DateFormatter = {
        let f = DateFormatter()
        f.dateFormat = "h:mm a"
        return f
    }()

    private static let dateFmt: DateFormatter = {
        let f = DateFormatter()
        f.dateFormat = "EEEE, MMM d"
        return f
    }()

    var body: some View {
        TimelineView(.periodic(from: .now, by: 60.0)) { timeline in
            VStack(alignment: .leading, spacing: 14) {
                HStack(alignment: .center, spacing: 14) {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("U.L.T.R.O.N · STANDBY DESK CONSOLE")
                            .font(.system(size: 10, weight: .bold, design: .monospaced))
                            .foregroundColor(UltronTheme.goldBright)
                        Text(Self.timeFmt.string(from: timeline.date))
                            .font(.system(size: 40, weight: .bold, design: .rounded))
                            .monospacedDigit()
                            .foregroundColor(UltronTheme.textPrimary)
                        Text("\(Self.dateFmt.string(from: timeline.date)) · \(appState.features.activeProtocolName.uppercased())")
                            .font(.system(size: 11, weight: .medium, design: .monospaced))
                            .foregroundColor(UltronTheme.crimsonBright)
                    }
                    Spacer()
                    Button {
                        appState.toggleVoiceCapture()
                    } label: {
                        ZStack {
                            Circle()
                                .fill(Color.black)
                                .frame(width: 58, height: 58)
                                .overlay(Circle().stroke(UltronTheme.crimsonBright, lineWidth: 2))
                            Image(systemName: appState.voice.isListening ? "waveform" : "mic.fill")
                                .font(.system(size: 22, weight: .bold))
                                .foregroundColor(UltronTheme.crimsonBright)
                        }
                        .contentShape(Circle())
                    }
                    .buttonStyle(.plain)
                }
                .padding(14)
                .background(RoundedRectangle(cornerRadius: 14).fill(UltronTheme.panelDark))
                .overlay(RoundedRectangle(cornerRadius: 14).stroke(UltronTheme.glassBorder, lineWidth: 1))

                // Live PC + iPhone Telemetry Bars
                VStack(alignment: .leading, spacing: 10) {
                    Text("DUAL-BODY TELEMETRY")
                        .font(.system(size: 10.5, weight: .bold, design: .monospaced))
                        .foregroundColor(UltronTheme.goldBright)

                    if let pc = appState.features.pcTelemetry {
                        telemetryBar(label: "PC CPU (\(pc.hostname))", value: pc.cpuPercent, accent: UltronTheme.goldBright)
                        telemetryBar(label: "PC RAM", value: pc.ramPercent, accent: UltronTheme.crimsonBright)
                        telemetryBar(label: "PC DISK", value: pc.diskPercent, accent: UltronTheme.gold)
                    } else {
                        Text("PC Telemetry standing by — link LAN Wi-Fi or 5G HTTPS Tunnel in Settings.")
                            .font(.caption)
                            .foregroundColor(UltronTheme.textSecondary)
                    }

                    HStack(spacing: 12) {
                        statBadge(title: "IPHONE BATT", value: "\(appState.batteryPercent)%", accent: UltronTheme.goldBright)
                        statBadge(title: "GMAIL UNREAD", value: "\(appState.unreadEmails)", accent: UltronTheme.crimsonBright)
                        statBadge(title: "WHATSAPP/CALLS", value: "\(appState.comms.unreadWhatsapp + appState.comms.missedCalls)", accent: UltronTheme.gold)
                    }
                }
                .padding(14)
                .background(RoundedRectangle(cornerRadius: 14).fill(UltronTheme.panelDark))
                .overlay(RoundedRectangle(cornerRadius: 14).stroke(UltronTheme.glassBorder, lineWidth: 1))

                // Active Autonomous Mission Progress
                if let mission = appState.features.activeMission {
                    VStack(alignment: .leading, spacing: 6) {
                        HStack {
                            Text("ACTIVE MISSION · \(mission.status.uppercased())")
                                .font(.system(size: 10.5, weight: .bold, design: .monospaced))
                                .foregroundColor(UltronTheme.crimsonBright)
                            Spacer()
                            Text("\(mission.progressPercent)%")
                                .font(.caption.bold().monospaced())
                                .foregroundColor(UltronTheme.goldBright)
                        }
                        Text(mission.goal)
                            .font(.system(size: 13, weight: .semibold))
                            .foregroundColor(UltronTheme.textPrimary)
                        ProgressView(value: Double(mission.progressPercent), total: 100.0)
                            .tint(UltronTheme.goldBright)
                        Text(mission.currentStepLabel.isEmpty ? mission.resultSummary : mission.currentStepLabel)
                            .font(.caption)
                            .foregroundColor(UltronTheme.textSecondary)
                    }
                    .padding(14)
                    .background(RoundedRectangle(cornerRadius: 14).fill(UltronTheme.panelDark))
                    .overlay(RoundedRectangle(cornerRadius: 14).stroke(UltronTheme.crimson.opacity(0.6), lineWidth: 1))
                }
            }
        }
    }

    private func telemetryBar(label: String, value: Double, accent: Color) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(label)
                    .font(.caption2.monospaced())
                    .foregroundColor(UltronTheme.textSecondary)
                Spacer()
                Text(String(format: "%.0f%%", value))
                    .font(.caption2.bold().monospaced())
                    .foregroundColor(accent)
            }
            ProgressView(value: min(100.0, max(0.0, value)), total: 100.0)
                .tint(accent)
        }
    }

    private func statBadge(title: String, value: String, accent: Color) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title)
                .font(.system(size: 8.5, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.textSecondary)
            Text(value)
                .font(.system(size: 15, weight: .bold, design: .monospaced))
                .foregroundColor(accent)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(9)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.black.opacity(0.65)))
    }
}
