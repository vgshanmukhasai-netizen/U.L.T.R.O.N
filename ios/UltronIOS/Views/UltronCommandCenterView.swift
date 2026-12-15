import PhotosUI
import SwiftUI
import UIKit

struct UltronCommandCenterView: View {
    @EnvironmentObject private var appState: AppState
    @Environment(\.dismiss) private var dismiss
    @State private var lessonTitle: String = ""
    @State private var lessonRule: String = ""
    @State private var newFactText: String = ""

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                // Horizontal Module Switcher
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 8) {
                        ForEach(UltronFeatureModule.allCases) { mod in
                            let selected = (appState.selectedFeatureModule == mod)
                            Button {
                                if mod == .tracker {
                                    dismiss()
                                    appState.showTrackerSheet = true
                                } else if mod == .comms {
                                    dismiss()
                                    appState.showActivitySheet = true
                                } else {
                                    appState.selectedFeatureModule = mod
                                }
                            } label: {
                                HStack(spacing: 5) {
                                    Image(systemName: mod.icon)
                                        .font(.system(size: 11))
                                    Text(mod.rawValue.uppercased())
                                        .font(.system(size: 10, weight: .bold, design: .monospaced))
                                }
                                .padding(.horizontal, 11)
                                .padding(.vertical, 7)
                                .background(Capsule().fill(selected ? UltronTheme.gold : UltronTheme.panelDark))
                                .overlay(Capsule().stroke(selected ? UltronTheme.goldBright : UltronTheme.glassBorder, lineWidth: 1))
                                .foregroundColor(selected ? .black : UltronTheme.goldBright)
                                .contentShape(Capsule())
                            }
                            .buttonStyle(.plain)
                        }
                    }
                    .padding(.horizontal, 14)
                    .padding(.vertical, 10)
                }
                .background(Color.black)

                Divider().overlay(UltronTheme.glassBorder)

                ScrollView {
                    VStack(spacing: 14) {
                        switch appState.selectedFeatureModule {
                        case .launcher:
                            launcherModule
                        case .neural:
                            neuralModule
                        case .tutor:
                            tutorModule
                        case .memory:
                            memoryModule
                        case .vision:
                            VisionParityPanel()
                        case .agents:
                            AgentsCodingParityPanel()
                        case .rnd:
                            RndEngineeringParityPanel()
                        case .tasks:
                            TasksParityPanel()
                        case .automation:
                            AutomationParityPanel()
                        case .briefing:
                            BriefingParityPanel()
                        case .monitor:
                            MonitorParityPanel()
                        case .continuity:
                            ContinuityMissionsParityPanel()
                        case .desk:
                            DeskConsoleView()
                        case .remoteDesk:
                            RemoteDesktopView()
                        case .tracker, .comms:
                            launcherModule
                        }
                    }
                    .padding(14)
                }
            }
            .background(Color.black.ignoresSafeArea())
            .navigationTitle("ULTRON OS SUITE")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Text(appState.pcOnline ? "PC LINKED" : "5G+ NATIVE")
                        .font(.system(size: 9.5, weight: .bold, design: .monospaced))
                        .foregroundColor(appState.pcOnline ? UltronTheme.goldBright : UltronTheme.crimsonBright)
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
            .task {
                await appState.syncAllFeatureStoresFromPC()
            }
        }
    }

    // MARK: - 1. Full Launcher & Neural Personalities

    private var launcherModule: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("ACTIVE NEURAL PERSONALITY")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.goldBright)

            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 8) {
                ForEach(UltronPersonality.all) { persona in
                    let active = (appState.settings.personalityId == persona.id)
                    Button {
                        appState.switchPersonality(persona.id)
                    } label: {
                        VStack(alignment: .leading, spacing: 3) {
                            Text(persona.shortLabel)
                                .font(.system(size: 11, weight: .bold, design: .monospaced))
                                .foregroundColor(active ? .black : UltronTheme.goldBright)
                            Text(persona.name)
                                .font(.system(size: 10.5, weight: .medium))
                                .foregroundColor(active ? .black.opacity(0.85) : UltronTheme.textSecondary)
                                .lineLimit(1)
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(10)
                        .background(RoundedRectangle(cornerRadius: 11).fill(active ? UltronTheme.gold : UltronTheme.panelDark))
                        .overlay(RoundedRectangle(cornerRadius: 11).stroke(active ? UltronTheme.goldBright : UltronTheme.glassBorder, lineWidth: 1))
                        .contentShape(RoundedRectangle(cornerRadius: 11))
                    }
                    .buttonStyle(.plain)
                }
            }

            Text("ALL ULTRON OS MODULES (PC + IPHONE)")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.goldBright)

            LazyVGrid(columns: [GridItem(.adaptive(minimum: 95), spacing: 10)], spacing: 10) {
                ForEach(UltronFeatureModule.allCases.filter { $0 != .launcher }) { mod in
                    Button {
                        if mod == .tracker {
                            dismiss()
                            appState.showTrackerSheet = true
                        } else if mod == .comms {
                            dismiss()
                            appState.showActivitySheet = true
                        } else {
                            appState.selectedFeatureModule = mod
                        }
                    } label: {
                        VStack(spacing: 6) {
                            Image(systemName: mod.icon)
                                .font(.system(size: 19))
                                .foregroundColor(UltronTheme.goldBright)
                            Text(mod.rawValue)
                                .font(.system(size: 11, weight: .semibold))
                                .foregroundColor(UltronTheme.textPrimary)
                        }
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 12)
                        .background(RoundedRectangle(cornerRadius: 12).fill(UltronTheme.panelDark))
                        .overlay(RoundedRectangle(cornerRadius: 12).stroke(UltronTheme.glassBorder, lineWidth: 1))
                        .contentShape(RoundedRectangle(cornerRadius: 12))
                    }
                    .buttonStyle(.plain)
                }
            }

            Divider().overlay(UltronTheme.glassBorder)

            Text("IPHONE APPS LAUNCHPAD")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.crimsonBright)

            LazyVGrid(columns: [GridItem(.adaptive(minimum: 84), spacing: 10)], spacing: 10) {
                ForEach(PhoneActionRouter.quickApps) { item in
                    Button {
                        _ = PhoneActionRouter.openScheme(item.scheme)
                        dismiss()
                    } label: {
                        VStack(spacing: 6) {
                            Image(systemName: item.icon)
                                .font(.system(size: 18))
                                .foregroundColor(item.accent)
                            Text(item.name)
                                .font(.system(size: 10.5, weight: .medium))
                                .foregroundColor(UltronTheme.textPrimary)
                        }
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 10)
                        .background(RoundedRectangle(cornerRadius: 11).fill(UltronTheme.panelDark))
                        .overlay(RoundedRectangle(cornerRadius: 11).stroke(item.accent.opacity(0.45), lineWidth: 1))
                        .contentShape(RoundedRectangle(cornerRadius: 11))
                    }
                    .buttonStyle(.plain)
                }
            }
        }
    }

    // MARK: - 2. Neural Schema Topology

    private var neuralModule: some View {
        let nodes = appState.features.buildLocalNeuralNodes(
            pcOnline: appState.pcOnline,
            routeState: appState.routeState,
            unreadEmails: appState.unreadEmails,
            batteryPercent: appState.batteryPercent
        )
        return VStack(alignment: .leading, spacing: 12) {
            Text("LIVE NEURAL SCHEMA SYNAPSES")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.goldBright)

            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 10) {
                ForEach(nodes) { node in
                    VStack(alignment: .leading, spacing: 4) {
                        HStack {
                            Circle()
                                .fill(node.active ? UltronTheme.goldBright : UltronTheme.crimson)
                                .frame(width: 7, height: 7)
                            Text(node.layer)
                                .font(.system(size: 9, weight: .bold, design: .monospaced))
                                .foregroundColor(UltronTheme.gold)
                            Spacer()
                            Text(node.status)
                                .font(.system(size: 8.5, weight: .bold, design: .monospaced))
                                .foregroundColor(node.active ? UltronTheme.goldBright : UltronTheme.textSecondary)
                        }
                        Text(node.label)
                            .font(.system(size: 13, weight: .bold))
                            .foregroundColor(UltronTheme.textPrimary)
                        Text(node.subtitle)
                            .font(.system(size: 11))
                            .foregroundColor(UltronTheme.textSecondary)
                    }
                    .padding(11)
                    .background(RoundedRectangle(cornerRadius: 12).fill(UltronTheme.panelDark))
                    .overlay(RoundedRectangle(cornerRadius: 12).stroke(UltronTheme.glassBorder, lineWidth: 1))
                }
            }
        }
    }

    // MARK: - 3. Tutor Studio

    private var tutorModule: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("TUTOR STUDIO & MASTERY AUDIT")
                    .font(.system(size: 11, weight: .bold, design: .monospaced))
                    .foregroundColor(UltronTheme.goldBright)
                Spacer()
                Button("Run Audit") {
                    Task { await appState.runMasteryAuditEverywhere() }
                }
                .font(.caption.bold())
                .padding(.horizontal, 10)
                .padding(.vertical, 5)
                .background(Capsule().fill(UltronTheme.gold))
                .foregroundColor(.black)
            }

            if !appState.features.auditReportText.isEmpty {
                Text(appState.features.auditReportText)
                    .font(.caption)
                    .foregroundColor(UltronTheme.goldBright)
                    .padding(10)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
            }

            VStack(spacing: 8) {
                TextField("Lesson title (optional)", text: $lessonTitle)
                    .textFieldStyle(.roundedBorder)
                TextField("Teach permanent rule (e.g. Always reply in bullets)", text: $lessonRule)
                    .textFieldStyle(.roundedBorder)
                Button("Teach ULTRON") {
                    let rule = lessonRule
                    let title = lessonTitle
                    lessonTitle = ""
                    lessonRule = ""
                    Task { await appState.teachLessonEverywhere(title: title, rule: rule) }
                }
                .buttonStyle(.borderedProminent)
                .tint(UltronTheme.gold)
                .disabled(lessonRule.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            }

            Text("TAUGHT SKILLS")
                .font(.system(size: 10.5, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.crimsonBright)

            ForEach(appState.features.tutorSkills) { skill in
                HStack {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(skill.name)
                            .font(.system(size: 13, weight: .bold))
                            .foregroundColor(UltronTheme.textPrimary)
                        Text(skill.description)
                            .font(.caption)
                            .foregroundColor(UltronTheme.textSecondary)
                    }
                    Spacer()
                    Button("Run") {
                        dismiss()
                        appState.features.recordSkillRun(skill.id)
                        Task { await appState.triggerSkill(skill.id, label: skill.name) }
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(UltronTheme.crimson)
                }
                .padding(10)
                .background(RoundedRectangle(cornerRadius: 11).fill(UltronTheme.panelDark))
            }

            ForEach(appState.features.tutorLessons) { lesson in
                HStack {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(lesson.title)
                            .font(.caption.bold())
                            .foregroundColor(UltronTheme.goldBright)
                        Text(lesson.rule)
                            .font(.caption)
                            .foregroundColor(UltronTheme.textPrimary)
                    }
                    Spacer()
                    Button(lesson.enabled ? "ON" : "OFF") {
                        appState.features.toggleLesson(lesson.id)
                    }
                    .font(.caption2.monospaced())
                    .foregroundColor(lesson.enabled ? UltronTheme.goldBright : UltronTheme.textSecondary)
                }
                .padding(10)
                .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
            }
        }
    }

    // MARK: - 4. Memory Graph

    private var memoryModule: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("PERMANENT MEMORY GRAPH (\(appState.features.memoryFacts.count))")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.goldBright)

            HStack(spacing: 8) {
                TextField("Remember a permanent fact...", text: $newFactText)
                    .textFieldStyle(.roundedBorder)
                Button("Save") {
                    let fact = newFactText
                    newFactText = ""
                    Task { await appState.saveMemoryFactEverywhere(fact) }
                }
                .buttonStyle(.borderedProminent)
                .tint(UltronTheme.gold)
                .disabled(newFactText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            }

            if appState.features.memoryFacts.isEmpty {
                Text("No facts stored yet. Say 'remember that my birthday is...' or add one above — synced with PC & Gemini.")
                    .font(.caption)
                    .foregroundColor(UltronTheme.textSecondary)
                    .padding(12)
                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
            } else {
                ForEach(appState.features.memoryFacts, id: \.self) { fact in
                    HStack {
                        Image(systemName: "sparkle")
                            .foregroundColor(UltronTheme.goldBright)
                        Text(fact)
                            .font(.system(size: 12.5))
                            .foregroundColor(UltronTheme.textPrimary)
                        Spacer()
                        Button {
                            Task { await appState.deleteMemoryFactEverywhere(fact) }
                        } label: {
                            Image(systemName: "trash")
                                .font(.caption)
                                .foregroundColor(UltronTheme.crimsonBright)
                        }
                        .buttonStyle(.plain)
                    }
                    .padding(10)
                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
                }
            }
        }
    }
}

