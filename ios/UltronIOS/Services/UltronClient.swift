import Foundation

final class UltronClient {
    private let lanSession: URLSession
    private let voiceSession: URLSession
    private let cloudSession: URLSession

    init() {
        let lanCfg = URLSessionConfiguration.default
        lanCfg.timeoutIntervalForRequest = 2.0
        lanCfg.timeoutIntervalForResource = 5.0
        self.lanSession = URLSession(configuration: lanCfg)

        let voiceCfg = URLSessionConfiguration.default
        voiceCfg.timeoutIntervalForRequest = 18.0
        voiceCfg.timeoutIntervalForResource = 28.0
        self.voiceSession = URLSession(configuration: voiceCfg)

        let cloudCfg = URLSessionConfiguration.default
        cloudCfg.timeoutIntervalForRequest = 20.0
        cloudCfg.timeoutIntervalForResource = 30.0
        self.cloudSession = URLSession(configuration: cloudCfg)
    }

    func isPrivateLanUrl(_ raw: String) -> Bool {
        let lower = normalizedBaseUrl(raw).lowercased()
        guard let host = URL(string: lower)?.host else { return false }
        return host.hasPrefix("192.168.")
            || host.hasPrefix("10.")
            || host.hasPrefix("172.16.")
            || host.hasPrefix("172.17.")
            || host.hasPrefix("172.18.")
            || host.hasPrefix("172.19.")
            || host.hasPrefix("172.2")
            || host.hasPrefix("172.30.")
            || host.hasPrefix("172.31.")
            || host == "127.0.0.1"
            || host == "localhost"
    }

