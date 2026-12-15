import CoreImage
import CoreMedia
import Darwin
import Foundation
import ImageIO
import ReplayKit

final class SampleHandler: RPBroadcastSampleHandler, @unchecked Sendable {
    private let stateLock = NSLock()
    private let ciContext = CIContext(options: [.useSoftwareRenderer: false])
    private let rgbColorSpace = CGColorSpaceCreateDeviceRGB()

    private lazy var uploadSession: URLSession = {
        let cfg = URLSessionConfiguration.ephemeral
        cfg.timeoutIntervalForRequest = 3.0
        cfg.timeoutIntervalForResource = 5.0
        return URLSession(configuration: cfg)
    }()

    private var candidateUrls: [String] = []
    private var activeUrlIndex: Int = 0
    private var authToken: String = ""
    private var lastFrameSentAt: TimeInterval = 0
    private var isUploading: Bool = false

    private static let minFrameInterval: TimeInterval = 0.30
    private static let maxDimension: CGFloat = 540.0
    private static let jpegQuality: CGFloat = 0.48

    override func broadcastStarted(withSetupInfo setupInfo: [String: NSObject]?) {
        let saved = UltronBroadcastConfig.load()
        var urls: [String] = []

        func appendNormalized(_ raw: String?) {
            let trimmed = (raw ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            guard !trimmed.isEmpty else { return }
            var norm = trimmed.hasPrefix("http://") || trimmed.hasPrefix("https://") ? trimmed : "http://\(trimmed)"
            if norm.hasSuffix("/") {
                norm.removeLast()
            }
            if !urls.contains(norm) {
                urls.append(norm)
            }
        }

        appendNormalized(setupInfo?["pcBaseUrl"] as? String)
        appendNormalized(setupInfo?["pcRemoteUrl"] as? String)
        appendNormalized(saved.pcBaseUrl)
        appendNormalized(saved.pcRemoteUrl)

        if urls.isEmpty, let discovered = discoverPcOnLanSync(timeoutSeconds: 1.2) {
            appendNormalized(discovered)
        }

        let setupToken = (setupInfo?["pcToken"] as? String ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let resolvedToken = setupToken.isEmpty ? saved.pcToken : setupToken

        stateLock.lock()
        self.candidateUrls = urls
        self.activeUrlIndex = 0
        self.authToken = resolvedToken
        self.lastFrameSentAt = 0
        self.isUploading = false
        stateLock.unlock()

        postSessionState(active: true)
    }

    override func broadcastPaused() {
        postSessionState(active: false)
    }

    override func broadcastResumed() {
        postSessionState(active: true)
    }

    override func broadcastFinished() {
        postSessionState(active: false)
    }

    override func processSampleBuffer(_ sampleBuffer: CMSampleBuffer, with sampleBufferType: RPSampleBufferType) {
        guard sampleBufferType == .video else { return }

        let now = CFAbsoluteTimeGetCurrent()
        stateLock.lock()
        let hasTarget = !candidateUrls.isEmpty
        let busy = isUploading || (now - lastFrameSentAt) < Self.minFrameInterval
        if !hasTarget || busy {
            stateLock.unlock()
            return
        }
        isUploading = true
        lastFrameSentAt = now
        let urlsSnapshot = candidateUrls
        let startIndex = activeUrlIndex
        let tokenSnapshot = authToken
        stateLock.unlock()

        var encodedPayload: (base64: String, width: Int, height: Int)? = nil
        autoreleasepool {
            guard let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }
            var ciImg = CIImage(cvPixelBuffer: pixelBuffer)

            if let orientNum = CMGetAttachment(
                sampleBuffer,
                key: RPVideoSampleOrientationKey as CFString,
                attachmentModeOut: nil
            ) as? NSNumber,
               let orient = CGImagePropertyOrientation(rawValue: orientNum.uint32Value) {
                ciImg = ciImg.oriented(orient)
            }

            let extent = ciImg.extent
            let maxSide = max(extent.width, extent.height)
            guard maxSide > 16 else { return }

            if maxSide > Self.maxDimension {
                let scale = Self.maxDimension / maxSide
                ciImg = ciImg.transformed(by: CGAffineTransform(scaleX: scale, y: scale))
            }

            let normExtent = ciImg.extent
            if normExtent.origin.x != 0 || normExtent.origin.y != 0 {
                ciImg = ciImg.transformed(by: CGAffineTransform(translationX: -normExtent.origin.x, y: -normExtent.origin.y))
            }

            let finalExtent = ciImg.extent
            let opts: [CIImageRepresentationOption: Any] = [
                CIImageRepresentationOption(rawValue: kCGImageDestinationLossyCompressionQuality as String): Self.jpegQuality
            ]
            guard let jpegData = ciContext.jpegRepresentation(
                of: ciImg,
                colorSpace: rgbColorSpace,
                options: opts
            ) else {
                return
            }

            encodedPayload = (
                jpegData.base64EncodedString(),
                max(1, Int(finalExtent.width.rounded())),
                max(1, Int(finalExtent.height.rounded()))
            )
        }

        guard let payload = encodedPayload else {
            stateLock.lock()
            isUploading = false
            stateLock.unlock()
            return
        }

        uploadFrameWithFailover(
            payload: payload,
            urls: urlsSnapshot,
            index: 0,
            startOffset: startIndex,
            token: tokenSnapshot
        )
    }

    private func uploadFrameWithFailover(
        payload: (base64: String, width: Int, height: Int),
        urls: [String],
        index: Int,
        startOffset: Int,
        token: String
    ) {
        guard index < urls.count else {
            stateLock.lock()
            self.isUploading = false
            stateLock.unlock()
            return
        }

        let targetIdx = (startOffset + index) % urls.count
        let base = urls[targetIdx]
        guard let url = URL(string: "\(base)/api/remotedesk/iphone-frame") else {
            uploadFrameWithFailover(payload: payload, urls: urls, index: index + 1, startOffset: startOffset, token: token)
            return
        }

        let bodyObj: [String: Any] = [
            "image_b64": payload.base64,
            "width": payload.width,
            "height": payload.height,
            "source": "iphone_broadcast",
        ]
        guard let bodyData = try? JSONSerialization.data(withJSONObject: bodyObj) else {
            stateLock.lock()
            self.isUploading = false
            stateLock.unlock()
            return
        }

        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !token.isEmpty {
            req.setValue(token, forHTTPHeaderField: "X-ULTRON-Token")
        }
        req.httpBody = bodyData

        let task = uploadSession.dataTask(with: req) { [weak self] _, resp, err in
            guard let self else { return }
            if err == nil, let http = resp as? HTTPURLResponse, http.statusCode == 200 {
                self.stateLock.lock()
                self.activeUrlIndex = targetIdx
                self.isUploading = false
                self.stateLock.unlock()
                return
            }
            self.uploadFrameWithFailover(
                payload: payload,
                urls: urls,
                index: index + 1,
                startOffset: startOffset,
                token: token
            )
        }
        task.resume()
    }

    private func postSessionState(active: Bool) {
        stateLock.lock()
        let urls = candidateUrls
        let idx = activeUrlIndex
        let token = authToken
        stateLock.unlock()
        guard !urls.isEmpty else { return }

        let base = urls[idx % urls.count]
        guard let url = URL(string: "\(base)/api/remotedesk/session"),
              let bodyData = try? JSONSerialization.data(withJSONObject: ["iphone_mirror_active": active]) else {
            return
        }

        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !token.isEmpty {
            req.setValue(token, forHTTPHeaderField: "X-ULTRON-Token")
        }
        req.httpBody = bodyData
        uploadSession.dataTask(with: req).resume()
    }

    private func discoverPcOnLanSync(timeoutSeconds: Double) -> String? {
        let sock = Darwin.socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)
        guard sock >= 0 else { return nil }
        defer { Darwin.close(sock) }

        var yes: Int32 = 1
        Darwin.setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, socklen_t(MemoryLayout<Int32>.size))

