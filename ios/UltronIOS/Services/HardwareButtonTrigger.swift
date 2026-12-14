import AVFoundation
import Foundation

@MainActor
final class HardwareButtonTrigger: ObservableObject {
    @Published var isArmed: Bool = false

    private var volumeObservation: NSKeyValueObservation?
    private var lastTriggerAt: Date = .distantPast
    private var onPressed: (@MainActor () -> Void)?

    func start(onPressed: @escaping @MainActor () -> Void) {
        self.onPressed = onPressed
        guard volumeObservation == nil else {
            isArmed = true
            return
        }

        do {
            let session = AVAudioSession.sharedInstance()
            try session.setActive(true, options: [])
            volumeObservation = session.observe(\.outputVolume, options: [.old, .new]) { [weak self] _, change in
                let oldVal = change.oldValue
                let newVal = change.newValue
                guard let oldVal, let newVal, abs(oldVal - newVal) > 0.001 else { return }
                Task { @MainActor [weak self] in
                    guard let self, self.isArmed else { return }
                    let now = Date()
                    guard now.timeIntervalSince(self.lastTriggerAt) >= 1.5 else { return }
                    self.lastTriggerAt = now
                    self.onPressed?()
                }
            }
            isArmed = true
        } catch {
            isArmed = false
        }
    }

    func stop() {
        isArmed = false
        volumeObservation?.invalidate()
        volumeObservation = nil
        onPressed = nil
    }
}
