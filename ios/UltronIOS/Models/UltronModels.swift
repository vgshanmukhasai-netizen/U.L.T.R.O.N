import Foundation
import SwiftUI

enum AssistantPhase: String {
    case idle
    case listening
    case thinking
    case speaking
    case screensaver
}

enum BrainRouteState: String {
    case datasetOnly = "INSTANT DATASET"
    case warming = "WARMING API..."
    case geminiReady = "GEMINI LIVE"
    case pcReady = "PC ULTRON"
}

struct UltronMessage: Identifiable, Codable, Equatable {
    enum Role: String, Codable {
        case user
        case assistant
    }

    let id: String
    let role: Role
    let content: String
    let badge: String
    let timestamp: Date

    init(id: String = UUID().uuidString, role: Role, content: String, badge: String = "", timestamp: Date = Date()) {
        self.id = id
        self.role = role
        self.content = content
        self.badge = badge
        self.timestamp = timestamp
    }
}

struct RelayedMessage: Identifiable, Codable, Equatable {
    let id: String
    let app: String
    let sender: String
    let text: String
    let timestamp: String
}

struct UltronQuickApp: Identifiable {
    let id: String
    let name: String
    let icon: String
    let scheme: String
    let accent: Color
}

struct UltronRemoteStatus {
    let pcOnline: Bool
    let unreadEmails: Int
    let upcomingEvents: Int
    let activeModel: String
}

struct GeminiVerifyResult {
    let ok: Bool
    let model: String
    let error: String?
}

struct TrackedDeviceInfo: Codable, Identifiable, Equatable {
    let device_id: String
    let name: String
    let platform: String
    let lat: Double?
    let lon: Double?
    let accuracy_m: Double?
    let address: String?
    let location_source: String?
    let battery_percent: Int?
    let is_charging: Bool?
    let network_name: String?
    let local_ip: String?
    let status: String?
    let last_seen: String?

    var id: String { device_id }
}

struct DeviceCommandItem: Codable, Identifiable, Equatable {
    let id: String
    let target_device_id: String
    let action: String
    let message: String
    let status: String
    let created_at: String?
}

struct DeviceRegistrySnapshot: Codable {
    let laptop: TrackedDeviceInfo?
    let primary_mobile: TrackedDeviceInfo?
    let devices: [TrackedDeviceInfo]?
    let distance_meters: Double?
    let pending_commands: [DeviceCommandItem]?
    let updated_at: String?
}

struct CommsActivityEntry: Codable, Identifiable, Equatable {
    let id: String
    let kind: String
    let title: String
    let phone: String
    let body: String
    let direction: String
    let status: String
    let source: String
    var read: Bool
    let timestamp: String
}

struct CommsActivitySummary: Codable {
    let unread_whatsapp: Int?
    let missed_calls: Int?
    let screened_calls: Int?
    let total_whatsapp: Int?
    let total_calls: Int?
    let total_unread: Int?
}

struct CommsActivityEnvelope: Codable {
    let activities: [CommsActivityEntry]
    let summary: CommsActivitySummary?
}

final class UltronSettingsStore: ObservableObject {
    @AppStorage("ultron_pc_base_url") var pcBaseUrl: String = ""
    @AppStorage("ultron_pc_token") var pcToken: String = ""
    @AppStorage("ultron_gemini_api_key") var geminiApiKey: String = ""
    @AppStorage("ultron_gemini_model") var geminiModel: String = "gemini-2.5-flash"
    @AppStorage("ultron_operator_name") var operatorName: String = "Shannu"
    @AppStorage("ultron_always_on_screensaver") var alwaysOnScreensaver: Bool = true
    @AppStorage("ultron_low_battery_eco") var lowBatteryEcoMode: Bool = true
    @AppStorage("ultron_auto_dim_seconds") var autoDimSeconds: Double = 30.0
    @AppStorage("ultron_speak_responses") var speakResponses: Bool = true
    @AppStorage("ultron_use_pc_neural_voice") var usePcNeuralVoice: Bool = true
    @AppStorage("ultron_use_gemini_neural_voice") var useGeminiNeuralVoice: Bool = true
    @AppStorage("ultron_gemini_voice_name") var geminiVoiceName: String = "Charon"
    @AppStorage("ultron_live_activity_enabled") var liveActivityEnabled: Bool = false
}
