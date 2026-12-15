import Darwin
import Foundation

@MainActor
final class DirectLinkManager: NSObject, ObservableObject {
    @Published var isDirectConnected: Bool = false
    @Published var directStatusLabel: String = "STANDBY"
    @Published var latencyMs: Int = 0
    @Published var discoveredPcUrl: String = ""

    var onLiveRegistry: ((DeviceRegistrySnapshot) -> Void)?
    var onRemoteCommand: ((String, String, String) -> Void)?
    var onVoicemailSaved: ((String) -> Void)?
    var onChatReply: ((UltronMessage) -> Void)?
    var onPcFrame: ((Data, Int, Int, Int) -> Void)?
    var onIphoneRemoteAction: ((String, String, String) -> Void)?

    private var wsTask: URLSessionWebSocketTask?
    private var receiveTask: Task<Void, Never>?
    private var pingTask: Task<Void, Never>?
    private var pingSentAt: Date?
    private let session: URLSession

    override init() {
        let cfg = URLSessionConfiguration.default
        cfg.timeoutIntervalForRequest = 10.0
        self.session = URLSession(configuration: cfg)
        super.init()
    }

    func discoverPcOnLan(timeoutSeconds: Double = 1.2) async -> String? {
        let found: String? = await Task.detached(priority: .userInitiated) {
            let sock = Darwin.socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)
            guard sock >= 0 else { return nil }
            defer { Darwin.close(sock) }

            var yes: Int32 = 1
            Darwin.setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, socklen_t(MemoryLayout<Int32>.size))

