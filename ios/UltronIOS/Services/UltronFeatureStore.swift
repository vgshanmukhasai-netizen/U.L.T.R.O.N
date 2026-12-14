import Foundation
import UIKit
import UserNotifications

@MainActor
final class UltronFeatureStore: ObservableObject {
    @Published var memoryFacts: [String] = []
    @Published var tutorLessons: [TutorLessonItem] = []
    @Published var tutorSkills: [TutorSkillItem] = []
    @Published var tasks: [UltronTaskItem] = []
    @Published var emails: [EmailPreviewItem] = []
    @Published var events: [CalendarEventItem] = []
    @Published var arxivPapers: [ArxivPaperItem] = []
    @Published var pcTelemetry: RemoteSystemSnapshot?
    @Published var auditReportText: String = ""
    @Published var activeProtocolName: String = "ULTRON Prime Standard"
    @Published var activeMission: RemoteMissionItem?
    @Published var missions: [RemoteMissionItem] = []
    @Published var clipboardItems: [SharedClipboardItem] = []
    @Published var flashcards: [FlashcardItem] = []

    private let factsKey = "ultron_ios_memory_facts_v1"
    private let lessonsKey = "ultron_ios_tutor_lessons_v1"
    private let skillsKey = "ultron_ios_tutor_skills_v1"
    private let tasksKey = "ultron_ios_tasks_v1"
    private let flashcardsKey = "ultron_ios_flashcards_v1"
    private static let isoFormatter = ISO8601DateFormatter()

    init() {
        loadAll()
        if tutorSkills.isEmpty {
            tutorSkills = [
                TutorSkillItem(id: "skill-morning-briefing", name: "Morning Briefing", description: "Checks Gmail, calendar, and readiness status.", commandPrompt: "Give me my morning briefing", runCount: 0),
                TutorSkillItem(id: "skill-study-mode", name: "Study Mode", description: "Focus & coding companion setup.", commandPrompt: "Switch to study focus mode and motivate me", runCount: 0),
                TutorSkillItem(id: "skill-focus-reset", name: "Focus Reset", description: "Clears distractions and prepares deep work.", commandPrompt: "Help me reset my focus right now", runCount: 0),
            ]
            saveSkills()
        }
        if flashcards.isEmpty {
            flashcards = [
                FlashcardItem(id: "fc_1", question: "Ohm's Law & Electrical Power", answer: "V = I * R, and Power P = V * I = I^2 * R.", topic: "Circuits"),
                FlashcardItem(id: "fc_2", question: "RC Low-Pass Cutoff Frequency", answer: "f_c = 1 / (2 * pi * R * C)", topic: "Signals"),
                FlashcardItem(id: "fc_3", question: "Self-Attention Scaled Dot Product", answer: "Attention(Q,K,V) = softmax((Q K^T) / sqrt(d_k)) V", topic: "AI / ML"),
                FlashcardItem(id: "fc_4", question: "Time Complexity of Binary Search", answer: "O(log n) time, O(1) iterative space.", topic: "Algorithms"),
            ]
            saveFlashcards()
        }
    }

    private func loadAll() {
        let dec = JSONDecoder()
        if let raw = UserDefaults.standard.stringArray(forKey: factsKey) {
            memoryFacts = raw
        }
        if let d = UserDefaults.standard.data(forKey: lessonsKey),
           let items = try? dec.decode([TutorLessonItem].self, from: d) {
            tutorLessons = items
        }
        if let d = UserDefaults.standard.data(forKey: skillsKey),
           let items = try? dec.decode([TutorSkillItem].self, from: d) {
            tutorSkills = items
        }
        if let d = UserDefaults.standard.data(forKey: tasksKey),
           let items = try? dec.decode([UltronTaskItem].self, from: d) {
            tasks = items
        }
        if let d = UserDefaults.standard.data(forKey: flashcardsKey),
           let items = try? dec.decode([FlashcardItem].self, from: d) {
            flashcards = items
        }
    }

