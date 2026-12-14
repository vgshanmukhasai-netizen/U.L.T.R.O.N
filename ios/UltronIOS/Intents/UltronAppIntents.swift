import AppIntents
import Foundation
import UIKit

@available(iOS 16.0, *)
struct StartUltronHUDIntent: AppIntent {
    static var title: LocalizedStringResource = "Start ULTRON HUD"
    static var description = IntentDescription("Automatically launch ULTRON HUD in always-on screensaver or active mode.")
    static var openAppWhenRun: Bool = true

    @MainActor
    func perform() async throws -> some IntentResult {
        if let url = URL(string: "ultron://hud") {
            await UIApplication.shared.open(url)
        }
        return .result()
    }
}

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
struct ReadWhatsAppMessageIntent: AppIntent {
    static var title: LocalizedStringResource = "Read Message with ULTRON"
    static var description = IntentDescription("Have ULTRON speak a forwarded or copied WhatsApp message aloud in ULTRON's voice.")
    static var openAppWhenRun: Bool = true

    @Parameter(title: "Message Text", default: "")
    var messageText: String

    @MainActor
    func perform() async throws -> some IntentResult {
        let trimmed = messageText.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty {
            if let url = URL(string: "ultron://whatsapp") {
                await UIApplication.shared.open(url)
            }
        } else if let encoded = trimmed.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed),
                  let url = URL(string: "ultron://read?text=\(encoded)") {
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
struct LogCallToUltronIntent: AppIntent {
    static var title: LocalizedStringResource = "Log Call to ULTRON"
    static var description = IntentDescription("Record a missed or incoming phone call into ULTRON's Activity Hub.")
    static var openAppWhenRun: Bool = true

    @Parameter(title: "Caller Name", default: "")
    var callerName: String

    @Parameter(title: "Phone Number", default: "")
    var phoneNumber: String

    @MainActor
    func perform() async throws -> some IntentResult {
        let c = callerName.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? ""
        let p = phoneNumber.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? ""
        if let url = URL(string: "ultron://logcall?caller=\(c)&phone=\(p)") {
            await UIApplication.shared.open(url)
        }
        return .result()
    }
}

@available(iOS 16.0, *)
struct BusyCallScreenIntent: AppIntent {
    static var title: LocalizedStringResource = "ULTRON Busy Call Greeting"
    static var description = IntentDescription("On explicit command, have ULTRON tell a caller Shannu is busy and record their message.")
    static var openAppWhenRun: Bool = true

    @MainActor
    func perform() async throws -> some IntentResult {
        if let url = URL(string: "ultron://busyscreen") {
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
            intent: StartUltronHUDIntent(),
            phrases: [
                "Start \(.applicationName)",
                "Start \(.applicationName) HUD",
            ],
            shortTitle: "Start ULTRON HUD",
            systemImageName: "power"
        )
        AppShortcut(
            intent: ReadWhatsAppMessageIntent(),
            phrases: [
                "Read WhatsApp with \(.applicationName)",
                "Read my messages with \(.applicationName)",
            ],
            shortTitle: "Read WhatsApp",
            systemImageName: "message.circle.fill"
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
        AppShortcut(
            intent: BusyCallScreenIntent(),
            phrases: [
                "Tell caller I am busy with \(.applicationName)",
                "Screen call with \(.applicationName)",
            ],
            shortTitle: "Busy Call Greeting",
            systemImageName: "phone.arrow.up.right"
        )
        AppShortcut(
            intent: LogCallToUltronIntent(),
            phrases: [
                "Log call in \(.applicationName)",
            ],
            shortTitle: "Log Call to ULTRON",
            systemImageName: "phone.badge.plus"
        )
    }
}