            var tv = timeval(
                tv_sec: Int(timeoutSeconds),
                tv_usec: __darwin_suseconds_t((timeoutSeconds - floor(timeoutSeconds)) * 1_000_000)
            )
            Darwin.setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))

            var addr = sockaddr_in()
            addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
            addr.sin_family = sa_family_t(AF_INET)
            addr.sin_port = UInt16(8766).bigEndian
            addr.sin_addr = in_addr(s_addr: INADDR_BROADCAST)

            let probe = Array("ULTRON_DISCOVER_V1".utf8)
            let sent = probe.withUnsafeBytes { rawBuf in
                withUnsafePointer(to: &addr) { ptr in
                    ptr.withMemoryRebound(to: sockaddr.self, capacity: 1) { saPtr in
                        Darwin.sendto(sock, rawBuf.baseAddress, probe.count, 0, saPtr, socklen_t(MemoryLayout<sockaddr_in>.size))
                    }
                }
            }
            guard sent > 0 else { return nil }

            var buffer = [UInt8](repeating: 0, count: 1024)
            var fromAddr = sockaddr_storage()
            var fromLen = socklen_t(MemoryLayout<sockaddr_storage>.size)
            let count = withUnsafeMutablePointer(to: &fromAddr) { ptr in
                ptr.withMemoryRebound(to: sockaddr.self, capacity: 1) { saPtr in
                    Darwin.recvfrom(sock, &buffer, buffer.count, 0, saPtr, &fromLen)
                }
            }
            guard count > 0 else { return nil }

            let data = Data(buffer.prefix(Int(count)))
            if let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
               let ip = json["ip"] as? String, !ip.isEmpty {
                let port = (json["port"] as? Int) ?? 8765
                return "http://\(ip):\(port)"
            }
            return nil
        }.value

        if let found {
            discoveredPcUrl = found
        }
        return found
    }

    private func normalizeHttpBase(_ rawBase: String) -> String {
        let trimmed = rawBase.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return "" }
        var normalized = trimmed.hasPrefix("http://") || trimmed.hasPrefix("https://") ? trimmed : "http://\(trimmed)"
        if normalized.hasSuffix("/") {
            normalized.removeLast()
        }
        return normalized
    }

    private func isPrivateLan(_ rawBase: String) -> Bool {
        let lower = normalizeHttpBase(rawBase).lowercased()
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

    private func probeReachable(base: String, token: String) async -> Bool {
        let norm = normalizeHttpBase(base)
        guard !norm.isEmpty, let url = URL(string: "\(norm)/api/status") else { return false }
        var req = URLRequest(url: url)
        req.httpMethod = "GET"
        req.timeoutInterval = isPrivateLan(norm) ? 1.5 : 3.5
        if !token.isEmpty {
            req.setValue(token, forHTTPHeaderField: "X-ULTRON-Token")
        }
        do {
            let (_, resp) = try await session.data(for: req)
            if let http = resp as? HTTPURLResponse {
                return (200...499).contains(http.statusCode)
            }
            return false
        } catch {
            return false
        }
    }

    private func buildWsUrl(from rawBase: String) -> URL? {
        var normalized = normalizeHttpBase(rawBase)
        guard !normalized.isEmpty else { return nil }
        if normalized.hasPrefix("https://") {
            normalized = "wss://" + normalized.dropFirst("https://".count)
        } else if normalized.hasPrefix("http://") {
            normalized = "ws://" + normalized.dropFirst("http://".count)
        }
        return URL(string: "\(normalized)/ws/direct")
    }

    func connect(settings: UltronSettingsStore) async {
        var base = settings.pcBaseUrl.trimmingCharacters(in: .whitespacesAndNewlines)
        if base.isEmpty && settings.autoDirectLink {
            if let found = await discoverPcOnLan() {
                settings.pcBaseUrl = found
                base = found
            }
        }

        UltronBroadcastConfig.save(
            pcBaseUrl: base,
            pcRemoteUrl: settings.pcRemoteUrl,
            pcToken: settings.pcToken
        )

        var candidates: [String] = []
        for raw in [base, settings.pcRemoteUrl] {
            let norm = normalizeHttpBase(raw)
            if !norm.isEmpty && !candidates.contains(norm) {
                candidates.append(norm)
            }
        }

        var chosenBase = ""
        if candidates.count > 1 {
            for candidate in candidates {
                if await probeReachable(base: candidate, token: settings.pcToken) {
                    chosenBase = candidate
                    break
                }
            }
            if chosenBase.isEmpty {
                chosenBase = candidates.first ?? ""
            }
        } else {
            chosenBase = candidates.first ?? ""
        }

        guard !chosenBase.isEmpty, let wsUrl = buildWsUrl(from: chosenBase) else {
            directStatusLabel = "NO PC LINK"
            isDirectConnected = false
            return
        }

        disconnect()
        directStatusLabel = "CONNECTING..."

        var req = URLRequest(url: wsUrl)
        if !settings.pcToken.isEmpty {
            req.setValue(settings.pcToken, forHTTPHeaderField: "X-ULTRON-Token")
        }

        let task = session.webSocketTask(with: req)
        self.wsTask = task
        task.resume()
        isDirectConnected = true
        let usingRemote = !isPrivateLan(chosenBase)
        directStatusLabel = usingRemote ? "5G TUNNEL LIVE" : "DIRECT LIVE"

        startReceiveLoop(task)
        startPingLoop()
        await sendPing()
    }

    func disconnect() {
        receiveTask?.cancel()
        receiveTask = nil
        pingTask?.cancel()
        pingTask = nil
        wsTask?.cancel(with: .normalClosure, reason: nil)
        wsTask = nil
        isDirectConnected = false
        directStatusLabel = "STANDBY"
    }

    private func startReceiveLoop(_ task: URLSessionWebSocketTask) {
        receiveTask = Task { [weak self] in
            while !Task.isCancelled {
                do {
                    let message = try await task.receive()
                    guard let self else { break }
                    if case let .string(text) = message,
                       let data = text.data(using: .utf8),
                       let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                        self.handleIncomingJson(json)
                    }
                } catch {
                    await MainActor.run { [weak self] in
                        self?.isDirectConnected = false
                        self?.directStatusLabel = "RECONNECTING"
                    }
                    break
                }
            }
        }
    }

    private func startPingLoop() {
        pingTask?.cancel()
        pingTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 15_000_000_000)
                guard !Task.isCancelled, let self else { break }
                if self.isDirectConnected {
                    await self.sendPing()
                }
            }
        }
    }

    private func handleIncomingJson(_ json: [String: Any]) {
        let mtype = (json["type"] as? String) ?? ""
        switch mtype {
        case "pong":
            if let sent = pingSentAt {
                latencyMs = max(1, Int((Date().timeIntervalSince(sent) * 1000.0).rounded()))
            }
            directStatusLabel = "DIRECT LIVE (\(latencyMs)ms)"
        case "direct_hello", "device_live_update":
            if let regObj = json["registry"] as? [String: Any],
               let regData = try? JSONSerialization.data(withJSONObject: regObj),
               let snap = try? JSONDecoder().decode(DeviceRegistrySnapshot.self, from: regData) {
                onLiveRegistry?(snap)
            }
        case "remote_command":
            if let cmd = json["command"] as? [String: Any] {
                let id = (cmd["id"] as? String) ?? ""
                let act = (cmd["action"] as? String) ?? "ring"
                let msg = (cmd["message"] as? String) ?? ""
                onRemoteCommand?(id, act, msg)
            }
        case "voicemail_saved":
            if let entry = json["entry"] as? [String: Any],
               let caller = entry["title"] as? String {
                onVoicemailSaved?(caller)
            }
        case "chat_reply":
            if let assistant = json["assistant"] as? [String: Any],
               let content = assistant["content"] as? String {
                let badge = (assistant["badge"] as? String) ?? "PC DIRECT"
                onChatReply?(UltronMessage(role: .assistant, content: content, badge: badge))
            }
        case "pc_frame":
            if let ok = json["ok"] as? Bool, ok,
               let b64 = json["image_b64"] as? String,
               let raw = Data(base64Encoded: b64) {
                let sw = (json["screen_width"] as? Int) ?? 1920
                let sh = (json["screen_height"] as? Int) ?? 1080
                let fc = (json["frame_count"] as? Int) ?? 0
                onPcFrame?(raw, sw, sh, fc)
            }
        case "iphone_remote_action":
            let act = (json["action"] as? String) ?? ""
            let target = (json["target"] as? String) ?? ""
            let text = (json["text"] as? String) ?? ""
            if !act.isEmpty {
                onIphoneRemoteAction?(act, target, text)
            }
        default:
            break
        }
    }

    private func sendJson(_ obj: [String: Any]) async {
        guard let wsTask, isDirectConnected,
              let data = try? JSONSerialization.data(withJSONObject: obj),
              let text = String(data: data, encoding: .utf8) else {
            return
        }
        try? await wsTask.send(.string(text))
    }

    func sendPing() async {
        pingSentAt = Date()
        await sendJson(["type": "ping", "ts": Date().timeIntervalSince1970])
    }

    func sendLocationLive(
        deviceId: String,
        name: String,
        lat: Double,
        lon: Double,
        accuracyM: Double,
        address: String,
        batteryPercent: Int,
        isCharging: Bool
    ) async {
        await sendJson([
            "type": "location_push",
            "device_id": deviceId,
            "name": name,
            "lat": lat,
            "lon": lon,
            "accuracy_m": accuracyM,
            "address": address,
            "battery_percent": batteryPercent,
            "is_charging": isCharging,
        ])
    }

    func sendVoicemailNote(caller: String, phone: String, note: String) async {
        await sendJson([
            "type": "voicemail_note",
            "caller": caller,
            "phone": phone,
            "note": note,
            "source": "iphone_voicemail",
        ])
    }

    func sendClipboard(_ text: String) async {
        await sendJson([
            "type": "clipboard_push",
            "text": text,
        ])
    }

    func sendDirectChat(_ text: String) async {
        await sendJson([
            "type": "chat",
            "text": text,
        ])
    }

    func requestPcFrame(maxWidth: Int = 960, quality: Int = 55) async {
        await sendJson([
            "type": "pc_frame_request",
            "max_width": maxWidth,
            "quality": quality,
        ])
    }

    func sendPcInput(_ payload: [String: Any]) async {
        var msg = payload
        msg["type"] = "pc_input"
        await sendJson(msg)
    }

    func sendIphoneFrame(base64: String, width: Int, height: Int) async {
        await sendJson([
            "type": "iphone_frame",
            "image_b64": base64,
            "width": width,
            "height": height,
            "source": "iphone_15",
        ])
    }
}
