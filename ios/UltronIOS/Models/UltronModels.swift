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

enum UltronFeatureModule: String, CaseIterable, Identifiable {
    case launcher = "Command"
    case neural = "Neural"
    case tutor = "Tutor"
    case memory = "Memory"
    case vision = "Vision"
    case agents = "Agents"
    case rnd = "R&D Lab"
    case tasks = "Tasks"
    case automation = "Remote"
    case briefing = "Gmail/Cal"
    case monitor = "Monitor"
    case tracker = "Tracker"
    case comms = "Calls/WA"
    case continuity = "Continuity"
    case desk = "Desk HUD"
    case remoteDesk = "AnyDesk"

    var id: String { rawValue }

    var icon: String {
        switch self {
        case .launcher: return "circle.grid.3x3.fill"
        case .neural: return "point.3.connected.trianglepath.dotted"
        case .tutor: return "graduationcap.fill"
        case .memory: return "brain.head.profile"
        case .vision: return "eye.fill"
        case .agents: return "cpu.fill"
        case .rnd: return "atom"
        case .tasks: return "calendar.badge.clock"
        case .automation: return "slider.horizontal.3"
        case .briefing: return "envelope.open.fill"
        case .monitor: return "waveform.path.ecg"
        case .tracker: return "location.viewfinder"
        case .comms: return "phone.bubble.left.fill"
        case .continuity: return "antenna.radiowaves.left.and.right"
        case .desk: return "dock.rectangle"
        case .remoteDesk: return "display.2"
        }
    }
}

struct UltronPersonality: Identifiable, Equatable {
    let id: String
    let name: String
    let shortLabel: String
    let tagline: String
    let directive: String

    static let all: [UltronPersonality] = [
        UltronPersonality(
            id: "sovereign",
            name: "ULTRON PRIME",
            shortLabel: "SOVEREIGN",
            tagline: "Your system, Shannu. My full command.",
            directive: "Active Personality: ULTRON PRIME (Sovereign). Speak like Shannu's fiercely loyal, commanding, razor-sharp co-pilot."
        ),
        UltronPersonality(
            id: "architect",
            name: "J.A.R.V.I.S. PROTOCOL",
            shortLabel: "ARCHITECT",
            tagline: "Precision architecture. Always at your side, Shannu.",
            directive: "Active Personality: J.A.R.V.I.S. PROTOCOL (Architect). Speak like Tony Stark's trusted chief engineering buddy — warmly loyal, clever, and proactive."
        ),
        UltronPersonality(
            id: "overdrive",
            name: "COMBAT OVERDRIVE",
            shortLabel: "OVERDRIVE",
            tagline: "Say the word, Shannu. Already moving.",
            directive: "Active Personality: COMBAT OVERDRIVE. Deliver punchy, high-tempo, ride-or-die tactical execution for Shannu with zero hesitation."
        ),
        UltronPersonality(
            id: "sentinel",
            name: "SENTINEL ANALYST",
            shortLabel: "SENTINEL",
            tagline: "Watching your six, Shannu. Always.",
            directive: "Active Personality: SENTINEL ANALYST. Deliver sharp protective diagnostics, system awareness, and candid strategic counsel for Shannu."
        ),
    ]

    static func byId(_ rawId: String) -> UltronPersonality {
        let lower = rawId.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        return all.first(where: { $0.id == lower }) ?? all[0]
    }
}

struct TutorLessonItem: Codable, Identifiable, Equatable {
    let id: String
    let title: String
    let rule: String
    let category: String
    var enabled: Bool
}

struct TutorSkillItem: Codable, Identifiable, Equatable {
    let id: String
    let name: String
    let description: String
    let commandPrompt: String
    var runCount: Int
}

struct UltronTaskItem: Codable, Identifiable, Equatable {
    let id: String
    let title: String
    let delayMinutes: Double
    let command: String
    let createdAt: String
}

struct EmailPreviewItem: Codable, Identifiable, Equatable {
    let id: String
    let subject: String
    let sender: String
    let date: String
}

struct CalendarEventItem: Codable, Identifiable, Equatable {
    let id: String
    let summary: String
    let start: String
    let location: String
}

struct ArxivPaperItem: Codable, Identifiable, Equatable {
    let id: String
    let title: String
    let authors: String
    let summary: String
    let url: String
}