        var tv = timeval(
            tv_sec: Int(timeoutSeconds),
            tv_usec: __darwin_suseconds_t((timeoutSeconds - floor(timeoutSeconds)) * 1_000_000)
        )
        Darwin.setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))

        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = UInt16(8766).bigEndian
        addr.sin_addr = in_addr(s_addr: INADDR_BROADCAST)

        let probe = Array("ULTRON_DISCOVER_V1".utf8)
        let sent = probe.withUnsafeBytes { rawBuf in
            withUnsafePointer(to: &addr) { ptr in
                ptr.withMemoryRebound(to: sockaddr.self, capacity: 1) { saPtr in
                    Darwin.sendto(sock, rawBuf.baseAddress, probe.count, 0, saPtr, socklen_t(MemoryLayout<sockaddr_in>.size))
                }
            }
        }
        guard sent > 0 else { return nil }

        var buffer = [UInt8](repeating: 0, count: 1024)
        var fromAddr = sockaddr_storage()
        var fromLen = socklen_t(MemoryLayout<sockaddr_storage>.size)
        let count = withUnsafeMutablePointer(to: &fromAddr) { ptr in
            ptr.withMemoryRebound(to: sockaddr.self, capacity: 1) { saPtr in
                Darwin.recvfrom(sock, &buffer, buffer.count, 0, saPtr, &fromLen)
            }
        }
        guard count > 0 else { return nil }

        let data = Data(buffer.prefix(Int(count)))
        if let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let ip = json["ip"] as? String, !ip.isEmpty {
            let port = (json["port"] as? Int) ?? 8765
            return "http://\(ip):\(port)"
        }
        return nil
    }
}