// MARK: - 5. Vision AI Panel (PhotosPicker + Live PC Screen Frame + Gemini Vision)

private struct VisionParityPanel: View {
    @EnvironmentObject private var appState: AppState
    @State private var selectedPhoto: PhotosPickerItem?
    @State private var previewImageData: Data?
    @State private var scanProfile: String = "General"
    @State private var speakDiagnosis: Bool = true
    @State private var promptText: String = "Explain what is on this screen and suggest next steps."
    @State private var analysisResult: String = ""
    @State private var analyzing: Bool = false

    private let profiles = ["General", "Circuit / PCB", "Code / Debug", "Math / Study"]

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("TACTICAL HUD SCANNER · VISION AI")
                    .font(.system(size: 11, weight: .bold, design: .monospaced))
                    .foregroundColor(UltronTheme.goldBright)
                Spacer()
                Toggle("Speak", isOn: $speakDiagnosis)
                    .labelsHidden()
                    .tint(UltronTheme.gold)
            }

            Picker("Scan Mode", selection: $scanProfile) {
                ForEach(profiles, id: \.self) { Text($0).tag($0) }
            }
            .pickerStyle(.segmented)
            .onChange(of: scanProfile) { _, mode in
                switch mode {
                case "Circuit / PCB":
                    promptText = "Identify electronic components, wiring connections, polarity, and potential shorts."
                case "Code / Debug":
                    promptText = "Read the code/error on screen, diagnose the bug, and give the exact fix."
                case "Math / Study":
                    promptText = "Solve this problem step by step and summarize key formulas."
                default:
                    promptText = "Explain what is on this screen and suggest next steps."
                }
            }

            HStack(spacing: 10) {
                PhotosPicker(selection: $selectedPhoto, matching: .images) {
                    Label("Pick Photo / Scan", systemImage: "viewfinder")
                        .font(.system(size: 12, weight: .semibold))
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 10)
                        .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.gold))
                        .foregroundColor(.black)
                }
                .onChange(of: selectedPhoto) { _, item in
                    guard let item else { return }
                    Task {
                        if let raw = try? await item.loadTransferable(type: Data.self),
                           let uiImg = UIImage(data: raw),
                           let jpeg = uiImg.jpegData(compressionQuality: 0.72) {
                            await MainActor.run {
                                previewImageData = jpeg
                            }
                        }
                    }
                }

                Button {
                    Task {
                        if let frame = await appState.client.fetchPCLiveScreenFrame(settings: appState.settings) {
                            previewImageData = frame
                        } else {
                            analysisResult = "PC live screen unavailable — pair over Wi-Fi or 5G Tunnel and enable Screen Copilot."
                        }
                    }
                } label: {
                    Label("PC Screen", systemImage: "desktopcomputer")
                        .font(.system(size: 12, weight: .semibold))
                        .padding(.horizontal, 12)
                        .padding(.vertical, 10)
                        .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
                        .overlay(RoundedRectangle(cornerRadius: 10).stroke(UltronTheme.glassBorder, lineWidth: 1))
                        .foregroundColor(UltronTheme.goldBright)
                }
                .buttonStyle(.plain)
            }

            if let data = previewImageData, let uiImg = UIImage(data: data) {
                ZStack {
                    Image(uiImage: uiImg)
                        .resizable()
                        .scaledToFit()
                        .frame(maxHeight: 205)
                        .clipShape(RoundedRectangle(cornerRadius: 12))
                    RoundedRectangle(cornerRadius: 12)
                        .stroke(UltronTheme.crimsonBright.opacity(0.8), style: StrokeStyle(lineWidth: 1.5, dash: [14, 8]))
                    VStack {
                        HStack {
                            Text("HUD TARGET · \(scanProfile.uppercased())")
                                .font(.system(size: 8.5, weight: .bold, design: .monospaced))
                                .padding(.horizontal, 7)
                                .padding(.vertical, 3)
                                .background(Capsule().fill(Color.black.opacity(0.75)))
                                .foregroundColor(UltronTheme.goldBright)
                            Spacer()
                        }
                        Spacer()
                    }
                    .padding(8)
                }
            }

            TextField("What should ULTRON look for?", text: $promptText)
                .textFieldStyle(.roundedBorder)

            Button {
                guard let jpeg = previewImageData else { return }
                analyzing = true
                appState.playHaptic(.lockOn)
                Task {
                    let (text, err) = await appState.client.analyzeVisionImage(
                        jpeg,
                        prompt: "[\(scanProfile) Scan] \(promptText)",
                        settings: appState.settings,
                        pcOnline: appState.pcOnline
                    )
                    analyzing = false
                    let output = text ?? (err ?? "Analysis failed.")
                    analysisResult = output
                    if speakDiagnosis && text != nil {
                        await appState.voice.speakWithUltronVoice(output, client: appState.client, settings: appState.settings, pcOnline: appState.pcOnline)
                    }
                }
            } label: {
                Text(analyzing ? "Scanning..." : "Scan with ULTRON HUD")
                    .font(.system(size: 13, weight: .bold))
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 10)
                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.crimson))
                    .foregroundColor(.white)
            }
            .buttonStyle(.plain)
            .disabled(previewImageData == nil || analyzing)

            if !analysisResult.isEmpty {
                Text(analysisResult)
                    .font(.system(size: 12.5))
                    .foregroundColor(UltronTheme.textPrimary)
                    .padding(12)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 11).fill(UltronTheme.panelDark))
            }
        }
    }
}

