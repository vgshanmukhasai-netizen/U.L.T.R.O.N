import Foundation
import UIKit

@MainActor
final class ScreenStreamManager: ObservableObject {
    @Published var isMirroring: Bool = false
    @Published var framesSent: Int = 0
    @Published var lastFrameTimestamp: Date? = nil
    @Published var lastError: String = ""
    @Published var mirrorFps: Double = 2.0

    private var mirrorTask: Task<Void, Never>?

    func captureKeyWindowJPEG(maxWidth: CGFloat = 480, quality: CGFloat = 0.45) -> (base64: String, width: Int, height: Int)? {
        let windows = UIApplication.shared.connectedScenes
            .compactMap { $0 as? UIWindowScene }
            .flatMap { $0.windows }
        guard let window = windows.first(where: { $0.isKeyWindow }) ?? windows.first else {
            return nil
        }

        let bounds = window.bounds
        guard bounds.width > 10, bounds.height > 10 else {
            return nil
        }

        let scaleFactor = min(1.0, maxWidth / bounds.width)
        let targetSize = CGSize(
            width: max(120, (bounds.width * scaleFactor).rounded()),
            height: max(120, (bounds.height * scaleFactor).rounded())
        )

        let format = UIGraphicsImageRendererFormat.default()
        format.scale = 1.0
        format.opaque = true
        let renderer = UIGraphicsImageRenderer(size: targetSize, format: format)
        let rendered = renderer.image { _ in
            window.drawHierarchy(in: CGRect(origin: .zero, size: targetSize), afterScreenUpdates: false)
        }

        guard let jpegData = rendered.jpegData(compressionQuality: max(0.2, min(0.9, quality))) else {
            return nil
        }
        return (
            jpegData.base64EncodedString(),
            Int(targetSize.width),
            Int(targetSize.height)
        )
    }

    func start(
        fps: Double = 2.0,
        onFrame: @escaping @MainActor (String, Int, Int) async -> Void
    ) {
        stop()
        let clampedFps = max(1.0, min(4.0, fps))
        self.mirrorFps = clampedFps
        self.isMirroring = true
        self.lastError = ""

        let intervalNs = UInt64((1_000_000_000.0 / clampedFps).rounded())
        self.mirrorTask = Task { @MainActor [weak self] in
            guard let self else { return }
            while !Task.isCancelled && self.isMirroring {
                if let snap = self.captureKeyWindowJPEG() {
                    self.framesSent += 1
                    self.lastFrameTimestamp = Date()
                    await onFrame(snap.base64, snap.width, snap.height)
                }
                try? await Task.sleep(nanoseconds: intervalNs)
            }
        }
    }

    func stop() {
        mirrorTask?.cancel()
        mirrorTask = nil
        isMirroring = false
    }
}