    private func normalizedBaseUrl(_ raw: String) -> String {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return "" }
        let withScheme = trimmed.hasPrefix("http://") || trimmed.hasPrefix("https://") ? trimmed : "http://\(trimmed)"
        return withScheme.hasSuffix("/") ? String(withScheme.dropLast()) : withScheme
    }

    private func candidateBaseUrls(settings: UltronSettingsStore) -> [String] {
        var list: [String] = []
        let lan = normalizedBaseUrl(settings.pcBaseUrl)
        if !lan.isEmpty { list.append(lan) }
        let remote = normalizedBaseUrl(settings.pcRemoteUrl)
        if !remote.isEmpty && !list.contains(remote) { list.append(remote) }
        return list
    }

    private func sendPcRequest(
        path: String,
        method: String = "GET",
        settings: UltronSettingsStore,
        body: [String: Any]? = nil
    ) async -> (Data, HTTPURLResponse)? {
        let bases = candidateBaseUrls(settings: settings)
        guard !bases.isEmpty else { return nil }
        let bodyData = body.flatMap { try? JSONSerialization.data(withJSONObject: $0) }

        for base in bases {
            guard let url = URL(string: "\(base)\(path)") else { continue }
            var req = URLRequest(url: url)
            req.httpMethod = method
            if !settings.pcToken.isEmpty {
                req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
            }
            if let bodyData {
                req.setValue("application/json", forHTTPHeaderField: "Content-Type")
                req.httpBody = bodyData
            }
            let session = isPrivateLanUrl(base) ? lanSession : cloudSession
            do {
                let (data, resp) = try await session.data(for: req)
                if let http = resp as? HTTPURLResponse, http.statusCode == 200 {
                    return (data, http)
                }
            } catch {
                continue
            }
        }
        return nil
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
        if let (data, _) = await sendPcRequest(path: "/api/status", settings: settings),
           let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
            let google = json["google"] as? [String: Any] ?? [:]
            let unread = (google["unread_count"] as? Int) ?? 0
            let events = (google["upcoming_events_count"] as? Int) ?? 0
            let model = (json["active_model"] as? String) ?? "PC ULTRON"
            return UltronRemoteStatus(pcOnline: true, unreadEmails: unread, upcomingEvents: events, activeModel: model)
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
        let fallbacks = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash-lite", "gemini-1.5-flash"]
        let candidates = (preferred.isEmpty ? [] : [preferred]) + fallbacks.filter { $0 != preferred }

        let probePayload: [String: Any] = [
            "contents": [
                ["role": "user", "parts": [["text": "Reply OK"]]]
            ],
            "generationConfig": ["maxOutputTokens": 8],
        ]
        guard let probeBody = try? JSONSerialization.data(withJSONObject: probePayload) else {
            return GeminiVerifyResult(ok: false, model: settings.geminiModel, error: "Unable to build Gemini probe.")
        }

        var lastErr = "Unable to connect to Gemini API."
        for model in candidates {
            guard let url = URL(string: "https://generativelanguage.googleapis.com/v1beta/models/\(model):generateContent") else { continue }
            var req = URLRequest(url: url)
            req.httpMethod = "POST"
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.setValue(key, forHTTPHeaderField: "x-goog-api-key")
            req.httpBody = probeBody

            do {
                let (data, response) = try await cloudSession.data(for: req)
                if let http = response as? HTTPURLResponse {
                    if http.statusCode == 200 {
                        settings.geminiModel = model
                        return GeminiVerifyResult(ok: true, model: model, error: nil)
                    }
                    lastErr = extractGoogleError(from: data, statusCode: http.statusCode)
                    let lowerErr = lastErr.lowercased()
                    if http.statusCode == 401 || http.statusCode == 403 || lowerErr.contains("api key not valid") {
                        return GeminiVerifyResult(ok: false, model: model, error: lastErr)
                    }
                    if http.statusCode == 400 && !lowerErr.contains("model") {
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
            let (data, response) = try await voiceSession.data(for: req)
            if let http = response as? HTTPURLResponse, http.statusCode == 200, !data.isEmpty {
                return data
            }
        } catch {
            return nil
        }
        return nil
    }

    func synthesizeGeminiUltronVoice(_ text: String, settings: UltronSettingsStore) async -> (Data?, String?) {
        let key = cleanApiKey(settings.geminiApiKey)
        guard !key.isEmpty else {
            return (nil, "Gemini API key not configured.")
        }
        guard let url = URL(string: "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent") else {
            return (nil, "Invalid Gemini TTS URL.")
        }

        let voiceName = settings.geminiVoiceName.trimmingCharacters(in: .whitespacesAndNewlines)
        let selectedVoice = voiceName.isEmpty ? "Charon" : voiceName
        let spokenInput = String(text.prefix(650))
        let payload: [String: Any] = [
            "contents": [
                [
                    "parts": [
                        ["text": "Speak in a calm, deep, composed, authoritative male AI voice like J.A.R.V.I.S.: \(spokenInput)"]
                    ]
                ]
            ],
            "generationConfig": [
                "responseModalities": ["AUDIO"],
                "speechConfig": [
                    "voiceConfig": [
                        "prebuiltVoiceConfig": [
                            "voiceName": selectedVoice
                        ]
                    ]
                ],
            ],
        ]

        guard let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            return (nil, "Failed to encode Gemini voice payload.")
        }

        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue(key, forHTTPHeaderField: "x-goog-api-key")
        req.httpBody = bodyData

        do {
            let (data, response) = try await voiceSession.data(for: req)
            guard let http = response as? HTTPURLResponse else {
                return (nil, "No HTTP response from Gemini voice service.")
            }
            if http.statusCode != 200 {
                return (nil, extractGoogleError(from: data, statusCode: http.statusCode))
            }
            guard let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let candidates = json["candidates"] as? [[String: Any]],
                  let content = candidates.first?["content"] as? [String: Any],
                  let parts = content["parts"] as? [[String: Any]] else {
                return (nil, "Gemini voice returned empty audio candidates.")
            }
            for part in parts {
                if let inlineData = part["inlineData"] as? [String: Any],
                   let b64 = inlineData["data"] as? String,
                   let rawAudio = Data(base64Encoded: b64, options: .ignoreUnknownCharacters),
                   !rawAudio.isEmpty {
                    let mime = (inlineData["mimeType"] as? String ?? "audio/L16;rate=24000").lowercased()
                    if mime.contains("wav") || mime.contains("mpeg") || mime.contains("mp3") {
                        return (rawAudio, nil)
                    }
                    let rate = parseSampleRate(from: mime) ?? 24000
                    return (wrapPcmAsWav(rawAudio, sampleRate: rate), nil)
                }
            }
            return (nil, "No inline audio found in Gemini response.")
        } catch {
            return (nil, error.localizedDescription)
        }
    }

    private func parseSampleRate(from mimeType: String) -> Int? {
        guard let range = mimeType.range(of: "rate=") else { return nil }
        let suffix = mimeType[range.upperBound...]
        let digits = suffix.prefix { $0.isNumber }
        return Int(digits)
    }

    private func wrapPcmAsWav(_ pcm: Data, sampleRate: Int = 24000, channels: UInt16 = 1, bitsPerSample: UInt16 = 16) -> Data {
        let byteRate = UInt32(sampleRate) * UInt32(channels) * UInt32(bitsPerSample / 8)
        let blockAlign = channels * (bitsPerSample / 8)
        let dataSize = UInt32(pcm.count)
        let riffSize = UInt32(36) + dataSize

        var wav = Data(capacity: 44 + pcm.count)
        wav.append("RIFF".data(using: .ascii)!)
        var leRiff = riffSize.littleEndian
        wav.append(Data(bytes: &leRiff, count: 4))
        wav.append("WAVEfmt ".data(using: .ascii)!)
        var chunkSize = UInt32(16).littleEndian
        wav.append(Data(bytes: &chunkSize, count: 4))
        var audioFormat = UInt16(1).littleEndian
        wav.append(Data(bytes: &audioFormat, count: 2))
        var leChannels = channels.littleEndian
        wav.append(Data(bytes: &leChannels, count: 2))
        var leSampleRate = UInt32(sampleRate).littleEndian
        wav.append(Data(bytes: &leSampleRate, count: 4))
        var leByteRate = byteRate.littleEndian
        wav.append(Data(bytes: &leByteRate, count: 4))
        var leBlockAlign = blockAlign.littleEndian
        wav.append(Data(bytes: &leBlockAlign, count: 2))
        var leBits = bitsPerSample.littleEndian
        wav.append(Data(bytes: &leBits, count: 2))
        wav.append("data".data(using: .ascii)!)
        var leDataSize = dataSize.littleEndian
        wav.append(Data(bytes: &leDataSize, count: 4))
        wav.append(pcm)
        return wav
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

    func checkInDevice(
        settings: UltronSettingsStore,
        deviceId: String,
        name: String,
        lat: Double?,
        lon: Double?,
        accuracyM: Double?,
        address: String,
        batteryPercent: Int,
        isCharging: Bool
    ) async -> DeviceRegistrySnapshot? {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty, let url = URL(string: "\(base)/api/devices/checkin") else {
            return nil
        }

        var payload: [String: Any] = [
            "device_id": deviceId,
            "name": name,
            "platform": "ios",
            "address": address,
            "location_source": lat != nil ? "CoreLocation GPS" : "checkin",
            "battery_percent": batteryPercent,
            "is_charging": isCharging,
            "network_name": "Wi-Fi / Cellular",
            "status": "online",
        ]
        if let lat, let lon {
            payload["lat"] = lat
            payload["lon"] = lon
        }
        if let accuracyM {
            payload["accuracy_m"] = accuracyM
        }

        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }
        req.httpBody = try? JSONSerialization.data(withJSONObject: payload)

        do {
            let (data, response) = try await lanSession.data(for: req)
            guard let http = response as? HTTPURLResponse, http.statusCode == 200 else { return nil }
            struct CheckinEnvelope: Codable {
                let registry: DeviceRegistrySnapshot?
                let pending_commands: [DeviceCommandItem]?
                let laptop: TrackedDeviceInfo?
                let device: TrackedDeviceInfo?
                let distance_meters: Double?
            }
            let env = try JSONDecoder().decode(CheckinEnvelope.self, from: data)
            if let reg = env.registry {
                return DeviceRegistrySnapshot(
                    laptop: reg.laptop ?? env.laptop,
                    primary_mobile: reg.primary_mobile ?? env.device,
                    devices: reg.devices,
                    distance_meters: reg.distance_meters ?? env.distance_meters,
                    pending_commands: env.pending_commands ?? reg.pending_commands,
                    updated_at: reg.updated_at
                )
            }
            return DeviceRegistrySnapshot(
                laptop: env.laptop,
                primary_mobile: env.device,
                devices: nil,
                distance_meters: env.distance_meters,
                pending_commands: env.pending_commands,
                updated_at: nil
            )
        } catch {
            return nil
        }
    }

    func fetchDeviceRegistry(settings: UltronSettingsStore, refreshLaptop: Bool = false) async -> DeviceRegistrySnapshot? {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty,
              let url = URL(string: "\(base)/api/devices/registry\(refreshLaptop ? "?refresh=true" : "")") else {
            return nil
        }
        var req = URLRequest(url: url)
        req.httpMethod = "GET"
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }
        do {
            let (data, response) = try await lanSession.data(for: req)
            guard let http = response as? HTTPURLResponse, http.statusCode == 200 else { return nil }
            return try JSONDecoder().decode(DeviceRegistrySnapshot.self, from: data)
        } catch {
            return nil
        }
    }

    func ringLaptop(settings: UltronSettingsStore) async -> Bool {
        let res = await sendPcRequest(
            path: "/api/devices/ring",
            method: "POST",
            settings: settings,
            body: [
                "target_device_id": "windows-laptop",
                "message": "Locator ping from \(settings.operatorName)'s iPhone 15! Right here on your desk.",
            ]
        )
        return res != nil
    }

    func lockLaptop(settings: UltronSettingsStore) async -> Bool {
        let res = await sendPcRequest(
            path: "/api/devices/command",
            method: "POST",
            settings: settings,
            body: [
                "target_device_id": "windows-laptop",
                "action": "lock_laptop",
                "message": "Remote lock from iPhone 15",
            ]
        )
        return res != nil
    }

    func ackDeviceCommand(commandId: String, settings: UltronSettingsStore) async {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty, let url = URL(string: "\(base)/api/devices/commands/\(commandId)/ack") else {
            return
        }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }
        _ = try? await lanSession.data(for: req)
    }

    func fetchCommsActivity(settings: UltronSettingsStore, limit: Int = 50) async -> CommsActivityEnvelope? {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty, let url = URL(string: "\(base)/api/comms/activity?limit=\(limit)") else {
            return nil
        }
        var req = URLRequest(url: url)
        req.httpMethod = "GET"
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }
        do {
            let (data, response) = try await lanSession.data(for: req)
            guard let http = response as? HTTPURLResponse, http.statusCode == 200 else { return nil }
            return try JSONDecoder().decode(CommsActivityEnvelope.self, from: data)
        } catch {
            return nil
        }
    }

    func logCallToPC(
        settings: UltronSettingsStore,
        caller: String,
        phone: String,
        direction: String = "incoming",
        status: String = "missed",
        note: String = ""
    ) async -> Bool {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty, let url = URL(string: "\(base)/api/comms/calls") else {
            return false
        }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }
        req.httpBody = try? JSONSerialization.data(withJSONObject: [
            "caller": caller,
            "phone": phone,
            "direction": direction,
            "status": status,
            "note": note,
            "source": "iphone",
        ])
        do {
            let (_, response) = try await lanSession.data(for: req)
            return (response as? HTTPURLResponse)?.statusCode == 200
        } catch {
            return false
        }
    }

    func logWhatsappToPC(
        settings: UltronSettingsStore,
        sender: String,
        phone: String = "",
        text: String,
        direction: String = "incoming"
    ) async -> Bool {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty, let url = URL(string: "\(base)/api/comms/whatsapp") else {
            return false
        }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }
        req.httpBody = try? JSONSerialization.data(withJSONObject: [
            "sender": sender,
            "phone": phone,
            "text": text,
            "direction": direction,
            "source": "iphone",
        ])
        do {
            let (_, response) = try await lanSession.data(for: req)
            return (response as? HTTPURLResponse)?.statusCode == 200
        } catch {
            return false
        }
    }

    func triggerBusyCallbackOnPC(
        settings: UltronSettingsStore,
        caller: String,
        phone: String,
        customMessage: String = ""
    ) async -> Bool {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty, let url = URL(string: "\(base)/api/comms/busy-callback") else {
            return false
        }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }
        req.httpBody = try? JSONSerialization.data(withJSONObject: [
            "caller": caller,
            "phone": phone,
            "custom_message": customMessage,
            "send_twilio": true,
        ])
        do {
            let (_, response) = try await lanSession.data(for: req)
            return (response as? HTTPURLResponse)?.statusCode == 200
        } catch {
            return false
        }
    }

    func sendViaPC(_ text: String, settings: UltronSettingsStore) async -> UltronMessage? {
        if let (data, _) = await sendPcRequest(
            path: "/api/chat",
            method: "POST",
            settings: settings,
            body: ["message": text, "source": "iphone"]
        ),
        let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let assistant = json["assistant"] as? [String: Any],
        let content = assistant["content"] as? String {
            let badge = (assistant["badge"] as? String) ?? "PC ULTRON"
            return UltronMessage(role: .assistant, content: content, badge: badge)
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

    func queryGeminiDirect(
        _ text: String,
        settings: UltronSettingsStore,
        history: [UltronMessage],
        customSystemPrompt: String? = nil
    ) async -> (UltronMessage?, String?) {
        let key = cleanApiKey(settings.geminiApiKey)
        guard !key.isEmpty else {
            return (nil, "Gemini API key not configured.")
        }

        let systemInstruction = customSystemPrompt ?? """
        You are ULTRON — \(settings.operatorName)'s loyal best friend and J.A.R.V.I.S.-style AI companion running natively on his iPhone 15.
        Keep replies crisp, warm, natural, and voice-friendly unless he asks for technical depth.
        """

        let contents = sanitizedGeminiContents(history: history, latestPrompt: text)
        let payload: [String: Any] = [
            "systemInstruction": ["parts": [["text": systemInstruction]]],
            "contents": contents,
        ]
        guard let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            return (nil, "Failed to encode Gemini request.")
        }

        let preferred = settings.geminiModel.trimmingCharacters(in: .whitespacesAndNewlines)
        let candidates = (preferred.isEmpty ? [] : [preferred])
            + ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash-lite", "gemini-1.5-flash"].filter { $0 != preferred }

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
                    if http.statusCode == 404 || http.statusCode == 429 || http.statusCode == 503 {
                        continue
                    }
                    return (nil, lastError)
                }
                if let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                    if let candidatesArr = json["candidates"] as? [[String: Any]],
                       let content = candidatesArr.first?["content"] as? [String: Any],
                       let parts = content["parts"] as? [[String: Any]] {
                        let joined = parts.compactMap { $0["text"] as? String }.joined(separator: "\n")
                            .trimmingCharacters(in: .whitespacesAndNewlines)
                        if !joined.isEmpty {
                            return (
                                UltronMessage(
                                    role: .assistant,
                                    content: joined,
                                    badge: "GEMINI · \(model.uppercased())"
                                ),
                                nil
                            )
                        }
                    }
                    if let feedback = json["promptFeedback"] as? [String: Any],
                       let blockReason = feedback["blockReason"] as? String {
                        return (nil, "Gemini safety filter: \(blockReason)")
                    }
                    lastError = "Gemini returned an empty response."
                }
            } catch {
                lastError = error.localizedDescription
            }
        }

        return (nil, lastError)
    }

    // MARK: - Full ULTRON OS PC + 5G+ Parity Endpoints

    private func makeLanRequest(path: String, method: String = "GET", settings: UltronSettingsStore, body: [String: Any]? = nil) -> URLRequest? {
        guard let base = candidateBaseUrls(settings: settings).first,
              let url = URL(string: "\(base)\(path)") else { return nil }
        var req = URLRequest(url: url)
        req.httpMethod = method
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }
        if let body {
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try? JSONSerialization.data(withJSONObject: body)
        }
        return req
    }

    func setPersonalityOnPC(_ personalityId: String, settings: UltronSettingsStore) async -> Bool {
        guard let req = makeLanRequest(path: "/api/personality", method: "POST", settings: settings, body: ["personality_id": personalityId]) else {
            return false
        }
        guard let (_, resp) = try? await lanSession.data(for: req) else { return false }
        return (resp as? HTTPURLResponse)?.statusCode == 200
    }

    func fetchMemoryFromPC(settings: UltronSettingsStore) async -> [String] {
        guard let req = makeLanRequest(path: "/api/memory", settings: settings),
              let (data, resp) = try? await lanSession.data(for: req),
              (resp as? HTTPURLResponse)?.statusCode == 200,
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let profile = json["profile"] as? [String: Any],
              let facts = profile["facts"] as? [String] else {
            return []
        }
        return facts
    }

    func addMemoryFactToPC(_ fact: String, settings: UltronSettingsStore) async -> Bool {
        guard let req = makeLanRequest(path: "/api/memory/fact", method: "POST", settings: settings, body: ["fact": fact]),
              let (_, resp) = try? await lanSession.data(for: req) else { return false }
        return (resp as? HTTPURLResponse)?.statusCode == 200
    }

    func deleteMemoryFactFromPC(_ keyword: String, settings: UltronSettingsStore) async -> Bool {
        let encoded = keyword.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? keyword
        guard let req = makeLanRequest(path: "/api/memory/fact?keyword=\(encoded)", method: "DELETE", settings: settings),
              let (_, resp) = try? await lanSession.data(for: req) else { return false }
        return (resp as? HTTPURLResponse)?.statusCode == 200
    }

    func fetchTutorStatusFromPC(settings: UltronSettingsStore) async -> ([TutorLessonItem], [TutorSkillItem]) {
        guard let req = makeLanRequest(path: "/api/tutor/status", settings: settings),
              let (data, resp) = try? await lanSession.data(for: req),
              (resp as? HTTPURLResponse)?.statusCode == 200,
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return ([], [])
        }
        var lessons: [TutorLessonItem] = []
        if let arr = json["lessons"] as? [[String: Any]] {
            for item in arr {
                if let id = item["id"] as? String, let title = item["title"] as? String, let rule = item["rule"] as? String {
                    lessons.append(TutorLessonItem(
                        id: id,
                        title: title,
                        rule: rule,
                        category: (item["category"] as? String) ?? "custom",
                        enabled: (item["enabled"] as? Bool) ?? true
                    ))
                }
            }
        }
        var skills: [TutorSkillItem] = []
        if let arr = json["skills"] as? [[String: Any]] {
            for item in arr {
                if let id = item["id"] as? String, let name = item["name"] as? String {
                    skills.append(TutorSkillItem(
                        id: id,
                        name: name,
                        description: (item["description"] as? String) ?? "",
                        commandPrompt: "Run \(name)",
                        runCount: (item["run_count"] as? Int) ?? 0
                    ))
                }
            }
        }
        return (lessons, skills)
    }

    func addTutorLessonToPC(title: String, rule: String, category: String = "custom", settings: UltronSettingsStore) async -> Bool {
        guard let req = makeLanRequest(
            path: "/api/tutor/lessons",
            method: "POST",
            settings: settings,
            body: ["title": title, "rule": rule, "category": category, "priority": 4]
        ),
        let (_, resp) = try? await lanSession.data(for: req) else { return false }
        return (resp as? HTTPURLResponse)?.statusCode == 200
    }

    func runTutorAuditOnPC(settings: UltronSettingsStore) async -> String? {
        guard let req = makeLanRequest(path: "/api/tutor/audit", method: "POST", settings: settings, body: [:]),
              let (data, resp) = try? await lanSession.data(for: req),
              (resp as? HTTPURLResponse)?.statusCode == 200,
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let audit = json["audit"] as? [String: Any] else { return nil }
        let score = (audit["score"] as? Int) ?? 98
        let grade = (audit["grade"] as? String) ?? "S"
        return "PC ULTRON Mastery Audit: \(score)/100 (Grade \(grade))."
    }

    func fetchTasksFromPC(settings: UltronSettingsStore) async -> [UltronTaskItem] {
        guard let req = makeLanRequest(path: "/api/tasks", settings: settings),
              let (data, resp) = try? await lanSession.data(for: req),
              (resp as? HTTPURLResponse)?.statusCode == 200,
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let arr = json["tasks"] as? [[String: Any]] else { return [] }
        return arr.compactMap { item in
            guard let id = item["id"] as? String, let title = item["title"] as? String else { return nil }
            return UltronTaskItem(
                id: id,
                title: title,
                delayMinutes: (item["delay_minutes"] as? Double) ?? 10.0,
                command: (item["command"] as? String) ?? "",
                createdAt: (item["due_at"] as? String) ?? ""
            )
        }
    }

    func createTaskOnPC(title: String, delayMinutes: Double, command: String = "", settings: UltronSettingsStore) async -> Bool {
        guard let req = makeLanRequest(
            path: "/api/tasks",
            method: "POST",
            settings: settings,
            body: ["title": title, "delay_minutes": delayMinutes, "command": command]
        ),
        let (_, resp) = try? await lanSession.data(for: req) else { return false }
        return (resp as? HTTPURLResponse)?.statusCode == 200
    }

    func deleteTaskOnPC(_ taskId: String, settings: UltronSettingsStore) async -> Bool {
        let encoded = taskId.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? taskId
        guard let req = makeLanRequest(path: "/api/tasks/\(encoded)", method: "DELETE", settings: settings),
              let (_, resp) = try? await lanSession.data(for: req) else { return false }
        return (resp as? HTTPURLResponse)?.statusCode == 200
    }

    func fetchGoogleBriefingFromPC(settings: UltronSettingsStore) async -> ([EmailPreviewItem], [CalendarEventItem]) {
        var emails: [EmailPreviewItem] = []
        var events: [CalendarEventItem] = []

        if let eReq = makeLanRequest(path: "/api/google/emails?limit=8", settings: settings),
           let (data, resp) = try? await lanSession.data(for: eReq),
           (resp as? HTTPURLResponse)?.statusCode == 200,
           let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let arr = json["emails"] as? [[String: Any]] {
            for (idx, e) in arr.enumerated() {
                emails.append(EmailPreviewItem(
                    id: "em_\(idx)",
                    subject: (e["subject"] as? String) ?? "(No subject)",
                    sender: (e["sender"] as? String) ?? "Unknown",
                    date: (e["date"] as? String) ?? ""
                ))
            }
        }

        if let cReq = makeLanRequest(path: "/api/google/calendar?hours_ahead=48", settings: settings),
           let (data, resp) = try? await lanSession.data(for: cReq),
           (resp as? HTTPURLResponse)?.statusCode == 200,
           let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let arr = json["events"] as? [[String: Any]] {
            for (idx, ev) in arr.enumerated() {
                events.append(CalendarEventItem(
                    id: "ev_\(idx)",
                    summary: (ev["summary"] as? String) ?? "Event",
                    start: (ev["start"] as? String) ?? "",
                    location: (ev["location"] as? String) ?? ""
                ))
            }
        }
        return (emails, events)
    }

    func executePCAutomation(action: String, target: String = "", settings: UltronSettingsStore) async -> (Bool, String) {
        guard !candidateBaseUrls(settings: settings).isEmpty else {
            return (false, "PC URL not configured.")
        }
        if let (data, _) = await sendPcRequest(
            path: "/api/automation/execute",
            method: "POST",
            settings: settings,
            body: ["action": action, "target": target]
        ),
        let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
            let msg = (json["message"] as? String) ?? "Executed \(action)."
            let ok = (json["success"] as? Bool) ?? true
            return (ok, msg)
        }
        return (false, "PC unreachable — connect on Wi-Fi or configure 5G Tunnel URL in Settings.")
    }

    func fetchPCTelemetry(settings: UltronSettingsStore) async -> RemoteSystemSnapshot? {
        guard let (data, _) = await sendPcRequest(path: "/api/telemetry", settings: settings),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let sys = json["system"] as? [String: Any] else {
            return nil
        }
        return RemoteSystemSnapshot(
            cpuPercent: (sys["cpu_percent"] as? Double) ?? 0,
            ramPercent: (sys["ram_percent"] as? Double) ?? 0,
            diskPercent: (sys["disk_percent"] as? Double) ?? 0,
            batteryPercent: (sys["battery_percent"] as? Double).map { Int($0.rounded()) },
            uptimeHuman: (sys["uptime_human"] as? String) ?? "",
            gpuName: (sys["gpu_name"] as? String) ?? "",
            gpuPercent: sys["gpu_percent"] as? Double,
            hostname: (sys["hostname"] as? String) ?? "Windows PC"
        )
    }

    func fetchPCLiveScreenFrame(settings: UltronSettingsStore) async -> Data? {
        guard let req = makeLanRequest(path: "/api/vision/live-frame", settings: settings),
              let (data, resp) = try? await lanSession.data(for: req),
              (resp as? HTTPURLResponse)?.statusCode == 200,
              !data.isEmpty else {
            return nil
        }
        return data
    }

    func analyzeVisionImage(_ jpegData: Data, prompt: String, settings: UltronSettingsStore, pcOnline: Bool) async -> (String?, String?) {
        let b64 = jpegData.base64EncodedString()
        let cleanPrompt = prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            ? "Analyze this image clearly and tell Shannu what stands out."
            : prompt.trimmingCharacters(in: .whitespacesAndNewlines)

        if pcOnline, let req = makeLanRequest(
            path: "/api/vision/analyze",
            method: "POST",
            settings: settings,
            body: ["prompt": cleanPrompt, "image_base64": b64, "mime_type": "image/jpeg"]
        ),
        let (data, resp) = try? await cloudSession.data(for: req),
        (resp as? HTTPURLResponse)?.statusCode == 200,
        let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let content = json["content"] as? String {
            return (content, nil)
        }

        let key = cleanApiKey(settings.geminiApiKey)
        guard !key.isEmpty else {
            return (nil, "Add a Gemini API Key (or pair PC) in Settings to analyze images.")
        }
        let model = settings.geminiModel.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? "gemini-2.5-flash" : settings.geminiModel
        guard let url = URL(string: "https://generativelanguage.googleapis.com/v1beta/models/\(model):generateContent") else {
            return (nil, "Invalid Gemini Vision URL.")
        }

        let payload: [String: Any] = [
            "contents": [
                [
                    "role": "user",
                    "parts": [
                        ["inlineData": ["mimeType": "image/jpeg", "data": b64]],
                        ["text": cleanPrompt],
                    ],
                ]
            ]
        ]
        guard let bodyData = try? JSONSerialization.data(withJSONObject: payload) else {
            return (nil, "Failed to encode image.")
        }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue(key, forHTTPHeaderField: "x-goog-api-key")
        req.httpBody = bodyData

        do {
            let (data, resp) = try await cloudSession.data(for: req)
            guard let http = resp as? HTTPURLResponse else { return (nil, "No response from Gemini Vision.") }
            if http.statusCode != 200 {
                return (nil, extractGoogleError(from: data, statusCode: http.statusCode))
            }
            if let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
               let cands = json["candidates"] as? [[String: Any]],
               let content = cands.first?["content"] as? [String: Any],
               let parts = content["parts"] as? [[String: Any]] {
                let text = parts.compactMap { $0["text"] as? String }.joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines)
                return text.isEmpty ? (nil, "Empty vision response.") : (text, nil)
            }
            return (nil, "Could not parse vision output.")
        } catch {
            return (nil, error.localizedDescription)
        }
    }

    func searchArxiv(_ query: String, settings: UltronSettingsStore, pcOnline: Bool) async -> [ArxivPaperItem] {
        let q = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !q.isEmpty else { return [] }

        if pcOnline, let req = makeLanRequest(
            path: "/api/rnd/arxiv",
            method: "POST",
            settings: settings,
            body: ["query": q, "max_results": 5]
        ),
        let (data, resp) = try? await cloudSession.data(for: req),
        (resp as? HTTPURLResponse)?.statusCode == 200,
        let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let arr = json["papers"] as? [[String: Any]] {
            return arr.enumerated().map { idx, item in
                ArxivPaperItem(
                    id: "pc_ax_\(idx)",
                    title: (item["title"] as? String) ?? "Untitled",
                    authors: (item["authors"] as? String) ?? "",
                    summary: (item["summary"] as? String) ?? "",
                    url: (item["url"] as? String) ?? ""
                )
            }
        }

        // Direct 5G+ ArXiv Atom feed fallback
        let encoded = q.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? q
        guard let url = URL(string: "https://export.arxiv.org/api/query?search_query=all:\(encoded)&start=0&max_results=5"),
              let (data, resp) = try? await cloudSession.data(from: url),
              (resp as? HTTPURLResponse)?.statusCode == 200,
              let xml = String(data: data, encoding: .utf8) else {
            return []
        }
        return parseArxivAtom(xml)
    }

    private func parseArxivAtom(_ xml: String) -> [ArxivPaperItem] {
        let parts = xml.components(separatedBy: "<entry>").dropFirst()
        var results: [ArxivPaperItem] = []
        for (idx, chunk) in parts.enumerated() {
            let title = extractTag("title", in: chunk) ?? "Paper \(idx + 1)"
            let summary = extractTag("summary", in: chunk) ?? ""
            let link = extractTag("id", in: chunk) ?? ""
            let author = extractTag("name", in: chunk) ?? "arXiv"
            results.append(ArxivPaperItem(
                id: "ax_\(idx)",
                title: title.replacingOccurrences(of: "\n", with: " ").trimmingCharacters(in: .whitespacesAndNewlines),
                authors: author,
                summary: String(summary.replacingOccurrences(of: "\n", with: " ").trimmingCharacters(in: .whitespacesAndNewlines).prefix(280)),
                url: link.trimmingCharacters(in: .whitespacesAndNewlines)
            ))
        }
        return results
    }

    private func extractTag(_ tag: String, in text: String) -> String? {
        guard let start = text.range(of: "<\(tag)>"),
              let end = text.range(of: "</\(tag)>", range: start.upperBound..<text.endIndex) else {
            return nil
        }
        return String(text[start.upperBound..<end.lowerBound])
    }

    func runResearch(_ query: String, settings: UltronSettingsStore, pcOnline: Bool) async -> String {
        if pcOnline, let req = makeLanRequest(
            path: "/api/research",
            method: "POST",
            settings: settings,
            body: ["query": query, "max_results": 5]
        ),
        let (data, resp) = try? await cloudSession.data(for: req),
        (resp as? HTTPURLResponse)?.statusCode == 200,
        let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let summary = json["summary"] as? String {
            return summary
        }

        let (reply, err) = await queryGeminiDirect(
            "Provide a structured, concise technical research brief for: \(query)",
            settings: settings,
            history: []
        )
        return reply?.content ?? (err ?? "Connect Gemini API or PC to run research.")
    }

    // MARK: - Phase 17 Continuity, Protocols, Universal Clipboard & Autonomous Missions

    private func parseMissionDict(_ dict: [String: Any]) -> RemoteMissionItem? {
        guard let id = dict["id"] as? String,
              let goal = dict["goal"] as? String else { return nil }
        return RemoteMissionItem(
            id: id,
            goal: goal,
            preset: (dict["preset"] as? String) ?? "custom",
            status: (dict["status"] as? String) ?? "running",
            currentStep: (dict["current_step"] as? Int) ?? 0,
            totalSteps: (dict["total_steps"] as? Int) ?? 4,
            progressPercent: (dict["progress_percent"] as? Int) ?? 0,
            currentStepLabel: (dict["current_step_label"] as? String) ?? "",
            resultSummary: (dict["result_summary"] as? String) ?? ""
        )
    }

    private func parseClipboardDict(_ dict: [String: Any]) -> SharedClipboardItem? {
        guard let id = dict["id"] as? String,
              let text = dict["text"] as? String else { return nil }
        return SharedClipboardItem(
            id: id,
            text: text,
            source: (dict["source"] as? String) ?? "pc",
            kind: (dict["kind"] as? String) ?? "text",
            title: (dict["title"] as? String) ?? String(text.prefix(40)),
            timestamp: (dict["timestamp"] as? String) ?? ""
        )
    }

    func fetchContinuityStatus(settings: UltronSettingsStore) async -> (activeProtocolName: String?, activeMission: RemoteMissionItem?, missions: [RemoteMissionItem], clipboard: [SharedClipboardItem]) {
        var protoName: String?
        var activeMsn: RemoteMissionItem?
        var msnList: [RemoteMissionItem] = []
        var clipList: [SharedClipboardItem] = []

        if let (data, _) = await sendPcRequest(path: "/api/continuity/status", settings: settings),
           let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
            if let activeProto = json["active_protocol"] as? [String: Any] {
                protoName = activeProto["name"] as? String
            }
            if let activeDict = json["active_mission"] as? [String: Any] {
                activeMsn = parseMissionDict(activeDict)
            }
            if let arr = json["missions"] as? [[String: Any]] {
                msnList = arr.compactMap { parseMissionDict($0) }
            }
        }

        if let (data, _) = await sendPcRequest(path: "/api/continuity/clipboard?limit=12", settings: settings),
           let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let arr = json["items"] as? [[String: Any]] {
            clipList = arr.compactMap { parseClipboardDict($0) }
        }

        return (protoName, activeMsn, msnList, clipList)
    }

    func pushClipboardToPC(_ text: String, settings: UltronSettingsStore) async -> Bool {
        let res = await sendPcRequest(
            path: "/api/continuity/clipboard",
            method: "POST",
            settings: settings,
            body: ["text": text, "source": "iphone"]
        )
        return res != nil
    }

    func fetchLatestClipboardFromPC(settings: UltronSettingsStore) async -> SharedClipboardItem? {
        guard let (data, _) = await sendPcRequest(path: "/api/continuity/clipboard?limit=1", settings: settings),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let latest = json["latest"] as? [String: Any] else {
            return nil
        }
        return parseClipboardDict(latest)
    }

    func activateProtocolOnPC(_ protocolId: String, settings: UltronSettingsStore) async -> (Bool, String) {
        if let (data, _) = await sendPcRequest(
            path: "/api/protocols/activate",
            method: "POST",
            settings: settings,
            body: ["protocol_id": protocolId, "source": "iphone"]
        ),
        let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let proto = json["protocol"] as? [String: Any],
        let name = proto["name"] as? String {
            return (true, "Activated \(name) across PC & iPhone 15.")
        }
        return (false, "Protocol applied locally on iPhone 15.")
    }

    func startMissionOnPC(goal: String, preset: String = "custom", settings: UltronSettingsStore) async -> RemoteMissionItem? {
        guard let (data, _) = await sendPcRequest(
            path: "/api/missions/start",
            method: "POST",
            settings: settings,
            body: ["goal": goal, "preset": preset, "source": "iphone"]
        ),
        let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let dict = json["mission"] as? [String: Any] else {
            return nil
        }
        return parseMissionDict(dict)
    }

    func fetchMissionsFromPC(settings: UltronSettingsStore) async -> [RemoteMissionItem] {
        guard let (data, _) = await sendPcRequest(path: "/api/missions?limit=12", settings: settings),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let arr = json["missions"] as? [[String: Any]] else {
            return []
        }
        return arr.compactMap { parseMissionDict($0) }
    }

    func cancelMissionOnPC(_ missionId: String, settings: UltronSettingsStore) async -> Bool {
        let res = await sendPcRequest(
            path: "/api/missions/\(missionId)/cancel",
            method: "POST",
            settings: settings,
            body: [:]
        )
        return res != nil
    }

    func saveVoicemailNoteToPC(
        settings: UltronSettingsStore,
        caller: String,
        phone: String,
        note: String
    ) async -> Bool {
        let res = await sendPcRequest(
            path: "/api/comms/voicemails",
            method: "POST",
            settings: settings,
            body: [
                "caller": caller,
                "phone": phone,
                "note": note,
                "source": "iphone_voicemail",
            ]
        )
        return res != nil
    }

    func fetchPcRemoteFrame(
        settings: UltronSettingsStore,
        maxWidth: Int = 960,
        quality: Int = 55
    ) async -> (data: Data, screenWidth: Int, screenHeight: Int)? {
        guard let (data, http) = await sendPcRequest(
            path: "/api/remotedesk/pc-frame?max_width=\(maxWidth)&quality=\(quality)",
            method: "GET",
            settings: settings
        ), !data.isEmpty else {
            return nil
        }
        let sw = Int(http.value(forHTTPHeaderField: "X-Screen-Width") ?? "") ?? 1920
        let sh = Int(http.value(forHTTPHeaderField: "X-Screen-Height") ?? "") ?? 1080
        return (data, sw, sh)
    }

    func sendPcRemoteInput(
        settings: UltronSettingsStore,
        payload: [String: Any]
    ) async -> [String: Any]? {
        guard let (data, _) = await sendPcRequest(
            path: "/api/remotedesk/pc-input",
            method: "POST",
            settings: settings,
            body: payload
        ),
        let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return nil
        }
        return json
    }

    func pushIphoneMirrorFrame(
        settings: UltronSettingsStore,
        base64: String,
        width: Int,
        height: Int
    ) async -> Bool {
        let res = await sendPcRequest(
            path: "/api/remotedesk/iphone-frame",
            method: "POST",
            settings: settings,
            body: [
                "image_b64": base64,
                "width": width,
                "height": height,
                "source": "iphone_15",
            ]
        )
        return res != nil
    }

    func setRemoteDeskSession(
        settings: UltronSettingsStore,
        pcStreamActive: Bool? = nil,
        allowPcControl: Bool? = nil,
        iphoneMirrorActive: Bool? = nil,
        targetFps: Int? = nil
    ) async -> Bool {
        var body: [String: Any] = [:]
        if let pcStreamActive { body["pc_stream_active"] = pcStreamActive }
        if let allowPcControl { body["allow_pc_control"] = allowPcControl }
        if let iphoneMirrorActive { body["iphone_mirror_active"] = iphoneMirrorActive }
        if let targetFps { body["target_fps"] = targetFps }
        let res = await sendPcRequest(
            path: "/api/remotedesk/session",
            method: "POST",
            settings: settings,
            body: body
        )
        return res != nil
    }
}
