import AVFoundation
import SwiftUI
import UIKit

struct CameraARBackdropView: View {
    let isActive: Bool
    @State private var authorized: Bool = (AVCaptureDevice.authorizationStatus(for: .video) == .authorized)

    var body: some View {
        Group {
            if authorized {
                CameraPreviewRepresentable(isActive: isActive)
            } else {
                ZStack {
                    Color.black
                    VStack(spacing: 8) {
                        Image(systemName: "camera.viewfinder")
                            .font(.system(size: 28))
                            .foregroundColor(UltronTheme.goldBright)
                        Text("Allow Camera permission in iPhone Settings -> U.L.T.R.O.N for AR See-Through HUD.")
                            .font(.system(size: 11.5))
                            .foregroundColor(UltronTheme.textSecondary)
                            .multilineTextAlignment(.center)
                            .padding(.horizontal, 36)
                    }
                }
                .onAppear {
                    let status = AVCaptureDevice.authorizationStatus(for: .video)
                    if status == .notDetermined {
                        AVCaptureDevice.requestAccess(for: .video) { granted in
                            DispatchQueue.main.async {
                                authorized = granted
                            }
                        }
                    } else {
                        authorized = (status == .authorized)
                    }
                }
            }
        }
    }
}

private struct CameraPreviewRepresentable: UIViewRepresentable {
    let isActive: Bool

    func makeUIView(context: Context) -> CameraPreviewUIView {
        let view = CameraPreviewUIView()
        view.setRunning(isActive)
        return view
    }

    func updateUIView(_ uiView: CameraPreviewUIView, context: Context) {
        uiView.setRunning(isActive)
    }

    static func dismantleUIView(_ uiView: CameraPreviewUIView, coordinator: ()) {
        uiView.setRunning(false)
    }
}

private final class CameraPreviewUIView: UIView {
    private let session = AVCaptureSession()
    private let queue = DispatchQueue(label: "com.shannu.ultron.camera.ar")
    private var configured = false

    override class var layerClass: AnyClass {
        AVCaptureVideoPreviewLayer.self
    }

    private var previewLayer: AVCaptureVideoPreviewLayer {
        layer as! AVCaptureVideoPreviewLayer
    }

    override init(frame: CGRect) {
        super.init(frame: frame)
        backgroundColor = .black
        previewLayer.videoGravity = .resizeAspectFill
        previewLayer.session = session
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) not supported")
    }

    func setRunning(_ shouldRun: Bool) {
        queue.async { [weak self] in
            guard let self else { return }
            if shouldRun {
                if !self.configured {
                    self.configureSession()
                }
                if self.configured && !self.session.isRunning {
                    self.session.startRunning()
                }
            } else if self.session.isRunning {
                self.session.stopRunning()
            }
        }
    }

    private func configureSession() {
        session.beginConfiguration()
        session.sessionPreset = .high
        defer { session.commitConfiguration() }

        guard let device = AVCaptureDevice.default(.builtInWideAngleCamera, for: .video, position: .back),
              let input = try? AVCaptureDeviceInput(device: device),
              session.canAddInput(input) else {
            return
        }
        session.addInput(input)
        configured = true
    }
}
