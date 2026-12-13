import SwiftUI
import UIKit

@MainActor
final class AppState: ObservableObject {
    @Published var settings = UltronSettingsStore()
    @Published var messages: [UltronMessage] = [
        UltronMessage(
            role: .assistant,
            content: "Online, Shannu. Always-on HUD armed — tap my core or speak anytime.",
            badge: "U.L.T.R.O.N · READY"
        )
    ]
    @Published var phase: AssistantPhase = .idle
    @Published var pcOnline: Bool = false
    @Published var unreadEmails: Int = 0
    @Published var upcomingEvents: Int = 0
    @Published var activeModel: String = "Standby"
    @Published var isScreensaverDimmed: Bool = false
    @Published var showAssistSheet: Bool = false
    @Published var showAppsSheet: Bool = false
    @Published var showSettingsSheet: Bool = false
    @Published var quickCommandPrompt: String = ""

    let client = UltronClient()
    let voice = VoiceAssistantManager()

    init() {
        applyIdleTimerPolicy()
    }

    func applyIdleTimerPolicy() {
        UIApplication.shared.isIdleTimerDisabled = settings.alwaysOnScreensaver
    }

    func refreshStatus() async {
        let status = await client.fetchStatus(settings: settings)
        pcOnline = status.pcOnline
        unreadEmails = status.unreadEmails
        upcomingEvents = status.upcomingEvents
        activeModel = status.activeModel
    }

    func wakeFromScreensaverAndAssist(startListening: Bool = false) {
        isScreensaverDimmed = false
        showAssistSheet = true
        if startListening {
            toggleVoiceCapture()
        }
    }

    func toggleVoiceCapture() {
        if voice.isListening {
            voice.stopListening()
            phase = .idle
            return
        }
        isScreensaverDimmed = false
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

    func sendUserQuery(_ rawText: String, speakReply: Bool = true) async {
        let cleaned = rawText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleaned.isEmpty else { return }

        isScreensaverDimmed = false
        messages.append(UltronMessage(role: .user, content: cleaned, badge: "SHANNU"))

        if let localReply = PhoneActionRouter.tryHandleLocally(cleaned) {
            messages.append(
                UltronMessage(role: .assistant, content: localReply, badge: "IPHONE · DIRECT")
            )
            if speakReply && settings.speakResponses {
                phase = .speaking
                voice.speak(localReply) { [weak self] in
                    self?.phase = .idle
                }
            } else {
                phase = .idle
            }
            return
        }

        phase = .thinking
        let reply = await client.sendQuery(cleaned, settings: settings, history: messages)
        messages.append(reply)

        if speakReply && settings.speakResponses {
            phase = .speaking
            voice.speak(reply.content) { [weak self] in
                self?.phase = .idle
            }
        } else {
            phase = .idle
        }
    }

    func triggerSkill(_ skillId: String, label: String) async {
        isScreensaverDimmed = false
        showAssistSheet = true
        phase = .thinking
        let reply = await client.runSkill(skillId, fallbackLabel: label, settings: settings)
        messages.append(reply)
        if settings.speakResponses {
            phase = .speaking
            voice.speak(reply.content) { [weak self] in
                self?.phase = .idle
            }
        } else {
            phase = .idle
        }
    }

    func handleDeepLink(_ url: URL) {
        let host = (url.host ?? "").lowercased()
        switch host {
        case "assist":
            wakeFromScreensaverAndAssist(startListening: true)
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
        default:
            wakeFromScreensaverAndAssist(startListening: false)
        }
    }
}

@main
struct UltronIOSApp: App {
    @StateObject private var appState = AppState()

    var body: some Scene {
        WindowGroup {
            MainHUDView()
                .environmentObject(appState)
                .preferredColorScheme(.dark)
                .onOpenURL { url in
                    appState.handleDeepLink(url)
                }
                .task {
                    appState.applyIdleTimerPolicy()
                    await appState.refreshStatus()
                }
        }
    }
}
