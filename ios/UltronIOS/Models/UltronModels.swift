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

enum BackdropMode: String, CaseIterable, Identifiable {
    case frostedGlass = "frostedGlass"
    case cameraAR = "cameraAR"
    case oledBlack = "oledBlack"

    var id: String { rawValue }

    var label: String {
        switch self {
        case .frostedGlass: return "Frosted Glass"
        case .cameraAR: return "Live Camera AR"
        case .oledBlack: return "OLED Black"
        }
    }

    var shortBadge: String {
        switch self {
        case .frostedGlass: return "GLASS"
        case .cameraAR: return "AR HUD"
        case .oledBlack: return "OLED"
        }
    }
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
    @AppStorage("ultron_backdrop_mode") var backdropModeRaw: String = BackdropMode.frostedGlass.rawValue
    @AppStorage("ultron_glass_opacity") var glassTintOpacity: Double = 0.45
    @AppStorage("ultron_live_activity_enabled") var liveActivityEnabled: Bool = true

    var backdropMode: BackdropMode {
        get { BackdropMode(rawValue: backdropModeRaw) ?? .frostedGlass }
        set { backdropModeRaw = newValue.rawValue }
    }
}
