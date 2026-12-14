import Foundation
import UIKit

@MainActor
final class CommsActivityManager: ObservableObject {
    @Published var entries: [CommsActivityEntry] = []
    @Published var unreadWhatsapp: Int = 0
    @Published var missedCalls: Int = 0
    @Published var screenedCalls: Int = 0
    @Published var voicemailCount: Int = 0
    @Published var isSyncing: Bool = false

    private let cacheKey = "ultron_comms_activity_v1"
    private static let isoFormatter = ISO8601DateFormatter()

    init() {
        loadCache()
    }

    private func loadCache() {
        guard let data = UserDefaults.standard.data(forKey: cacheKey),
              let decoded = try? JSONDecoder().decode([CommsActivityEntry].self, from: data) else {
            return
        }
        entries = decoded
        recomputeCounts()
    }

    private func saveCache() {
        if let data = try? JSONEncoder().encode(Array(entries.prefix(120))) {
            UserDefaults.standard.set(data, forKey: cacheKey)
        }
        recomputeCounts()
    }

    private func recomputeCounts() {
        unreadWhatsapp = entries.filter { $0.kind == "whatsapp" && !$0.read }.count
        missedCalls = entries.filter { $0.kind == "call" && $0.status == "missed" && !$0.read }.count
        screenedCalls = entries.filter { $0.kind == "call" && ($0.status == "screened" || $0.status == "busy_replied") }.count
        voicemailCount = entries.filter { $0.kind == "voicemail" }.count
    }

    func addVoicemailNote(
        caller: String,
        phone: String = "",
        note: String,
        source: String = "iphone_voicemail"
    ) {
        let cleanTitle = caller.trimmingCharacters(in: .whitespacesAndNewlines)
        let cleanPhone = phone.trimmingCharacters(in: .whitespacesAndNewlines)
        let cleanNote = note.trimmingCharacters(in: .whitespacesAndNewlines)
        let entry = CommsActivityEntry(
            id: "vm_\(UUID().uuidString.prefix(8).lowercased())",
            kind: "voicemail",
            title: cleanTitle.isEmpty ? (cleanPhone.isEmpty ? "Caller" : cleanPhone) : cleanTitle,
            phone: cleanPhone,
            body: cleanNote,
            direction: "incoming",
            status: "voicemail_note",
            source: source,
            read: false,
            timestamp: Self.isoFormatter.string(from: Date())
        )
        entries.insert(entry, at: 0)
        saveCache()
    }

    func buildBusyGreeting(caller: String = "", operatorName: String = "Shannu") -> String {
        let op = operatorName.trimmingCharacters(in: .whitespacesAndNewlines)
        let name = op.isEmpty ? "Shannu" : op
        let who = caller.trimmingCharacters(in: .whitespacesAndNewlines)
        let address = who.isEmpty ? "" : " \(who)"
        return "Hello\(address), this is ULTRON, \(name)'s AI assistant. \(name) is busy right now — please leave a message after the tone and I will deliver it to him right away."
    }

    func addCallLog(
        caller: String,
        phone: String = "",
        direction: String = "incoming",
        status: String = "missed",
        note: String = "",
        source: String = "iphone"
    ) {
        let cleanTitle = caller.trimmingCharacters(in: .whitespacesAndNewlines)
        let cleanPhone = phone.trimmingCharacters(in: .whitespacesAndNewlines)
        let entry = CommsActivityEntry(
            id: "call_\(UUID().uuidString.prefix(8).lowercased())",
            kind: "call",
            title: cleanTitle.isEmpty ? (cleanPhone.isEmpty ? "Unknown Caller" : cleanPhone) : cleanTitle,
            phone: cleanPhone,
            body: note.trimmingCharacters(in: .whitespacesAndNewlines),
            direction: direction,
            status: status,
            source: source,
            read: status == "answered" || status == "outgoing",
            timestamp: Self.isoFormatter.string(from: Date())
        )
        entries.insert(entry, at: 0)
        saveCache()
    }

    func addWhatsAppEntry(
        sender: String,
        phone: String = "",
        text: String,
        direction: String = "incoming",
        source: String = "iphone"
    ) {
        let cleanSender = sender.trimmingCharacters(in: .whitespacesAndNewlines)
        let cleanText = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleanText.isEmpty else { return }
        let entry = CommsActivityEntry(
            id: "wa_\(UUID().uuidString.prefix(8).lowercased())",
            kind: "whatsapp",
            title: cleanSender.isEmpty ? "WhatsApp Contact" : cleanSender,
            phone: phone.trimmingCharacters(in: .whitespacesAndNewlines),
            body: cleanText,
            direction: direction,
            status: direction == "outgoing" ? "sent" : "received",
            source: source,
            read: direction == "outgoing",
            timestamp: Self.isoFormatter.string(from: Date())
        )
        entries.insert(entry, at: 0)
        saveCache()
    }

    func markAllRead() {
        for idx in entries.indices {
            entries[idx].read = true
        }
        saveCache()
    }

    func syncWithPC(client: UltronClient, settings: UltronSettingsStore) async {
        guard !isSyncing else { return }
        isSyncing = true
        defer { isSyncing = false }

        if let env = await client.fetchCommsActivity(settings: settings, limit: 60) {
            var byId: [String: CommsActivityEntry] = [:]
            for item in env.activities {
                byId[item.id] = item
            }
            for local in entries where byId[local.id] == nil {
                byId[local.id] = local
            }
            entries = byId.values.sorted { $0.timestamp > $1.timestamp }
            saveCache()
        }
    }

    @discardableResult
    func dialNumber(_ phone: String) -> Bool {
        let digits = String(phone.filter { Set("+0123456789").contains($0) })
        guard digits.count >= 3, let url = URL(string: "tel://\(digits)") else { return false }
        UIApplication.shared.open(url)
        return true
    }

    @discardableResult
    func openBusyWhatsApp(phone: String, caller: String, operatorName: String) -> Bool {
        let digits = String(phone.filter { Set("0123456789").contains($0) })
        let msg = buildBusyGreeting(caller: caller, operatorName: operatorName)
        let encoded = msg.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? msg
        let urlStr = digits.count >= 7
            ? "https://wa.me/\(digits)?text=\(encoded)"
            : "whatsapp://send?text=\(encoded)"
        guard let url = URL(string: urlStr) else { return false }
        UIApplication.shared.open(url)
        return true
    }

    @discardableResult
    func openBusySms(phone: String, caller: String, operatorName: String) -> Bool {
        let digits = String(phone.filter { Set("+0123456789").contains($0) })
        guard digits.count >= 3 else { return false }
        let msg = buildBusyGreeting(caller: caller, operatorName: operatorName)
        let encoded = msg.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? msg
        guard let url = URL(string: "sms:\(digits)&body=\(encoded)") else { return false }
        UIApplication.shared.open(url)
        return true
    }
}
