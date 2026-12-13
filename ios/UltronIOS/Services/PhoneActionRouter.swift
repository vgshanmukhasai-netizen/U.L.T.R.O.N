import Foundation
import UIKit

enum PhoneActionRouter {
    static let quickApps: [UltronQuickApp] = [
        UltronQuickApp(id: "ytmusic", name: "YT Music", icon: "music.note", scheme: "youtubemusic://", accent: UltronTheme.crimsonBright),
        UltronQuickApp(id: "music", name: "Apple Music", icon: "headphones", scheme: "music://", accent: UltronTheme.goldBright),
        UltronQuickApp(id: "mail", name: "Mail", icon: "envelope.fill", scheme: "mailto:", accent: UltronTheme.gold),
        UltronQuickApp(id: "calendar", name: "Calendar", icon: "calendar", scheme: "calshow://", accent: UltronTheme.goldBright),
        UltronQuickApp(id: "notes", name: "Notes", icon: "note.text", scheme: "mobilenotes://", accent: UltronTheme.amber),
        UltronQuickApp(id: "maps", name: "Maps", icon: "map.fill", scheme: "maps://", accent: UltronTheme.gold),
        UltronQuickApp(id: "phone", name: "Phone", icon: "phone.fill", scheme: "tel://", accent: UltronTheme.crimson),
        UltronQuickApp(id: "messages", name: "Messages", icon: "message.fill", scheme: "sms://", accent: UltronTheme.goldBright),
    ]

    @MainActor
    static func openScheme(_ scheme: String) -> Bool {
        guard let url = URL(string: scheme) else { return false }
        if UIApplication.shared.canOpenURL(url) {
            UIApplication.shared.open(url)
            return true
        }
        return false
    }

    @MainActor
    static func openMusic() -> Bool {
        if openScheme("youtubemusic://") { return true }
        if openScheme("music://") { return true }
        if let web = URL(string: "https://music.youtube.com/") {
            UIApplication.shared.open(web)
            return true
        }
        return false
    }

    @MainActor
    static func openWebSearch(_ query: String) -> Bool {
        let encoded = query.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? query
        guard let url = URL(string: "https://www.google.com/search?q=\(encoded)") else { return false }
        UIApplication.shared.open(url)
        return true
    }

    @MainActor
    static func tryHandleLocally(_ rawText: String) -> String? {
        let lower = rawText.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()

        if lower == "open calendar on iphone" || lower == "open my iphone calendar" {
            return openScheme("calshow://") ? "Opening Apple Calendar on your iPhone, Shannu." : nil
        }
        if lower == "open notes" || lower == "open apple notes" {
            return openScheme("mobilenotes://") ? "Opening Notes, Shannu." : nil
        }
        if lower == "open maps" || lower == "open apple maps" {
            return openScheme("maps://") ? "Opening Maps on your iPhone, Shannu." : nil
        }
        if lower == "open mail" || lower == "open iphone mail" {
            return openScheme("mailto:") ? "Opening Mail on your iPhone, Shannu." : nil
        }
        if lower == "open music on iphone" || lower == "open youtube music on iphone" {
            return openMusic() ? "Launching music on your iPhone, Shannu." : nil
        }
        if lower.hasPrefix("search iphone for ") || lower.hasPrefix("google ") {
            let query = lower
                .replacingOccurrences(of: "search iphone for ", with: "")
                .replacingOccurrences(of: "google ", with: "")
                .trimmingCharacters(in: .whitespacesAndNewlines)
            if !query.isEmpty && openWebSearch(query) {
                return "Searching Safari for '\(query)', Shannu."
            }
        }
        return nil
    }
}
