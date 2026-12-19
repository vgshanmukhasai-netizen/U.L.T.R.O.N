import Foundation
#if canImport(CoreML)
import CoreML
#endif

enum HybridRouteTarget: String {
    case localCoreML = "local_coreml"
    case cloudCore = "cloud_core"
    case cloudMobile = "cloud_mobile"
    case cloudAgents = "cloud_agents"
    case desktopLocal = "desktop_local"
    case hybridVision = "hybrid_vision"
}

struct CloudHandoffPayload: Codable, Equatable {
    let id: String
    let from_device: String
    let to_device: String
    let topic: String
    let summary: String
    let status: String?
    let created_at: String?
}

struct CloudChatResponse: Codable {
    let ok: Bool
    let reply: String
    let provider: String
    let model: String
    let pc_required: Bool?
}

/// Independent Cloud Core & Option C Hybrid Intelligence client for iPhone 15.
/// Stores ZERO model-provider API keys on the phone — authenticates only via
/// short-lived bearer device tokens issued by ULTRON Cloud Core.
final class CloudCoreClient {
    private let session: URLSession

    init() {
        let cfg = URLSessionConfiguration.default
        cfg.timeoutIntervalForRequest = 15.0
        cfg.timeoutIntervalForResource = 25.0
        self.session = URLSession(configuration: cfg)
    }

    func decideRoute(
        internetAvailable: Bool,
        laptopOnline: Bool,
        taskType: String = "general"
    ) -> HybridRouteTarget {
        if !internetAvailable {
            return .localCoreML
        }
        let task = taskType.lowercased()
        if (task == "terminal" || task == "coding" || task == "desktop_automation") && laptopOnline {
            return .desktopLocal
        }
        if task == "heavy_research" || task == "multi_agent" {
            return .cloudAgents
        }
        if task == "camera_vision" {
            return .hybridVision
        }
        if !laptopOnline {
            return .cloudMobile
        }
        return .cloudCore
    }

    private func normalized(_ raw: String) -> String {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return "" }
        return trimmed.hasSuffix("/") ? String(trimmed.dropLast()) : trimmed
    }

    func sendChat(
        message: String,
        sessionId: String = "iphone-main",
        cloudBaseUrl: String,
        deviceToken: String
    ) async -> CloudChatResponse? {
        let base = normalized(cloudBaseUrl)
        guard let url = URL(string: "\(base)/cloud/chat"), !base.isEmpty else { return nil }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !deviceToken.isEmpty {
            req.setValue("Bearer \(deviceToken)", forHTTPHeaderField: "Authorization")
        }
        let body: [String: Any] = [
            "device_id": "iphone-15",
            "role": "mobile",
            "message": message,
            "session_id": sessionId,
        ]
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)
        do {
            let (data, resp) = try await session.data(for: req)
            guard let http = resp as? HTTPURLResponse, http.statusCode == 200 else { return nil }
            return try JSONDecoder().decode(CloudChatResponse.self, from: data)
        } catch {
            return nil
        }
    }

    func sendContinuityHandoff(
        topic: String,
        summary: String,
        toDevice: String = "windows-pc",
        cloudBaseUrl: String,
        deviceToken: String
    ) async -> Bool {
        let base = normalized(cloudBaseUrl)
        guard let url = URL(string: "\(base)/cloud/continuity/handoff"), !base.isEmpty else { return false }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !deviceToken.isEmpty {
            req.setValue("Bearer \(deviceToken)", forHTTPHeaderField: "Authorization")
        }
        let body: [String: Any] = [
            "from_device": "iphone-15",
            "to_device": toDevice,
            "topic": topic,
            "summary": summary,
        ]
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)
        do {
            let (_, resp) = try await session.data(for: req)
            return (resp as? HTTPURLResponse)?.statusCode == 200
        } catch {
            return false
        }
    }

    func fetchPendingHandoffs(
        deviceId: String = "iphone-15",
        cloudBaseUrl: String,
        deviceToken: String
    ) async -> [CloudHandoffPayload] {
        let base = normalized(cloudBaseUrl)
        guard let url = URL(string: "\(base)/cloud/continuity/pending?device_id=\(deviceId)"), !base.isEmpty else { return [] }
        var req = URLRequest(url: url)
        if !deviceToken.isEmpty {
            req.setValue("Bearer \(deviceToken)", forHTTPHeaderField: "Authorization")
        }
        struct Wrapper: Codable {
            let pending: [CloudHandoffPayload]
        }
        do {
            let (data, resp) = try await session.data(for: req)
            guard let http = resp as? HTTPURLResponse, http.statusCode == 200 else { return [] }
            return (try JSONDecoder().decode(Wrapper.self, from: data)).pending
        } catch {
            return []
        }
    }

    func registerApnsToken(
        _ apnsToken: String,
        deviceId: String = "iphone-15",
        cloudBaseUrl: String,
        deviceToken: String
    ) async -> Bool {
        let base = normalized(cloudBaseUrl)
        guard let url = URL(string: "\(base)/cloud/notifications/register"), !base.isEmpty else { return false }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !deviceToken.isEmpty {
            req.setValue("Bearer \(deviceToken)", forHTTPHeaderField: "Authorization")
        }
        let body: [String: Any] = ["device_id": deviceId, "apns_token": apnsToken]
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)
        do {
            let (_, resp) = try await session.data(for: req)
            return (resp as? HTTPURLResponse)?.statusCode == 200
        } catch {
            return false
        }
    }
}