// MARK: - 6. Agents, Coding & Web Research Panel

private struct AgentsCodingParityPanel: View {
    @EnvironmentObject private var appState: AppState
    @State private var selectedAgent: String = "Coding"
    @State private var taskPrompt: String = ""
    @State private var outputText: String = ""
    @State private var running: Bool = false

    private let agents = ["Coding", "Research", "Computer Control", "Vision"]

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("AGENTS · CODING · WEB RESEARCH")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.goldBright)

            Picker("Agent", selection: $selectedAgent) {
                ForEach(agents, id: \.self) { Text($0).tag($0) }
            }
            .pickerStyle(.segmented)

            TextField("Enter coding task, bug, or research topic...", text: $taskPrompt, axis: .vertical)
                .lineLimit(2...5)
                .textFieldStyle(.roundedBorder)

            HStack(spacing: 10) {
                Button {
                    let prompt = taskPrompt.trimmingCharacters(in: .whitespacesAndNewlines)
                    guard !prompt.isEmpty else { return }
                    running = true
                    Task {
                        if selectedAgent == "Research" {
                            outputText = await appState.client.runResearch(prompt, settings: appState.settings, pcOnline: appState.pcOnline)
                        } else {
                            let fullPrompt = "[\(selectedAgent) Agent Mode] \(prompt)"
                            let (msg, err) = await appState.client.queryGeminiDirect(
                                fullPrompt,
                                settings: appState.settings,
                                history: [],
                                customSystemPrompt: appState.features.buildDynamicSystemPrompt(operatorName: appState.settings.operatorName, personalityId: appState.settings.personalityId)
                            )
                            outputText = msg?.content ?? (err ?? "Connect Gemini API or PC to run agents.")
                        }
                        running = false
                    }
                } label: {
                    Text(running ? "Running..." : "Execute \(selectedAgent)")
                        .font(.system(size: 12.5, weight: .bold))
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 10)
                        .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.gold))
                        .foregroundColor(.black)
                }
                .buttonStyle(.plain)
                .disabled(running)

                if !outputText.isEmpty {
                    Button("Copy") {
                        UIPasteboard.general.string = outputText
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(UltronTheme.crimson)
                }
            }

            if !outputText.isEmpty {
                Text(outputText)
                    .font(.system(size: 12.5, design: .monospaced))
                    .foregroundColor(UltronTheme.textPrimary)
                    .padding(12)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 11).fill(UltronTheme.panelDark))
            }
        }
    }
}

