import Foundation

struct DatasetReply {
    let reply: String
    let intentId: String
    let source: String
}

final class InstantDatasetEngine {
    private struct IntentRule {
        let id: String
        let strict: Bool
        let patterns: [String]
        let responses: [String]
    }

    private struct LearnedEntry: Codable {
        let q: String
        var a: String
    }

    private let cacheKey = "ultron_ios_learned_dataset_v1"
    private let maxCache = 80
    private var learned: [LearnedEntry] = []

    private static let timeFormatter: DateFormatter = {
        let tf = DateFormatter()
        tf.dateFormat = "h:mm a"
        return tf
    }()

    private static let dateFormatter: DateFormatter = {
        let df = DateFormatter()
        df.dateFormat = "MMMM d, yyyy"
        return df
    }()

    private static let weekdayFormatter: DateFormatter = {
        let wf = DateFormatter()
        wf.dateFormat = "EEEE"
        return wf
    }()

    private let techTerms: Set<String> = [
        "code", "python", "swift", "react", "bug", "error", "sql", "api", "explain",
        "write", "generate", "create", "fix", "debug", "summarize", "translate",
        "whatsapp", "gmail", "calendar", "call", "dial", "open", "search",
    ]

    private let intents: [IntentRule] = [
        IntentRule(
            id: "greeting_general",
            strict: true,
            patterns: ["hi", "hello", "hey", "heyy", "hey ultron", "hi ultron", "hello ultron", "yo", "yo ultron", "sup", "whats up", "what's up", "wake up", "wake up ultron"],
            responses: [
                "Hey {admin_name}! Ready right here on your iPhone — what's up?",
                "Yo {admin_name}! All systems sharp. What are we tackling?",
                "Right here, {admin_name}. Talk to me!",
            ]
        ),
        IntentRule(
            id: "greeting_morning",
            strict: true,
            patterns: ["good morning", "morning", "good morning ultron"],
            responses: [
                "Good morning, {admin_name}! Hope you rested well — ready whenever you are.",
                "Morning, {admin_name}! HUD is warmed up and standing by.",
            ]
        ),
        IntentRule(
            id: "greeting_afternoon",
            strict: true,
            patterns: ["good afternoon", "afternoon", "good afternoon ultron"],
            responses: [
                "Good afternoon, {admin_name}! What's next on our list?",
            ]
        ),
        IntentRule(
            id: "greeting_evening",
            strict: true,
            patterns: ["good evening", "evening", "good evening ultron"],
            responses: [
                "Good evening, {admin_name}! Tell me what you need.",
            ]
        ),
        IntentRule(
            id: "goodnight_bye",
            strict: true,
            patterns: ["good night", "goodnight", "bye", "see you later", "going to sleep"],
            responses: [
                "Good night, {admin_name}! Dropping into low-power OLED standby right here.",
            ]
        ),
        IntentRule(
            id: "status_check",
            strict: true,
            patterns: ["how are you", "how r u", "are you there", "you there", "are you online", "status check"],
            responses: [
                "Standing by at full readiness, {admin_name}.",
            ]
        ),
        IntentRule(
            id: "thanks",
            strict: true,
            patterns: ["thanks", "thank you", "thank you ultron", "nice", "awesome", "cool"],
            responses: [
                "Always got your back, {admin_name}!",
                "Anytime, bro.",
            ]
        ),
        IntentRule(
            id: "identity",
            strict: false,
            patterns: ["who are you", "what is ultron", "what can you do", "introduce yourself"],
            responses: [
                "I'm U.L.T.R.O.N — your personal AI co-pilot on both Windows and iPhone 15. I start on my instant local dataset and shift straight to Gemini AI once connected.",
            ]
        ),
        IntentRule(
            id: "time_now",
            strict: false,
            patterns: ["what time is it", "current time", "tell me the time", "time now"],
            responses: [
                "It's {current_time} on {weekday}, {admin_name}.",
            ]
        ),
        IntentRule(
            id: "date_today",
            strict: false,
            patterns: ["what day is it", "today date", "whats the date", "what is today's date"],
            responses: [
                "Today is {weekday}, {current_date}, {admin_name}.",
            ]
        ),
        IntentRule(
            id: "focus_support",
            strict: false,
            patterns: ["i feel stressed", "help me focus", "motivate me", "tired"],
            responses: [
                "Take one slow breath, {admin_name}. Pick just the next small step and lock in for 15 minutes — I'm right here with you.",
            ]
        ),
    ]

    init() {
        loadCache()
    }

    private func loadCache() {
        guard let data = UserDefaults.standard.data(forKey: cacheKey),
              let decoded = try? JSONDecoder().decode([LearnedEntry].self, from: data) else {
            return
        }
        learned = decoded
    }

    private func saveCache() {
        if let data = try? JSONEncoder().encode(Array(learned.suffix(maxCache))) {
            UserDefaults.standard.set(data, forKey: cacheKey)
        }
    }

