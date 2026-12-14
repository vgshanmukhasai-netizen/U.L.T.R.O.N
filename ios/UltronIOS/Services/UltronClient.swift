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
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty, let url = URL(string: "\(base)/api/devices/ring") else {
            return false
        }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }
        req.httpBody = try? JSONSerialization.data(withJSONObject: [
            "target_device_id": "windows-laptop",
            "message": "Locator ping from \(settings.operatorName)'s iPhone 15! Right here on your desk.",
        ])
        do {
            let (_, response) = try await lanSession.data(for: req)
            return (response as? HTTPURLResponse)?.statusCode == 200
        } catch {
            return false
        }
    }

    func lockLaptop(settings: UltronSettingsStore) async -> Bool {
        let base = normalizedBaseUrl(settings.pcBaseUrl)
        guard !base.isEmpty, let url = URL(string: "\(base)/api/devices/command") else {
            return false
        }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }
        req.httpBody = try? JSONSerialization.data(withJSONObject: [
            "target_device_id": "windows-laptop",
            "action": "lock_laptop",
            "message": "Remote lock from iPhone 15",
        ])
        do {
            let (_, response) = try await lanSession.data(for: req)
            return (response as? HTTPURLResponse)?.statusCode == 200
        } catch {
            return false
        }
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
}