// MARK: - 7. R&D Engineering Calculators + ArXiv Panel

private struct RndEngineeringParityPanel: View {
    @EnvironmentObject private var appState: AppState
    @State private var calcMode: String = "Ohm's Law"
    @State private var p1: String = "12"
    @State private var p2: String = "1000"
    @State private var p3: String = "10"
    @State private var calcResult: String = ""
    @State private var arxivQuery: String = ""
    @State private var searchingArxiv: Bool = false

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("R&D ENGINEERING LAB + ARXIV SEARCH")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.goldBright)

            Picker("Calculator", selection: $calcMode) {
                Text("Ohm").tag("Ohm's Law")
                Text("RC").tag("RC Filter")
                Text("RLC").tag("RLC")
                Text("Divider").tag("Divider")
                Text("LED").tag("LED")
                Text("Projectile").tag("Projectile")
            }
            .pickerStyle(.segmented)

            HStack(spacing: 8) {
                TextField("Param 1 (V / R / Vin / v₀)", text: $p1)
                    .keyboardType(.decimalPad)
                    .textFieldStyle(.roundedBorder)
                TextField("Param 2 (R / C µF / R2 / θ°)", text: $p2)
                    .keyboardType(.decimalPad)
                    .textFieldStyle(.roundedBorder)
                TextField("Param 3 (L mH / I mA)", text: $p3)
                    .keyboardType(.decimalPad)
                    .textFieldStyle(.roundedBorder)
            }

            Button("Calculate On-Device") {
                let v1 = Double(p1) ?? 0
                let v2 = Double(p2) ?? 0
                let v3 = Double(p3) ?? 0
                switch calcMode {
                case "Ohm's Law":
                    calcResult = appState.features.calculateOhm(voltage: v1 > 0 ? v1 : nil, current: nil, resistance: v2 > 0 ? v2 : nil)
                case "RC Filter":
                    calcResult = appState.features.calculateRCFilter(resistance: v1, capacitanceMicroFarads: v2)
                case "RLC":
                    calcResult = appState.features.calculateRLC(resistance: v1, inductanceMilliHenry: v3, capacitanceMicroFarads: v2)
                case "Divider":
                    calcResult = appState.features.calculateVoltageDivider(vin: v1, r1: v2, r2: v3)
                case "LED":
                    calcResult = appState.features.calculateLEDResistor(vSupply: v1, vLed: max(0.5, v2 == 1000 ? 2.0 : v2), currentMa: max(1, v3))
                default:
                    calcResult = appState.features.calculateProjectile(velocityMs: v1, angleDeg: v2 == 1000 ? 45 : v2)
                }
            }
            .buttonStyle(.borderedProminent)
            .tint(UltronTheme.gold)

            if !calcResult.isEmpty {
                Text(calcResult)
                    .font(.caption.monospaced())
                    .foregroundColor(UltronTheme.goldBright)
                    .padding(10)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
            }

            Divider().overlay(UltronTheme.glassBorder)

            HStack(spacing: 8) {
                TextField("Search ArXiv papers (e.g. transformers)", text: $arxivQuery)
                    .textFieldStyle(.roundedBorder)
                Button(searchingArxiv ? "..." : "Search") {
                    searchingArxiv = true
                    Task {
                        let papers = await appState.client.searchArxiv(arxivQuery, settings: appState.settings, pcOnline: appState.pcOnline)
                        await MainActor.run {
                            appState.features.arxivPapers = papers
                            searchingArxiv = false
                        }
                    }
                }
                .buttonStyle(.borderedProminent)
                .tint(UltronTheme.crimson)
            }

            ForEach(appState.features.arxivPapers) { paper in
                VStack(alignment: .leading, spacing: 4) {
                    Text(paper.title)
                        .font(.caption.bold())
                        .foregroundColor(UltronTheme.goldBright)
                    Text(paper.summary)
                        .font(.caption2)
                        .foregroundColor(UltronTheme.textSecondary)
                        .lineLimit(3)
                }
                .padding(10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
            }
        }
    }
}