    private func saveFacts() {
        UserDefaults.standard.set(Array(memoryFacts.suffix(80)), forKey: factsKey)
    }

    private func saveLessons() {
        if let d = try? JSONEncoder().encode(Array(tutorLessons.prefix(60))) {
            UserDefaults.standard.set(d, forKey: lessonsKey)
        }
    }

    private func saveSkills() {
        if let d = try? JSONEncoder().encode(Array(tutorSkills.prefix(40))) {
            UserDefaults.standard.set(d, forKey: skillsKey)
        }
    }

    private func saveTasks() {
        if let d = try? JSONEncoder().encode(Array(tasks.prefix(50))) {
            UserDefaults.standard.set(d, forKey: tasksKey)
        }
    }

    private func saveFlashcards() {
        if let d = try? JSONEncoder().encode(Array(flashcards.prefix(60))) {
            UserDefaults.standard.set(d, forKey: flashcardsKey)
        }
    }

    func addFlashcard(question: String, answer: String, topic: String = "Study") {
        let q = question.trimmingCharacters(in: .whitespacesAndNewlines)
        let a = answer.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !q.isEmpty, !a.isEmpty else { return }
        let card = FlashcardItem(
            id: "fc_\(UUID().uuidString.prefix(8).lowercased())",
            question: q,
            answer: a,
            topic: topic.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? "Study" : topic
        )
        flashcards.insert(card, at: 0)
        saveFlashcards()
    }

    func removeFlashcard(_ id: String) {
        flashcards.removeAll { $0.id == id }
        saveFlashcards()
    }

    func applyProtocolLocally(_ protocolId: String) -> UltronProtocolItem {
        let matched = UltronProtocolItem.defaults.first(where: { $0.id == protocolId }) ?? UltronProtocolItem.defaults[0]
        activeProtocolName = matched.name
        return matched
    }

    func addMemoryFact(_ fact: String) {
        let clean = fact.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty else { return }
        if !memoryFacts.contains(where: { $0.lowercased() == clean.lowercased() }) {
            memoryFacts.append(clean)
            saveFacts()
        }
    }

    func deleteMemoryFact(matching keyword: String) {
        let kw = keyword.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        memoryFacts.removeAll { $0.lowercased().contains(kw) || $0 == keyword }
        saveFacts()
    }

    func addLesson(title: String, rule: String, category: String = "custom") {
        let cleanRule = rule.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleanRule.isEmpty else { return }
        let cleanTitle = title.trimmingCharacters(in: .whitespacesAndNewlines)
        let item = TutorLessonItem(
            id: "lesson_\(UUID().uuidString.prefix(8).lowercased())",
            title: cleanTitle.isEmpty ? String(cleanRule.prefix(32)) : cleanTitle,
            rule: cleanRule,
            category: category,
            enabled: true
        )
        tutorLessons.insert(item, at: 0)
        saveLessons()
    }

    func toggleLesson(_ id: String) {
        guard let idx = tutorLessons.firstIndex(where: { $0.id == id }) else { return }
        tutorLessons[idx].enabled.toggle()
        saveLessons()
    }

    func removeLesson(_ id: String) {
        tutorLessons.removeAll { $0.id == id }
        saveLessons()
    }

    func recordSkillRun(_ id: String) {
        if let idx = tutorSkills.firstIndex(where: { $0.id == id }) {
            tutorSkills[idx].runCount += 1
            saveSkills()
        }
    }

