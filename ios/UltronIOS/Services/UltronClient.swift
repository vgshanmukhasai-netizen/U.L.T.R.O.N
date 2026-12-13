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

    private func cleanApiKey(_ raw: String) -> String {
        raw.trimmingCharacters(in: .whitespacesAndNewlines)
            .trimmingCharacters(in: CharacterSet(charactersIn: "\"'"))
            .replacingOccurrences(of: " ", with: "")
    }

    private func extractGoogleError(from data: Data, statusCode: Int) -> String {
        if let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let errObj = json["error"] as? [String: Any],
           let msg = errObj["message"] as? String {
            return "HTTP \(statusCode): \(msg)"
        }
        return "HTTP \(statusCode)"
    }

    func fetchStatus(settings: UltronSettingsStore) async -> UltronRemoteStatus {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty, let url = URL(string: "\(base)/api/status") else {
            return UltronRemoteStatus(
                pcOnline: false,
                unreadEmails: 0,
                upcomingEvents: 0,
                activeModel: "INSTANT DATASET"
            )
        }

        var req = URLRequest(url: url)
        req.httpMethod = "GET"
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }

        do {
            let (data, response) = try await lanSession.data(for: req)
            if let http = response as? HTTPURLResponse, http.statusCode == 200,
               let json = try JSONSerialization.jsonObject(with: data) as? [String: Any] {
                let google = json["google"] as? [String: Any] ?? [:]
                let unread = (google["unread_count"] as? Int) ?? 0
                let events = (google["upcoming_events_count"] as? Int) ?? 0
                let model = (json["active_model"] as? String) ?? "PC ULTRON"
                return UltronRemoteStatus(pcOnline: true, unreadEmails: unread, upcomingEvents: events, activeModel: model)
            }
        } catch {
            // Fall through
        }

        return UltronRemoteStatus(
            pcOnline: false,
            unreadEmails: 0,
            upcomingEvents: 0,
            activeModel: "INSTANT DATASET"
        )
    }

    @MainActor
    func verifyGeminiKey(settings: UltronSettingsStore) async -> GeminiVerifyResult {
        let key = cleanApiKey(settings.geminiApiKey)
        guard !key.isEmpty else {
            return GeminiVerifyResult(ok: false, model: settings.geminiModel, error: "Gemini API key is empty.")
        }

        settings.geminiApiKey = key
        let preferred = settings.geminiModel.trimmingCharacters(in: .whitespacesAndNewlines)
        let fallbacks = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite", "gemini-1.5-flash"]
        let candidates = (preferred.isEmpty ? [] : [preferred]) + fallbacks.filter { $0 != preferred }

        var lastErr = "Unable to connect to Gemini API."
        for model in candidates {
            guard let url = URL(string: "https://generativelanguage.googleapis.com/v1beta/models/\(model)") else { continue }
            var req = URLRequest(url: url)
            req.httpMethod = "GET"
            req.setValue(key, forHTTPHeaderField: "x-goog-api-key")

            do {
                let (data, response) = try await cloudSession.data(for: req)
                if let http = response as? HTTPURLResponse {
                    if http.statusCode == 200 {
                        settings.geminiModel = model
                        return GeminiVerifyResult(ok: true, model: model, error: nil)
                    }
                    lastErr = extractGoogleError(from: data, statusCode: http.statusCode)
                    if http.statusCode == 400 || http.statusCode == 401 || http.statusCode == 403 {
                        return GeminiVerifyResult(ok: false, model: model, error: lastErr)
                    }
                }
            } catch {
                lastErr = error.localizedDescription
            }
        }

        return GeminiVerifyResult(ok: false, model: preferred.isEmpty ? "gemini-2.5-flash" : preferred, error: lastErr)
    }

    func synthesizeUltronVoice(_ text: String, settings: UltronSettingsStore) async -> Data? {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty, let url = URL(string: "\(base)/api/voice/synthesize") else {
            return nil
        }

        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }
        req.httpBody = try? JSONSerialization.data(withJSONObject: ["text": text])

        do {
            let (data, response) = try await lanSession.data(for: req)
            if let http = response as? HTTPURLResponse, http.statusCode == 200, !data.isEmpty {
                return data
            }
        } catch {
            return nil
        }
        return nil
    }

    func fetchWhatsAppMessages(settings: UltronSettingsStore) async -> [RelayedMessage] {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty, let url = URL(string: "\(base)/api/mobile/messages/latest?app=whatsapp&limit=5") else {
            return []
        }

        var req = URLRequest(url: url)
        req.httpMethod = "GET"
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }

        do {
            let (data, response) = try await lanSession.data(for: req)
            guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
                return []
            }
            struct MessagesEnvelope: Codable {
                let messages: [RelayedMessage]
            }
            let decoded = try JSONDecoder().decode(MessagesEnvelope.self, from: data)
            return decoded.messages
        } catch {
            return []
        }
    }

    func sendViaPC(_ text: String, settings: UltronSettingsStore) async -> UltronMessage? {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty, let url = URL(string: "\(base)/api/chat") else {
            return nil
        }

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
            return nil
        }
        return nil
    }

    func runSkill(_ skillId: String, fallbackLabel: String, settings: UltronSettingsStore) async -> UltronMessage? {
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
                // Fall back below
            }
        }

        let (reply, _) = await queryGeminiDirect("Run \(fallbackLabel)", settings: settings, history: [])
        return reply
    }

    private func sanitizedGeminiContents(history: [UltronMessage], latestPrompt: String) -> [[String: Any]] {
        var merged: [(String, String)] = []

        for msg in history.suffix(10) {
            let clean = msg.content.trimmingCharacters(in: .whitespacesAndNewlines)
            if clean.isEmpty { continue }
            if msg.badge.contains("SETUP") || msg.badge.contains("ERROR") || msg.badge.contains("READY") || msg.badge.contains("OFFLINE") {
                continue
            }
            let role = msg.role == .assistant ? "model" : "user"
            // Gemini rejects conversations starting with 'model'
            if merged.isEmpty && role == "model" {
                continue
            }
            if let last = merged.last, last.0 == role {
                merged[merged.count - 1] = (role, "\(last.1)\n\n\(clean)")
            } else {
                merged.append((role, clean))
            }
        }

        let cleanPrompt = latestPrompt.trimmingCharacters(in: .whitespacesAndNewlines)
        if !cleanPrompt.isEmpty {
            if let last = merged.last, last.0 == "user" {
                if !last.1.hasSuffix(cleanPrompt) {
                    merged[merged.count - 1] = ("user", "\(last.1)\n\n\(cleanPrompt)")
                }
            } else {
                merged.append(("user", cleanPrompt))
            }
        }

        return merged.map { role, text in
            [
                "role": role,
                "parts": [["text": text]],
            ]
        }
    }

    func queryGeminiDirect(_ text: String, settings: UltronSettingsStore, history: [UltronMessage]) async -> (UltronMessage?, String?) {
        let key = cleanApiKey(settings.geminiApiKey)
        guard !key.isEmpty else {
            return (nil, "Gemini API key not configured.")
        }

        let systemInstruction = """
        You are ULTRON — \(settings.operatorName)'s loyal best friend and J.A.R.V.I.S.-style AI companion running natively on his iPhone 15.
        Keep replies crisp, warm, natural, and voice-friendly unless he asks for technical depth.
        """

        let contents = sanitizedGeminiContents(history: history, latestPrompt: text)
        let payload: [String: Any] = [
            "system_instruction": ["parts": [["text": systemInstruction]]],
            "contents": contents,
        ]
        guard let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            return (nil, "Failed to encode Gemini request.")
        }

        let preferred = settings.geminiModel.trimmingCharacters(in: .whitespacesAndNewlines)
        let candidates = (preferred.isEmpty ? [] : [preferred])
            + ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite"].filter { $0 != preferred }

        var lastError = "Gemini API unavailable."
        for model in candidates {
            guard let url = URL(string: "https://generativelanguage.googleapis.com/v1beta/models/\(model):generateContent") else {
                continue
            }
            var req = URLRequest(url: url)
            req.httpMethod = "POST"
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.setValue(key, forHTTPHeaderField: "x-goog-api-key")
            req.httpBody = bodyData

            do {
                let (data, response) = try await cloudSession.data(for: req)
                guard let http = response as? HTTPURLResponse else { continue }
                if http.statusCode != 200 {
                    lastError = extractGoogleError(from: data, statusCode: http.statusCode)
                    if http.statusCode == 404 || http.statusCode == 429 {
                        continue
                    }
                    return (nil, lastError)
                }
                if let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                   let candidatesArr = json["candidates"] as? [[String: Any]],
                   let content = candidatesArr.first?["content"] as? [String: Any],
                   let parts = content["parts"] as? [[String: Any]],
                   let replyText = parts.first?["text"] as? String {
                    return (
                        UltronMessage(
                            role: .assistant,
                            content: replyText.trimmingCharacters(in: .whitespacesAndNewlines),
                            badge: "GEMINI · \(model.uppercased())"
                        ),
                        nil
                    )
                }
            } catch {
                lastError = error.localizedDescription
            }
        }

        return (nil, lastError)
    }
}