// MARK: - 8. Autonomous Tasks & Reminders Panel

private struct TasksParityPanel: View {
    @EnvironmentObject private var appState: AppState
    @State private var title: String = ""
    @State private var delayMins: String = "15"

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("AUTONOMOUS TASKS & IPHONE REMINDERS")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.goldBright)

            HStack(spacing: 8) {
                TextField("Reminder / Task title", text: $title)
                    .textFieldStyle(.roundedBorder)
                TextField("Min", text: $delayMins)
                    .keyboardType(.decimalPad)
                    .frame(width: 58)
                    .textFieldStyle(.roundedBorder)
                Button("Add") {
                    let t = title.trimmingCharacters(in: .whitespacesAndNewlines)
                    guard !t.isEmpty else { return }
                    let mins = Double(delayMins) ?? 15
                    title = ""
                    Task { await appState.createTaskEverywhere(title: t, delayMinutes: mins) }
                }
                .buttonStyle(.borderedProminent)
                .tint(UltronTheme.gold)
            }

            if appState.features.tasks.isEmpty {
                Text("No scheduled tasks yet. Tasks trigger native iPhone notifications (and sync with your PC scheduler when on Wi-Fi).")
                    .font(.caption)
                    .foregroundColor(UltronTheme.textSecondary)
                    .padding(12)
                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
            } else {
                ForEach(appState.features.tasks) { item in
                    HStack {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(item.title)
                                .font(.system(size: 13, weight: .semibold))
                                .foregroundColor(UltronTheme.textPrimary)
                            Text("Due in \(Int(item.delayMinutes)) min")
                                .font(.caption2.monospaced())
                                .foregroundColor(UltronTheme.gold)
                        }
                        Spacer()
                        Button {
                            Task { await appState.deleteTaskEverywhere(item.id) }
                        } label: {
                            Image(systemName: "trash")
                                .foregroundColor(UltronTheme.crimsonBright)
                        }
                        .buttonStyle(.plain)
                    }
                    .padding(10)
                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
                }
            }
        }
    }
}