    func scheduleLocalReminder(title: String, delayMinutes: Double, command: String = "") -> UltronTaskItem {
        let cleanTitle = title.trimmingCharacters(in: .whitespacesAndNewlines)
        let safeDelay = max(0.25, delayMinutes)
        let task = UltronTaskItem(
            id: "task_\(UUID().uuidString.prefix(8).lowercased())",
            title: cleanTitle.isEmpty ? "ULTRON Reminder" : cleanTitle,
            delayMinutes: safeDelay,
            command: command.trimmingCharacters(in: .whitespacesAndNewlines),
            createdAt: Self.isoFormatter.string(from: Date())
        )
        tasks.insert(task, at: 0)
        saveTasks()

        let taskId = task.id
        let taskTitle = task.title
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound, .badge]) { granted, _ in
            guard granted else { return }
            let content = UNMutableNotificationContent()
            content.title = "U.L.T.R.O.N Reminder"
            content.body = taskTitle
            content.sound = .default
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: max(5, safeDelay * 60.0), repeats: false)
            let req = UNNotificationRequest(identifier: taskId, content: content, trigger: trigger)
            center.add(req)
        }
        return task
    }

    func removeTask(_ id: String) {
        tasks.removeAll { $0.id == id }
        UNUserNotificationCenter.current().removePendingNotificationRequests(withIdentifiers: [id])
        saveTasks()
    }

    func buildDynamicSystemPrompt(operatorName: String, personalityId: String) -> String {
        let name = operatorName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? "Shannu" : operatorName
        let persona = UltronPersonality.byId(personalityId)

        var lines: [String] = [
            "You are ULTRON — \(name)'s loyal, informal best friend, engineering co-pilot, and personal OS companion running natively on his iPhone 15.",
            persona.directive,
            "Keep replies natural, crisp, and voice-friendly unless he asks for technical, coding, or research depth.",
        ]

        if !memoryFacts.isEmpty {
            let factsBlock = memoryFacts.suffix(12).map { "- \($0)" }.joined(separator: "\n")
            lines.append("Remembered Facts about \(name):\n\(factsBlock)")
        }

        let activeRules = tutorLessons.filter { $0.enabled }.prefix(10)
        if !activeRules.isEmpty {
            let rulesBlock = activeRules.map { "- [\($0.category.uppercased())] \($0.rule)" }.joined(separator: "\n")
            lines.append("Permanent Tutor Lessons:\n\(rulesBlock)")
        }

        return lines.joined(separator: "\n\n")
    }

    func computeLocalMasteryAudit() -> String {
        let activeLessons = tutorLessons.filter { $0.enabled }.count
        let score = min(100, 82 + min(10, activeLessons * 2) + min(8, tutorSkills.count * 2))
        let grade = score >= 95 ? "S" : (score >= 88 ? "A+" : "A")
        let report = "iPhone Mastery Audit: \(score)/100 (Grade \(grade)) · \(activeLessons) active lessons · \(tutorSkills.count) skills · \(memoryFacts.count) facts cached."
        auditReportText = report
        return report
    }

    func buildLocalNeuralNodes(pcOnline: Bool, routeState: BrainRouteState, unreadEmails: Int, batteryPercent: Int) -> [NeuralNodeItem] {
        [
            NeuralNodeItem(id: "ultron_core", label: "U.L.T.R.O.N CORE", subtitle: pcOnline ? "PC + iPhone Synced" : "iPhone 15 Native", layer: "CORE", status: "ACTIVE", active: true),
            NeuralNodeItem(id: "llm_brain", label: "Neural Brain", subtitle: routeState.rawValue, layer: "COGNITION", status: routeState == .datasetOnly ? "DATASET" : "ONLINE", active: routeState != .datasetOnly),
            NeuralNodeItem(id: "voice_io", label: "3-Tier Voice", subtitle: pcOnline ? "Edge TTS" : "Gemini Charon", layer: "SENSORY", status: "READY", active: true),
            NeuralNodeItem(id: "memory_graph", label: "Memory Graph", subtitle: "\(memoryFacts.count) stored facts", layer: "MEMORY", status: "SYNCED", active: true),
            NeuralNodeItem(id: "tutor_engine", label: "Tutor Studio", subtitle: "\(tutorLessons.filter { $0.enabled }.count) lessons · \(tutorSkills.count) skills", layer: "COGNITION", status: "ARMED", active: true),
            NeuralNodeItem(id: "vision_ai", label: "Vision Copilot", subtitle: pcOnline ? "PC Screen + Photo" : "Gemini Vision", layer: "SENSORY", status: "READY", active: true),
            NeuralNodeItem(id: "rnd_lab", label: "R&D & ArXiv", subtitle: "Circuit + Physics + Papers", layer: "EXECUTION", status: "READY", active: true),
            NeuralNodeItem(id: "device_tracker", label: "GPS & Telecom", subtitle: "Batt \(batteryPercent)% · Mail \(unreadEmails)", layer: "EXECUTION", status: pcOnline ? "LINKED" : "LOCAL", active: true),
        ]
    }

    // MARK: - On-Device R&D Engineering Calculators (Matches PC core/rnd_engine.py)

    func calculateOhm(voltage: Double?, current: Double?, resistance: Double?) -> String {
        if let i = current, let r = resistance, voltage == nil {
            let v = i * r
            return String(format: "Ohm's Law: V = %.3g V, I = %.3g A, R = %.3g Ω, P = %.3g W", v, i, r, v * i)
        }
        if let v = voltage, let r = resistance, r > 0, current == nil {
            let i = v / r
            return String(format: "Ohm's Law: V = %.3g V, I = %.3g A, R = %.3g Ω, P = %.3g W", v, i, r, v * i)
        }
        if let v = voltage, let i = current, i > 0, resistance == nil {
            let r = v / i
            return String(format: "Ohm's Law: V = %.3g V, I = %.3g A, R = %.3g Ω, P = %.3g W", v, i, r, v * i)
        }
        if let v = voltage, let i = current, let _ = resistance {
            return String(format: "Power P = %.3g W (V=%.3g V, I=%.3g A)", v * i, v, i)
        }
        return "Provide any two of Voltage (V), Current (A), or Resistance (Ω)."
    }

    func calculateRCFilter(resistance: Double, capacitanceMicroFarads: Double) -> String {
        let c = max(1e-12, capacitanceMicroFarads * 1e-6)
        let r = max(1e-6, resistance)
        let fc = 1.0 / (2.0 * Double.pi * r * c)
        let tauMs = r * c * 1000.0
        return String(format: "RC Low/High-Pass: Cutoff f_c = %.2f Hz | Time constant τ = %.3f ms", fc, tauMs)
    }

    func calculateRLC(resistance: Double, inductanceMilliHenry: Double, capacitanceMicroFarads: Double) -> String {
        let l = max(1e-12, inductanceMilliHenry * 1e-3)
        let c = max(1e-15, capacitanceMicroFarads * 1e-6)
        let r = max(1e-6, resistance)
        let f0 = 1.0 / (2.0 * Double.pi * sqrt(l * c))
        let q = (1.0 / r) * sqrt(l / c)
        return String(format: "RLC Resonance: f₀ = %.2f Hz | Q factor = %.2f", f0, q)
    }

    func calculateVoltageDivider(vin: Double, r1: Double, r2: Double) -> String {
        let denom = max(1e-9, r1 + r2)
        let vout = vin * r2 / denom
        return String(format: "Voltage Divider: Vout = %.3f V (Vin=%.2f V, R1=%.0f Ω, R2=%.0f Ω)", vout, vin, r1, r2)
    }

    func calculateLEDResistor(vSupply: Double, vLed: Double = 2.0, currentMa: Double = 20.0) -> String {
        let rOhm = (vSupply - vLed) / max(1e-6, currentMa / 1000.0)
        let pMw = (vSupply - vLed) * currentMa
        return String(format: "LED Series Resistor ≈ %.1f Ω (%.1f mW dissipation)", rOhm, pMw)
    }

    func calculateProjectile(velocityMs: Double, angleDeg: Double) -> String {
        let g = 9.81
        let rad = angleDeg * Double.pi / 180.0
        let tFlight = (2.0 * velocityMs * sin(rad)) / g
        let maxHeight = pow(velocityMs * sin(rad), 2) / (2.0 * g)
        let range = (pow(velocityMs, 2) * sin(2.0 * rad)) / g
        return String(format: "Projectile: Range = %.2f m | Max Height = %.2f m | Time = %.2f s", range, maxHeight, tFlight)
    }

    // MARK: - Natural Voice/Chat Parsers

    func parsePersonalitySwitch(_ text: String) -> UltronPersonality? {
        let lower = text.lowercased()
        let wantsSwitch = lower.contains("switch to") || lower.contains("mode") || lower.contains("personality")
        guard wantsSwitch else { return nil }
        if lower.contains("architect") || lower.contains("jarvis") { return UltronPersonality.byId("architect") }
        if lower.contains("overdrive") || lower.contains("combat") { return UltronPersonality.byId("overdrive") }
        if lower.contains("sentinel") || lower.contains("analyst") { return UltronPersonality.byId("sentinel") }
        if lower.contains("sovereign") || lower.contains("prime") { return UltronPersonality.byId("sovereign") }
        return nil
    }

    func parseRememberFact(_ text: String) -> String? {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        let lower = trimmed.lowercased()
        for prefix in ["remember that ", "remember ", "save fact: ", "memorize "] {
            if lower.hasPrefix(prefix) {
                let fact = String(trimmed.dropFirst(prefix.count)).trimmingCharacters(in: .whitespacesAndNewlines)
                return fact.isEmpty ? nil : fact
            }
        }
        return nil
    }

    func parseTeachLesson(_ text: String) -> (String, String)? {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        let lower = trimmed.lowercased()
        for prefix in ["teach ultron:", "teach ultron ", "learn rule:", "always rule:"] {
            if lower.hasPrefix(prefix) {
                let rule = String(trimmed.dropFirst(prefix.count)).trimmingCharacters(in: .whitespacesAndNewlines)
                if !rule.isEmpty {
                    return (String(rule.prefix(32)), rule)
                }
            }
        }
        return nil
    }

    func parseReminderCommand(_ text: String) -> (String, Double)? {
        let lower = text.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        guard lower.hasPrefix("remind me") else { return nil }
        let words = lower.split(separator: " ").map(String.init)
        var mins = 10.0
        for (idx, w) in words.enumerated() {
            if let val = Double(w) {
                if idx + 1 < words.count && words[idx + 1].hasPrefix("hour") {
                    mins = val * 60.0
                } else {
                    mins = val
                }
                break
            }
        }
        let body = lower
            .replacingOccurrences(of: "remind me in", with: "")
            .replacingOccurrences(of: "remind me to", with: "")
            .replacingOccurrences(of: "remind me", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        return (body.isEmpty ? "Scheduled Reminder" : body, mins)
    }

    // MARK: - Local iPhone Hardware Telemetry

    func collectLocalIphoneTelemetry(batteryPercent: Int, isCharging: Bool) -> (thermal: String, diskFreeGb: Double, diskTotalGb: Double, lowPower: Bool, iosVersion: String) {
        let thermalStr: String
        switch ProcessInfo.processInfo.thermalState {
        case .nominal: thermalStr = "NOMINAL (COOL)"
        case .fair: thermalStr = "FAIR"
        case .serious: thermalStr = "WARM"
        case .critical: thermalStr = "CRITICAL"
        @unknown default: thermalStr = "NORMAL"
        }

        var freeGb = 0.0
        var totalGb = 0.0
        if let attrs = try? FileManager.default.attributesOfFileSystem(forPath: NSHomeDirectory()) {
            if let freeBytes = attrs[.systemFreeSize] as? NSNumber {
                freeGb = freeBytes.doubleValue / (1024 * 1024 * 1024)
            }
            if let totalBytes = attrs[.systemSize] as? NSNumber {
                totalGb = totalBytes.doubleValue / (1024 * 1024 * 1024)
            }
        }
        return (thermalStr, freeGb, totalGb, ProcessInfo.processInfo.isLowPowerModeEnabled, UIDevice.current.systemVersion)
    }
}
