import AppIntents
import Foundation
import UIKit

@available(iOS 16.0, *)
struct OpenUltronAssistIntent: AppIntent {
    static var title: LocalizedStringResource = "Ask ULTRON"
    static var description = IntentDescription("Summon ULTRON HUD and start listening immediately.")
    static var openAppWhenRun: Bool = true

    @MainActor
    func perform() async throws -> some IntentResult {
        if let url = URL(string: "ultron://assist") {
            await UIApplication.shared.open(url)
        }
        return .result()
    }
}

@available(iOS 16.0, *)
struct UltronBriefingIntent: AppIntent {
    static var title: LocalizedStringResource = "ULTRON Morning Briefing"
    static var description = IntentDescription("Open ULTRON and check unread Gmail and Calendar schedule.")
    static var openAppWhenRun: Bool = true

    @MainActor
    func perform() async throws -> some IntentResult {
        if let url = URL(string: "ultron://briefing") {
           await UIApplication.shared.open(url)
        }
        return .result()
    }
}

@available(iOS 16.0, *)
struct UltronShortcutsProvider: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(
            intent: OpenUltronAssistIntent(),
            phrases: [
                "Ask \(.applicationName)",
                "Hey \(.applicationName)",
                "Summon \(.applicationName)",
            ],
            shortTitle: "Ask ULTRON",
            systemImageName: "mic.fill"
        )
        AppShortcut(
            intent: UltronBriefingIntent(),
            phrases: [
                "\(.applicationName) briefing",
                "Check \(.applicationName) briefing",
            ],
            shortTitle: "ULTRON Briefing",
            systemImageName: "alarm.fill"
        )
    }
}