// MARK: - 9. PC Remote Control & Automation Panel

private struct PcControlItem: Identifiable {
    let id: String
    let label: String
    let icon: String
    let action: String
    let target: String
}

private struct AutomationParityPanel: View {
    @EnvironmentObject private var appState: AppState
    @State private var feedback: String = ""

    private let pcControls: [PcControlItem] = [
        PcControlItem(id: "Vol +", label: "Vol +", icon: "speaker.wave.3.fill", action: "volume_up", target: ""),
        PcControlItem(id: "Vol -", label: "Vol -", icon: "speaker.wave.1.fill", action: "volume_down", target: ""),
        PcControlItem(id: "Mute", label: "Mute", icon: "speaker.slash.fill", action: "volume_mute", target: ""),
        PcControlItem(id: "Play/Pause", label: "Play/Pause", icon: "playpause.fill", action: "media_play_pause", target: ""),
        PcControlItem(id: "Next Song", label: "Next Song", icon: "forward.fill", action: "media_next", target: ""),
        PcControlItem(id: "YT Music", label: "YT Music", icon: "music.note", action: "play_yt_music", target: "focus music"),
        PcControlItem(id: "Chrome", label: "Chrome", icon: "globe", action: "open_app", target: "chrome"),
        PcControlItem(id: "VS Code", label: "VS Code", icon: "chevron.left.forwardslash.chevron.right", action: "open_app", target: "code"),
        PcControlItem(id: "Lock PC", label: "Lock PC", icon: "lock.fill", action: "lock_screen", target: ""),
        PcControlItem(id: "Sleep PC", label: "Sleep PC", icon: "moon.fill", action: "sleep_pc", target: ""),
    ]

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("WINDOWS PC REMOTE AUTOMATION")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.goldBright)

            LazyVGrid(columns: [GridItem(.adaptive(minimum: 92), spacing: 9)], spacing: 9) {
                ForEach(pcControls) { ctrl in
                    Button {
                        Task {
                            let (_, msg) = await appState.executeSensitivePCAutomation(action: ctrl.action, target: ctrl.target)
                            feedback = msg
                        }
                    } label: {
                        VStack(spacing: 6) {
                            Image(systemName: ctrl.icon)
                                .font(.system(size: 16))
                                .foregroundColor(ctrl.action == "lock_screen" || ctrl.action == "sleep_pc" ? UltronTheme.crimsonBright : UltronTheme.goldBright)
                            Text(ctrl.label)
                                .font(.system(size: 11, weight: .semibold))
                                .foregroundColor(UltronTheme.textPrimary)
                        }
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 11)
                        .background(RoundedRectangle(cornerRadius: 11).fill(UltronTheme.panelDark))
                        .overlay(RoundedRectangle(cornerRadius: 11).stroke(UltronTheme.glassBorder, lineWidth: 1))
                        .contentShape(RoundedRectangle(cornerRadius: 11))
                    }
                    .buttonStyle(.plain)
                }
            }

            if !feedback.isEmpty {
                Text(feedback)
                    .font(.caption)
                    .foregroundColor(UltronTheme.goldBright)
                    .padding(10)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
            }
        }
    }
}

// MARK: - 10. Gmail & Calendar Briefing Panel

private struct BriefingParityPanel: View {
    @EnvironmentObject private var appState: AppState

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("GMAIL (\(appState.unreadEmails)) & CALENDAR (\(appState.upcomingEvents))")
                    .font(.system(size: 11, weight: .bold, design: .monospaced))
                    .foregroundColor(UltronTheme.goldBright)
                Spacer()
                Button("Read Aloud") {
                    Task { await appState.triggerSkill("skill-morning-briefing", label: "Morning Briefing") }
                }
                .font(.caption.bold())
                .padding(.horizontal, 10)
                .padding(.vertical, 5)
                .background(Capsule().fill(UltronTheme.gold))
                .foregroundColor(.black)
            }

            if appState.features.emails.isEmpty && appState.features.events.isEmpty {
                Text("Connect to PC ULTRON on Wi-Fi to load your Gmail subjects and Google Calendar events here (or open Apple Mail / Calendar from Launcher).")
                    .font(.caption)
                    .foregroundColor(UltronTheme.textSecondary)
                    .padding(12)
                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
            } else {
                ForEach(appState.features.emails) { mail in
                    VStack(alignment: .leading, spacing: 2) {
                        Text(mail.subject)
                            .font(.caption.bold())
                            .foregroundColor(UltronTheme.textPrimary)
                        Text(mail.sender)
                            .font(.caption2)
                            .foregroundColor(UltronTheme.gold)
                    }
                    .padding(10)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
                }
                ForEach(appState.features.events) { ev in
                    VStack(alignment: .leading, spacing: 2) {
                        Text(ev.summary)
                            .font(.caption.bold())
                            .foregroundColor(UltronTheme.crimsonBright)
                        Text("\(ev.start) \(ev.location)")
                            .font(.caption2)
                            .foregroundColor(UltronTheme.textSecondary)
                    }
                    .padding(10)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
                }
            }
        }
    }
}

