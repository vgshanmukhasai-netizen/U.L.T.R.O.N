import Foundation

final class UltronClient {
    private let lanSession: URLSession
    private let cloudSession: URLSession

    init() {
        let lanCfg = URLSessionConfiguration.default
        lanCfg.timeoutIntervalForRequest = 6.0
        lanCfg.timeoutIntervalForResource = 12.0
        self.lanSession = URLSession(configuration: lanCfg)

        let cloudCfg = URLSessionConfiguration.default
        cloudCfg.timeoutIntervalForRequest = 20.0
        cloudCfg.timeoutIntervalForResource = 30.0
        self.cloudSession = URLSession(configuration: cloudCfg)
    }

    private func normalizedBaseUrl(_ raw: String) -> String {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return "" }
        let withScheme = trimmed.hasPrefix("http://") || trimmed.hasPrefix("https://") ? trimmed : "http://\(trimmed)"
        return withScheme.hasSuffix("/") ? String(withScheme.dropLast()) : withScheme
    }

    func fetchStatus(settings: UltronSettingsStore) async -> UltronRemoteStatus {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty, let url = URL(string: "\(base)/api/status") else {
            return UltronRemoteStatus(
                pcOnline: false,
                unreadEmails: 0,
                upcomingEvents: 0,
                activeModel: settings.geminiApiKey.isEmpty ? "Offline" : "Gemini 2.5 Flash"
            )
        }

        var req = URLRequest(url: url)
        req.httpMethod = "GET"
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }

        do {
            let (data, response) = try await lanSession.data(for: req)
            guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
                return UltronRemoteStatus(
                    pcOnline: false,
                    unreadEmails: 0,
                    upcomingEvents: 0,
                    activeModel: settings.geminiApiKey.isEmpty ? "PC Auth Error" : "Gemini Cloud"
                )
            }
            if let json = try JSONSerialization.jsonObject(with: data) as? [String: Any] {
                let google = json["google"] as? [String: Any] ?? [:]
                let unread = (google["unread_count"] as? Int) ?? 0
                let events = (google["upcoming_events_count"] as? Int) ?? 0
                let model = (json["active_model"] as? String) ?? "PC ULTRON"
                return UltronRemoteStatus(pcOnline: true, unreadEmails: unread, upcomingEvents: events, activeModel: model)
            }
        } catch {
            // Fall through to standalone Gemini indicator
        }

        return UltronRemoteStatus(
            pcOnline: false,
            unreadEmails: 0,
            upcomingEvents: 0,
            activeModel: settings.geminiApiKey.isEmpty ? "Standalone" : "Gemini 2.5 Flash"
        )
    }

    func sendQuery(_ text: String, settings: UltronSettingsStore, history: [UltronMessage]) async -> UltronMessage {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        if !base.isEmpty, let url = URL(string: "\(base)/api/chat") {
            var req = URLRequest(url: url)
            req.httpMethod = "POST"
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            if !settings.pcToken.isEmpty {
                req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
            }
            let body: [String: Any] = ["message": text, "source": "iphone"]
            req.httpBody = try? JSONSerialization.data(withJSONObject: body)

            do {
                let (data, response) = try await lanSession.data(for: req)
                if let http = response as? HTTPURLResponse, http.statusCode == 200,
                   let json = try JSONSerialization.jsonObject(with: data) as? [String: Any],
                   let assistant = json["assistant"] as? [String: Any],
                   let content = assistant["content"] as? String {
                    let badge = (assistant["badge"] as? String) ?? "PC ULTRON"
                    return UltronMessage(role: .assistant, content: content, badge: badge)
                }
            } catch {
                // Fall back seamlessly to direct Gemini API
            }
        }

        return await queryGeminiDirect(text, settings: settings, history: history)
    }

    func runSkill(_ skillId: String, fallbackLabel: String, settings: UltronSettingsStore) async -> UltronMessage {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        if !base.isEmpty, let url = URL(string: "\(base)/api/tutor/skills/\(skillId)/run") {
            var req = URLRequest(url: url)
            req.httpMethod = "POST"
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            if !settings.pcToken.isEmpty {
                req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
            }
            req.httpBody = Data("{}".utf8)
            do {
                let (data, response) = try await lanSession.data(for: req)
                if let http = response as? HTTPURLResponse, http.statusCode == 200,
                   let json = try JSONSerialization.jsonObject(with: data) as? [String: Any],
                   let assistant = json["assistant"] as? [String: Any],
                   let content = assistant["content"] as? String {
                    let badge = (assistant["badge"] as? String) ?? "PC · SKILL"
                    return UltronMessage(role: .assistant, content: content, badge: badge)
                }
            } catch {
                // Fallback below
            }
        }

        return await sendQuery("Run \(fallbackLabel)", settings: settings, history: [])
    }

    private func queryGeminiDirect(_ text: String, settings: UltronSettingsStore, history: [UltronMessage]) async -> UltronMessage {
        let key = settings.geminiApiKey.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !key.isEmpty else {
            return UltronMessage(
                role: .assistant,
                content: "I'm ready on your iPhone, \(settings.operatorName). Open Settings (gear icon) to pair with your PC ULTRON IP or add a Gemini API Key for standalone 5G mode.",
                badge: "SETUP NEEDED"
            )
        }

        guard let url = URL(string: "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=\(key)") else {
            return UltronMessage(role: .assistant, content: "Invalid Gemini endpoint configuration.", badge: "ERROR")
        }

        let recentTurns = history.suffix(8).map { msg -> [String: Any] in
            [
                "role": msg.role == .assistant ? "model" : "user",
                "parts": [["text": msg.content]],
            ]
        }

        let systemInstruction = """
        You are ULTRON — \(settings.operatorName)'s loyal best friend and J.A.R.V.I.S.-style AI companion running natively on his iPhone 15.
        Keep replies crisp, warm, natural, and voice-friendly unless he asks for technical depth.
        """

        var payload: [String: Any] = [
            "system_instruction": ["parts": [["text": systemInstruction]]],
            "contents": recentTurns.isEmpty ? [["role": "user", "parts": [["text": text]]]] : recentTurns,
        ]
        if let last = recentTurns.last,
           let parts = last["parts"] as? [[String: Any]],
           (parts.first?["text"] as? String) != text {
            var updated = recentTurns
            updated.append(["role": "user", "parts": [["text": text]]])
            payload["contents"] = updated
        }

        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try? JSONSerialization.data(withJSONObject: payload)

        do {
            let (data, response) = try await cloudSession.data(for: req)
            guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
                return UltronMessage(
                    role: .assistant,
                    content: "Gemini cloud request returned an error. Check your API key in Settings.",
                    badge: "GEMINI · ERROR"
                )
            }
            if let json = try JSONSerialization.jsonObject(with: data) as? [String: Any],
               let candidates = json["candidates"] as? [[String: Any]],
               let content = candidates.first?["content"] as? [String: Any],
               let parts = content["parts"] as? [[String: Any]],
               let replyText = parts.first?["text"] as? String {
                return UltronMessage(
                    role: .assistant,
                    content: replyText.trimmingCharacters(in: .whitespacesAndNewlines),
                    badge: "GEMINI 2.5 FLASH · IPHONE"
                )
            }
        } catch {
            return UltronMessage(
                role: .assistant,
                content: "Could not reach PC ULTRON or Gemini cloud right now: \(error.localizedDescription)",
                badge: "OFFLINE"
            )
        }

        return UltronMessage(role: .assistant, content: "Received an empty response.", badge: "GEMINI")
    }
}