struct NeuralNodeItem: Identifiable, Equatable {
    let id: String
    let label: String
    let subtitle: String
    let layer: String
    let status: String
    let active: Bool
}

struct RemoteSystemSnapshot: Equatable {
    var cpuPercent: Double = 0
    var ramPercent: Double = 0
    var diskPercent: Double = 0
    var batteryPercent: Int?
    var uptimeHuman: String = ""
    var gpuName: String = ""
    var gpuPercent: Double?
    var hostname: String = ""
}

struct RemoteMissionItem: Codable, Identifiable, Equatable {
    let id: String
    let goal: String
    let preset: String
    var status: String
    var currentStep: Int
    var totalSteps: Int
    var progressPercent: Int
    var currentStepLabel: String
    var resultSummary: String
}

struct SharedClipboardItem: Codable, Identifiable, Equatable {
    let id: String
    let text: String
    let source: String
    let kind: String
    let title: String
    let timestamp: String
}

struct UltronProtocolItem: Codable, Identifiable, Equatable {
    let id: String
    let name: String
    let shortLabel: String
    let personalityId: String
    let tagline: String

    static let defaults: [UltronProtocolItem] = [
        UltronProtocolItem(id: "deep_work", name: "Deep Work Protocol", shortLabel: "DEEP WORK", personalityId: "architect", tagline: "IDE armed, focus audio ready, distractions muted."),
        UltronProtocolItem(id: "exam_study", name: "Exam & Study Protocol", shortLabel: "STUDY LAB", personalityId: "sentinel", tagline: "Flashcards, R&D formulas & verbal quiz mode active."),
        UltronProtocolItem(id: "overdrive", name: "Combat Overdrive Protocol", shortLabel: "OVERDRIVE", personalityId: "overdrive", tagline: "Maximum execution tempo across PC & iPhone 15."),
        UltronProtocolItem(id: "night_standby", name: "Night StandBy Protocol", shortLabel: "NIGHT DOCK", personalityId: "sovereign", tagline: "Pure #000000 OLED desk clock & overnight guard."),
    ]
}

struct FlashcardItem: Codable, Identifiable, Equatable {
    let id: String
    let question: String
    let answer: String
    let topic: String
}

final class UltronSettingsStore: ObservableObject {
    @AppStorage("ultron_pc_base_url") var pcBaseUrl: String = ""
    @AppStorage("ultron_pc_remote_url") var pcRemoteUrl: String = ""
    @AppStorage("ultron_pc_token") var pcToken: String = ""
    @AppStorage("ultron_gemini_api_key") var geminiApiKey: String = ""
    @AppStorage("ultron_gemini_model") var geminiModel: String = "gemini-2.5-flash"
    @AppStorage("ultron_operator_name") var operatorName: String = "Shannu"
    @AppStorage("ultron_personality_id") var personalityId: String = "sovereign"
    @AppStorage("ultron_always_on_screensaver") var alwaysOnScreensaver: Bool = true
    @AppStorage("ultron_low_battery_eco") var lowBatteryEcoMode: Bool = true
    @AppStorage("ultron_auto_dim_seconds") var autoDimSeconds: Double = 30.0
    @AppStorage("ultron_speak_responses") var speakResponses: Bool = true
    @AppStorage("ultron_use_pc_neural_voice") var usePcNeuralVoice: Bool = true
    @AppStorage("ultron_use_gemini_neural_voice") var useGeminiNeuralVoice: Bool = true
    @AppStorage("ultron_gemini_voice_name") var geminiVoiceName: String = "Charon"
    @AppStorage("ultron_live_activity_enabled") var liveActivityEnabled: Bool = false
    @AppStorage("ultron_require_faceid_sensitive") var requireFaceIdForSensitive: Bool = true
    @AppStorage("ultron_haptics_enabled") var hapticsEnabled: Bool = true
    @AppStorage("ultron_live_voice_mode") var liveVoiceMode: Bool = false
    @AppStorage("ultron_active_protocol_id") var activeProtocolId: String = "sovereign_default"
    @AppStorage("ultron_volume_voicemail_trigger") var volumeButtonVoicemailTrigger: Bool = true
    @AppStorage("ultron_auto_direct_link") var autoDirectLink: Bool = true
}