// MARK: - 11. System Monitor Panel (iPhone 15 + PC Hardware)

private struct MonitorParityPanel: View {
    @EnvironmentObject private var appState: AppState

    var body: some View {
        let local = appState.features.collectLocalIphoneTelemetry(
            batteryPercent: appState.batteryPercent,
            isCharging: appState.isCharging
        )
        return VStack(alignment: .leading, spacing: 12) {
            Text("IPHONE 15 & WINDOWS PC SYSTEM MONITOR")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.goldBright)

            VStack(alignment: .leading, spacing: 6) {
                Text("IPHONE 15 TELEMETRY")
                    .font(.caption.bold().monospaced())
                    .foregroundColor(UltronTheme.crimsonBright)
                Text("iOS \(local.iosVersion) · Thermal: \(local.thermal)")
                    .font(.caption)
                    .foregroundColor(UltronTheme.textPrimary)
                Text(String(format: "Battery: %d%%%@ · Storage Free: %.1f / %.1f GB",
                            appState.batteryPercent,
                            appState.isCharging ? " (Charging)" : "",
                            local.diskFreeGb,
                            local.diskTotalGb))
                    .font(.caption.monospaced())
                    .foregroundColor(UltronTheme.gold)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 12).fill(UltronTheme.panelDark))

            if let pc = appState.features.pcTelemetry {
                VStack(alignment: .leading, spacing: 6) {
                    Text("WINDOWS PC (\(pc.hostname.uppercased()))")
                        .font(.caption.bold().monospaced())
                        .foregroundColor(UltronTheme.goldBright)
                    Text(String(format: "CPU: %.1f%% · RAM: %.1f%% · Disk: %.1f%%", pc.cpuPercent, pc.ramPercent, pc.diskPercent))
                        .font(.caption.monospaced())
                        .foregroundColor(UltronTheme.textPrimary)
                    if !pc.gpuName.isEmpty {
                        Text("GPU: \(pc.gpuName) \(pc.gpuPercent != nil ? "(\(Int(pc.gpuPercent!))%)" : "")")
                            .font(.caption2)
                            .foregroundColor(UltronTheme.textSecondary)
                    }
                    Text("Uptime: \(pc.uptimeHuman)")
                        .font(.caption2.monospaced())
                        .foregroundColor(UltronTheme.gold)
                }
                .padding(12)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(RoundedRectangle(cornerRadius: 12).fill(UltronTheme.panelDark))
            } else {
                Text("PC Telemetry offline (connect Wi-Fi to view live laptop CPU/RAM/GPU).")
                    .font(.caption)
                    .foregroundColor(UltronTheme.textSecondary)
                    .padding(12)
                    .background(RoundedRectangle(cornerRadius: 12).fill(UltronTheme.panelDark))
            }
        }
    }
}

// MARK: - 12. Phase 17 Continuity, Protocols, Autonomous Missions, Clipboard & Study Flashcards