    private func normalize(_ text: String) -> String {
        let stripped = text
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .lowercased()
            .replacingOccurrences(of: "hey ultron", with: "")
            .replacingOccurrences(of: "ultron", with: "")
        let allowed = CharacterSet.alphanumerics.union(.whitespaces)
        let scalars = stripped.unicodeScalars.filter { allowed.contains($0) }
        let cleaned = String(String.UnicodeScalarView(scalars))
        return cleaned.split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    private func hasDisqualifyingTech(_ norm: String) -> Bool {
        let words = Set(norm.split(separator: " ").map(String.init))
        return !words.isDisjoint(with: techTerms)
    }

    func tryReply(
        _ userText: String,
        routeState: BrainRouteState,
        operatorName: String,
        forceFallback: Bool = false
    ) -> DatasetReply? {
        let norm = normalize(userText)
        guard !norm.isEmpty else { return nil }

        let isDatasetActive = forceFallback || routeState == .datasetOnly || routeState == .warming
        let wordCount = norm.split(separator: " ").count
        let hasTech = hasDisqualifyingTech(norm)

        if isDatasetActive && !hasTech {
            if let hit = learned.first(where: { normalize($0.q) == norm }) {
                return DatasetReply(reply: hit.a, intentId: "learned_qa", source: "LEARNED CACHE")
            }
        }

        for rule in intents {
            if !rule.strict && !isDatasetActive {
                continue
            }
            if hasTech && wordCount > 4 {
                continue
            }
            for pat in rule.patterns {
                if norm == pat || (isDatasetActive && wordCount <= 6 && norm.contains(pat)) {
                    let chosen = rule.responses.randomElement() ?? rule.responses[0]
                    return DatasetReply(
                        reply: formatTemplate(chosen, operatorName: operatorName),
                        intentId: rule.id,
                        source: isDatasetActive ? "DATASET · WARMING" : "DATASET · INSTANT"
                    )
                }
            }
        }

        return nil
    }

    func recordLearnedQA(question: String, answer: String) {
        let qNorm = normalize(question)
        let cleanAns = answer.trimmingCharacters(in: .whitespacesAndNewlines)
        guard qNorm.count >= 3, qNorm.count <= 140, !cleanAns.isEmpty, cleanAns.count <= 500 else {
            return
        }
        guard !hasDisqualifyingTech(qNorm) else { return }

        let lowerAns = cleanAns.lowercased()
        if lowerAns.contains("[ultron_action]") || lowerAns.contains("error") || lowerAns.contains("api key") {
            return
        }

        if let idx = learned.firstIndex(where: { normalize($0.q) == qNorm }) {
            learned[idx].a = cleanAns
        } else {
            learned.append(LearnedEntry(q: question.trimmingCharacters(in: .whitespacesAndNewlines), a: cleanAns))
            if learned.count > maxCache {
                learned = Array(learned.suffix(maxCache))
            }
        }
        saveCache()
    }

    private func formatTemplate(_ template: String, operatorName: String) -> String {
        let now = Date()
        return template
            .replacingOccurrences(of: "{admin_name}", with: operatorName.isEmpty ? "Shannu" : operatorName)
            .replacingOccurrences(of: "{current_time}", with: Self.timeFormatter.string(from: now))
            .replacingOccurrences(of: "{current_date}", with: Self.dateFormatter.string(from: now))
            .replacingOccurrences(of: "{weekday}", with: Self.weekdayFormatter.string(from: now))
    }

    // MARK: - True Offline On-Device Reasoning (Math, Units & Local RAG)

    func tryOfflineReasoning(
        _ userText: String,
        memoryFacts: [String] = [],
        tutorLessons: [TutorLessonItem] = []
    ) -> DatasetReply? {
        let cleaned = userText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleaned.isEmpty else { return nil }

        if let convReply = tryUnitConversion(cleaned) {
            return DatasetReply(reply: convReply, intentId: "offline_unit", source: "ON-DEVICE ENGINE")
        }

        if let mathReply = tryOfflineMath(cleaned) {
            return DatasetReply(reply: mathReply, intentId: "offline_math", source: "ON-DEVICE ENGINE")
        }

        if let ragReply = tryLocalKnowledgeRAG(cleaned, memoryFacts: memoryFacts, tutorLessons: tutorLessons) {
            return DatasetReply(reply: ragReply, intentId: "offline_rag", source: "ON-DEVICE MEMORY RAG")
        }

        return nil
    }

    private func tryUnitConversion(_ raw: String) -> String? {
        let lower = raw.lowercased()
            .replacingOccurrences(of: "convert ", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        let tokens = lower.split(whereSeparator: \.isWhitespace).map(String.init)
        guard let numIdx = tokens.firstIndex(where: { Double($0) != nil }),
              let value = Double(tokens[numIdx]),
              numIdx + 1 < tokens.count else {
            return nil
        }
        let unit = tokens[numIdx + 1]
        if unit == "km" || unit == "kilometers" || unit == "kilometer" {
            return String(format: "%.3f km = %.3f miles", value, value * 0.621371)
        }
        if unit == "mi" || unit == "mile" || unit == "miles" {
            return String(format: "%.3f miles = %.3f km", value, value / 0.621371)
        }
        if unit == "c" || unit == "celsius" {
            return String(format: "%.2f °C = %.2f °F", value, value * 9.0 / 5.0 + 32.0)
        }
        if unit == "f" || unit == "fahrenheit" {
            return String(format: "%.2f °F = %.2f °C", value, (value - 32.0) * 5.0 / 9.0)
        }
        if unit == "kg" || unit == "kilograms" {
            return String(format: "%.2f kg = %.2f lbs", value, value * 2.20462)
        }
        if unit == "lb" || unit == "lbs" || unit == "pounds" {
            return String(format: "%.2f lbs = %.2f kg", value, value / 2.20462)
        }
        return nil
    }

    private func tryOfflineMath(_ raw: String) -> String? {
        var expr = raw.lowercased()
        for prefix in ["calculate ", "compute ", "what is ", "solve ", "eval "] {
            if expr.hasPrefix(prefix) {
                expr = String(expr.dropFirst(prefix.count))
                break
            }
        }
        expr = expr.trimmingCharacters(in: CharacterSet(charactersIn: " ?=.")).replacingOccurrences(of: " ", with: "")
        guard expr.count >= 3,
              expr.contains(where: { "+-*/".contains($0) }),
              expr.allSatisfy({ "0123456789.+-*/()".contains($0) }) else {
            return nil
        }
        guard let val = evaluateSafeArithmetic(expr), val.isFinite else { return nil }
        let formatted = val.rounded() == val ? String(format: "%.0f", val) : String(format: "%.4g", val)
        return "Offline calculation: \(expr) = \(formatted)"
    }

    private func evaluateSafeArithmetic(_ expr: String) -> Double? {
        let chars = Array(expr)
        var idx = 0

        func parseExpr() -> Double? {
            guard var val = parseTerm() else { return nil }
            while idx < chars.count {
                let op = chars[idx]
                if op == "+" || op == "-" {
                    idx += 1
                    guard let rhs = parseTerm() else { return nil }
                    val = (op == "+") ? (val + rhs) : (val - rhs)
                } else {
                    break
                }
            }
            return val
        }

        func parseTerm() -> Double? {
            guard var val = parseFactor() else { return nil }
            while idx < chars.count {
                let op = chars[idx]
                if op == "*" || op == "/" {
                    idx += 1
                    guard let rhs = parseFactor() else { return nil }
                    if op == "/" {
                        guard rhs != 0 else { return nil }
                        val /= rhs
                    } else {
                        val *= rhs
                    }
                } else {
                    break
                }
            }
            return val
        }

        func parseFactor() -> Double? {
            guard idx < chars.count else { return nil }
            if chars[idx] == "(" {
                idx += 1
                guard let inner = parseExpr(), idx < chars.count, chars[idx] == ")" else { return nil }
                idx += 1
                return inner
            }
            var sign = 1.0
            if chars[idx] == "-" {
                sign = -1.0
                idx += 1
            } else if chars[idx] == "+" {
                idx += 1
            }
            let start = idx
            var dots = 0
            while idx < chars.count && (chars[idx].isNumber || chars[idx] == ".") {
                if chars[idx] == "." { dots += 1 }
                idx += 1
            }
            guard idx > start, dots <= 1, let num = Double(String(chars[start..<idx])) else { return nil }
            return sign * num
        }

        guard let result = parseExpr(), idx == chars.count else { return nil }
        return result
    }

    private func tryLocalKnowledgeRAG(
        _ raw: String,
        memoryFacts: [String],
        tutorLessons: [TutorLessonItem]
    ) -> String? {
        let queryWords = Set(
            normalize(raw)
                .split(separator: " ")
                .map(String.init)
                .filter { $0.count >= 3 && !["what", "about", "remember", "does", "know", "tell", "with", "that", "this"].contains($0) }
        )
        guard !queryWords.isEmpty else { return nil }

        var bestScore = 0
        var bestHit = ""

        for fact in memoryFacts {
            let words = Set(normalize(fact).split(separator: " ").map(String.init))
            let overlap = queryWords.intersection(words).count
            if overlap > bestScore {
                bestScore = overlap
                bestHit = "From local Memory Graph: \(fact)"
            }
        }
        for lesson in tutorLessons where lesson.enabled {
            let words = Set(normalize("\(lesson.title) \(lesson.rule)").split(separator: " ").map(String.init))
            let overlap = queryWords.intersection(words).count
            if overlap > bestScore {
                bestScore = overlap
                bestHit = "From Tutor Rule (\(lesson.title)): \(lesson.rule)"
            }
        }
        return bestScore >= 1 ? bestHit : nil
    }
}
