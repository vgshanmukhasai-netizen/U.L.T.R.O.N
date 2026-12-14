import CoreHaptics
import Foundation
import UIKit

enum NeuralHapticPattern {
    case lockOn
    case neuralPulse
    case protocolShift
    case alert
}

@MainActor
final class NeuralHapticsEngine {
    private var engine: CHHapticEngine?

    init() {
        prepareEngine()
    }

    private func prepareEngine() {
        guard CHHapticEngine.capabilitiesForHardware().supportsHaptics else { return }
        do {
            let eng = try CHHapticEngine()
            eng.isAutoShutdownEnabled = true
            try eng.start()
            self.engine = eng
        } catch {
            self.engine = nil
        }
    }

    func play(_ pattern: NeuralHapticPattern) {
        if let engine, CHHapticEngine.capabilitiesForHardware().supportsHaptics {
            do {
                try engine.start()
                let events = hapticEvents(for: pattern)
                let pat = try CHHapticPattern(events: events, parameters: [])
                let player = try engine.makePlayer(with: pat)
                try player.start(atTime: 0)
                return
            } catch {
                // Fall back to UIKit feedback below
            }
        }

        switch pattern {
        case .lockOn:
            UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        case .neuralPulse:
            UIImpactFeedbackGenerator(style: .light).impactOccurred()
        case .protocolShift:
            UINotificationFeedbackGenerator().notificationOccurred(.success)
        case .alert:
            UINotificationFeedbackGenerator().notificationOccurred(.warning)
        }
    }

    private func hapticEvents(for pattern: NeuralHapticPattern) -> [CHHapticEvent] {
        switch pattern {
        case .lockOn:
            return [
                CHHapticEvent(
                    eventType: .hapticTransient,
                    parameters: [
                        CHHapticEventParameter(parameterID: .hapticIntensity, value: 0.72),
                        CHHapticEventParameter(parameterID: .hapticSharpness, value: 0.85),
                    ],
                    relativeTime: 0.0
                )
            ]
        case .neuralPulse:
            return [
                CHHapticEvent(
                    eventType: .hapticTransient,
                    parameters: [
                        CHHapticEventParameter(parameterID: .hapticIntensity, value: 0.45),
                        CHHapticEventParameter(parameterID: .hapticSharpness, value: 0.55),
                    ],
                    relativeTime: 0.0
                ),
                CHHapticEvent(
                    eventType: .hapticTransient,
                    parameters: [
                        CHHapticEventParameter(parameterID: .hapticIntensity, value: 0.65),
                        CHHapticEventParameter(parameterID: .hapticSharpness, value: 0.70),
                    ],
                    relativeTime: 0.08
                ),
            ]
        case .protocolShift:
            return [
                CHHapticEvent(
                    eventType: .hapticContinuous,
                    parameters: [
                        CHHapticEventParameter(parameterID: .hapticIntensity, value: 0.55),
                        CHHapticEventParameter(parameterID: .hapticSharpness, value: 0.40),
                    ],
                    relativeTime: 0.0,
                    duration: 0.14
                ),
                CHHapticEvent(
                    eventType: .hapticTransient,
                    parameters: [
                        CHHapticEventParameter(parameterID: .hapticIntensity, value: 0.90),
                        CHHapticEventParameter(parameterID: .hapticSharpness, value: 0.90),
                    ],
                    relativeTime: 0.16
                ),
            ]
        case .alert:
            return [
                CHHapticEvent(
                    eventType: .hapticTransient,
                    parameters: [
                        CHHapticEventParameter(parameterID: .hapticIntensity, value: 0.95),
                        CHHapticEventParameter(parameterID: .hapticSharpness, value: 0.95),
                    ],
                    relativeTime: 0.0
                ),
                CHHapticEvent(
                    eventType: .hapticTransient,
                    parameters: [
                        CHHapticEventParameter(parameterID: .hapticIntensity, value: 0.95),
                        CHHapticEventParameter(parameterID: .hapticSharpness, value: 0.95),
                    ],
                    relativeTime: 0.12
                ),
            ]
        }
    }
}