private struct ContinuityMissionsParityPanel: View {
    @EnvironmentObject private var appState: AppState
    @State private var missionGoal: String = ""
    @State private var notice: String = ""
    @State private var revealedCards: Set<String> = []
    @State private var cardQuestion: String = ""
    @State private var cardAnswer: String = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("SMART PROTOCOL MODES · ACTIVE: \(appState.features.activeProtocolName.uppercased())")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.goldBright)

            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 8) {
                ForEach(UltronProtocolItem.defaults) { proto in
                    let active = (appState.settings.activeProtocolId == proto.id)
                    Button {
                        Task {
                            notice = await appState.activateProtocolEverywhere(proto.id)
                        }
                    } label: {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(proto.shortLabel)
                                .font(.system(size: 10.5, weight: .bold, design: .monospaced))
                                .foregroundColor(active ? .black : UltronTheme.crimsonBright)
                            Text(proto.name)
                                .font(.system(size: 12, weight: .bold))
                                .foregroundColor(active ? .black : UltronTheme.textPrimary)
                                .lineLimit(1)
                            Text(proto.tagline)
                                .font(.caption2)
                                .foregroundColor(active ? .black.opacity(0.8) : UltronTheme.textSecondary)
                                .lineLimit(2)
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(10)
                        .background(RoundedRectangle(cornerRadius: 11).fill(active ? UltronTheme.gold : UltronTheme.panelDark))
                        .overlay(RoundedRectangle(cornerRadius: 11).stroke(active ? UltronTheme.goldBright : UltronTheme.glassBorder, lineWidth: 1))
                        .contentShape(RoundedRectangle(cornerRadius: 11))
                    }
                    .buttonStyle(.plain)
                }
            }

            if !notice.isEmpty {
                Text(notice)
                    .font(.caption)
                    .foregroundColor(UltronTheme.goldBright)
                    .padding(9)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 9).fill(UltronTheme.panelDark))
            }

            Divider().overlay(UltronTheme.glassBorder)

            Text("AUTONOMOUS BACKGROUND MISSIONS")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.crimsonBright)

            HStack(spacing: 8) {
                TextField("Dispatch mission to PC + Dynamic Island...", text: $missionGoal)
                    .textFieldStyle(.roundedBorder)
                Button("Go") {
                    let g = missionGoal.trimmingCharacters(in: .whitespacesAndNewlines)
                    missionGoal = ""
                    Task {
                        notice = await appState.startMissionEverywhere(goal: g.isEmpty ? "ULTRON Health Audit" : g)
                    }
                }
                .buttonStyle(.borderedProminent)
                .tint(UltronTheme.crimson)
            }

            HStack(spacing: 8) {
                Button("PC Health Audit") {
                    Task { notice = await appState.startMissionEverywhere(goal: "PC Health & Telemetry Audit", preset: "system_health") }
                }
                .font(.caption.bold())
                .buttonStyle(.borderedProminent)
                .tint(UltronTheme.gold)

                Button("Workspace Sync") {
                    Task { notice = await appState.startMissionEverywhere(goal: "PC <-> iPhone Workspace Sync", preset: "workspace_sync") }
                }
                .font(.caption.bold())
                .buttonStyle(.borderedProminent)
                .tint(UltronTheme.panelDark)
            }

            if let mission = appState.features.activeMission {
                VStack(alignment: .leading, spacing: 5) {
                    HStack {
                        Text(mission.goal)
                            .font(.caption.bold())
                            .foregroundColor(UltronTheme.goldBright)
                        Spacer()
                        Text("\(mission.status.uppercased()) \(mission.progressPercent)%")
                            .font(.caption2.monospaced())
                            .foregroundColor(UltronTheme.crimsonBright)
                    }
                    ProgressView(value: Double(mission.progressPercent), total: 100.0)
                        .tint(UltronTheme.gold)
                    Text(mission.currentStepLabel.isEmpty ? mission.resultSummary : mission.currentStepLabel)
                        .font(.caption2)
                        .foregroundColor(UltronTheme.textSecondary)
                }
                .padding(10)
                .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
            }

            Divider().overlay(UltronTheme.glassBorder)

            Text("UNIVERSAL NEURAL CLIPBOARD")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.goldBright)

            HStack(spacing: 10) {
                Button {
                    Task { notice = await appState.pushIphoneClipboardToPC() }
                } label: {
                    Label("Push iPhone Clip -> PC", systemImage: "arrow.up.doc.fill")
                        .font(.system(size: 12, weight: .semibold))
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 9)
                        .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.gold))
                        .foregroundColor(.black)
                }
                .buttonStyle(.plain)

                Button {
                    Task { notice = await appState.pullPCClipboardToIphone() }
                } label: {
                    Label("Pull PC Clip -> iPhone", systemImage: "arrow.down.doc.fill")
                        .font(.system(size: 12, weight: .semibold))
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 9)
                        .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
                        .overlay(RoundedRectangle(cornerRadius: 10).stroke(UltronTheme.glassBorder, lineWidth: 1))
                        .foregroundColor(UltronTheme.goldBright)
                }
                .buttonStyle(.plain)
            }

            ForEach(appState.features.clipboardItems.prefix(4)) { clip in
                HStack {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("\(clip.source.uppercased()) · \(clip.title)")
                            .font(.caption2.bold().monospaced())
                            .foregroundColor(UltronTheme.gold)
                        Text(clip.text)
                            .font(.caption)
                            .foregroundColor(UltronTheme.textPrimary)
                            .lineLimit(2)
                    }
                    Spacer()
                    Button("Copy") {
                        UIPasteboard.general.string = clip.text
                        appState.playHaptic(.lockOn)
                        notice = "Copied to iPhone clipboard."
                    }
                    .font(.caption2.bold())
                    .foregroundColor(UltronTheme.crimsonBright)
                }
                .padding(9)
                .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
            }

            Divider().overlay(UltronTheme.glassBorder)

            Text("OFFLINE STUDY FLASHCARDS (\(appState.features.flashcards.count))")
                .font(.system(size: 11, weight: .bold, design: .monospaced))
                .foregroundColor(UltronTheme.goldBright)

            HStack(spacing: 6) {
                TextField("Question", text: $cardQuestion)
                    .textFieldStyle(.roundedBorder)
                TextField("Answer", text: $cardAnswer)
                    .textFieldStyle(.roundedBorder)
                Button("+") {
                    appState.features.addFlashcard(question: cardQuestion, answer: cardAnswer)
                    cardQuestion = ""
                    cardAnswer = ""
                }
                .buttonStyle(.borderedProminent)
                .tint(UltronTheme.gold)
            }

            ForEach(appState.features.flashcards) { card in
                let revealed = revealedCards.contains(card.id)
                Button {
                    appState.playHaptic(.neuralPulse)
                    if revealed {
                        revealedCards.remove(card.id)
                    } else {
                        revealedCards.insert(card.id)
                    }
                } label: {
                    VStack(alignment: .leading, spacing: 4) {
                        HStack {
                            Text(card.topic.uppercased())
                                .font(.caption2.bold().monospaced())
                                .foregroundColor(UltronTheme.crimsonBright)
                            Spacer()
                            Text(revealed ? "ANSWER" : "TAP TO FLIP")
                                .font(.caption2.monospaced())
                                .foregroundColor(UltronTheme.gold)
                        }
                        Text(revealed ? card.answer : card.question)
                            .font(.system(size: 12.5, weight: .medium))
                            .foregroundColor(UltronTheme.textPrimary)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .padding(10)
                    .background(RoundedRectangle(cornerRadius: 10).fill(UltronTheme.panelDark))
                    .overlay(RoundedRectangle(cornerRadius: 10).stroke(UltronTheme.glassBorder, lineWidth: 1))
                }
                .buttonStyle(.plain)
            }
        }
    }
}
