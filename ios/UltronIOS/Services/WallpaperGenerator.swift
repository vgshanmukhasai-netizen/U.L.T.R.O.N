import Photos
import UIKit

enum WallpaperGenerator {
    static let canvasSize = CGSize(width: 1179, height: 2556) // Native iPhone 15 Super Retina XDR

    private static let gold = UIColor(red: 1.0, green: 0.72, blue: 0.25, alpha: 1.0)
    private static let goldDim = UIColor(red: 1.0, green: 0.72, blue: 0.25, alpha: 0.35)
    private static let crimson = UIColor(red: 0.88, green: 0.18, blue: 0.24, alpha: 1.0)
    private static let crimsonDim = UIColor(red: 0.88, green: 0.18, blue: 0.24, alpha: 0.55)

    /// Pure #000000 OLED wallpaper framed with top/bottom crimson brackets so the Large Widget blends invisibly.
    static func generateHomeScreenWallpaper() -> UIImage {
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1.0
        format.opaque = true
        let renderer = UIGraphicsImageRenderer(size: canvasSize, format: format)

        return renderer.image { ctx in
            let cg = ctx.cgContext
            UIColor.black.setFill()
            cg.fill(CGRect(origin: .zero, size: canvasSize))

            // Top crimson crown arc (below Dynamic Island)
            let topPath = UIBezierPath()
            topPath.move(to: CGPoint(x: canvasSize.width * 0.26, y: 215))
            topPath.addQuadCurve(
                to: CGPoint(x: canvasSize.width * 0.74, y: 215),
                controlPoint: CGPoint(x: canvasSize.width * 0.5, y: 175)
            )
            crimson.setStroke()
            topPath.lineWidth = 6
            topPath.lineCapStyle = .round
            topPath.stroke()

            // Bottom crimson bracket above home bar
            drawBottomBracket(in: cg, yBase: canvasSize.height - 175)

            // Minimal gold power ring emblem centered in bottom bracket
            let ringRect = CGRect(x: canvasSize.width / 2 - 42, y: canvasSize.height - 208, width: 84, height: 84)
            UIColor.black.setFill()
            UIBezierPath(ovalIn: ringRect).fill()
            goldDim.setStroke()
            let ringPath = UIBezierPath(ovalIn: ringRect)
            ringPath.lineWidth = 3
            ringPath.stroke()
        }
    }

    /// Matching OLED Lock Screen wallpaper with lower-half Gold & Crimson HUD rings below iOS Lock Screen clock & widgets.
    static func generateLockScreenWallpaper() -> UIImage {
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1.0
        format.opaque = true
        let renderer = UIGraphicsImageRenderer(size: canvasSize, format: format)

        return renderer.image { ctx in
            let cg = ctx.cgContext
            UIColor.black.setFill()
            cg.fill(CGRect(origin: .zero, size: canvasSize))

            let center = CGPoint(x: canvasSize.width / 2, y: canvasSize.height * 0.62)

            // Soft radial gold core glow
            let colors = [
                UIColor(red: 1.0, green: 0.72, blue: 0.25, alpha: 0.16).cgColor,
                UIColor(red: 0.88, green: 0.18, blue: 0.24, alpha: 0.06).cgColor,
                UIColor.black.cgColor,
            ] as CFArray
            if let grad = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: colors, locations: [0.0, 0.45, 1.0]) {
                cg.drawRadialGradient(grad, startCenter: center, startRadius: 30, endCenter: center, endRadius: 460, options: [])
            }

            // Outer dashed gold circle
            let dashedRadius: CGFloat = 390
            let dashedCircle = UIBezierPath(
                arcCenter: center,
                radius: dashedRadius,
                startAngle: 0,
                endAngle: .pi * 2,
                clockwise: true
            )
            dashedCircle.lineWidth = 3.5
            dashedCircle.setLineDash([18, 22], count: 2, phase: 0)
            goldDim.setStroke()
            dashedCircle.stroke()

            // Top crimson cardinal halo arc on dial
            let haloArc = UIBezierPath(
                arcCenter: center,
                radius: 405,
                startAngle: -.pi * 0.72,
                endAngle: -.pi * 0.28,
                clockwise: true
            )
            haloArc.lineWidth = 8
            haloArc.lineCapStyle = .round
            crimson.setStroke()
            haloArc.stroke()

            // Solid orbital gold rings
            for r in [CGFloat(340), CGFloat(245)] {
                let ring = UIBezierPath(arcCenter: center, radius: r, startAngle: 0, endAngle: .pi * 2, clockwise: true)
                ring.lineWidth = 2.5
                gold.withAlphaComponent(0.50).setStroke()
                ring.stroke()
            }

            // 60 tick marks inside inner ring
            for tick in 0..<60 {
                let angle = (CGFloat(tick) * 6.0 - 90.0) * .pi / 180.0
                let isMajor = (tick % 5 == 0)
                let outerR: CGFloat = 232
                let innerR: CGFloat = isMajor ? 210 : 220
                let p = UIBezierPath()
                p.move(to: CGPoint(x: center.x + cos(angle) * innerR, y: center.y + sin(angle) * innerR))
                p.addLine(to: CGPoint(x: center.x + cos(angle) * outerR, y: center.y + sin(angle) * outerR))
                p.lineWidth = isMajor ? 3.5 : 2.0
                gold.withAlphaComponent(isMajor ? 0.85 : 0.38).setStroke()
                p.stroke()
            }

            // Centered U.L.T.R.O.N monogram inside dial
            let titleAttr: [NSAttributedString.Key: Any] = [
                .font: UIFont.monospacedSystemFont(ofSize: 32, weight: .bold),
                .foregroundColor: gold,
                .kern: 12,
            ]
            let title = NSAttributedString(string: "U.L.T.R.O.N", attributes: titleAttr)
            let titleSize = title.size()
            title.draw(at: CGPoint(x: center.x - titleSize.width / 2, y: center.y - titleSize.height / 2))

            let subAttr: [NSAttributedString.Key: Any] = [
                .font: UIFont.monospacedSystemFont(ofSize: 18, weight: .semibold),
                .foregroundColor: crimson,
                .kern: 4,
            ]
            let sub = NSAttributedString(string: "NEURAL HUD", attributes: subAttr)
            let subSize = sub.size()
            sub.draw(at: CGPoint(x: center.x - subSize.width / 2, y: center.y + 34))

            drawBottomBracket(in: cg, yBase: canvasSize.height - 175)
        }
    }

    private static func drawBottomBracket(in cg: CGContext, yBase: CGFloat) {
        let p = UIBezierPath()
        let xLeft = canvasSize.width * 0.16
        let xRight = canvasSize.width * 0.84
        p.move(to: CGPoint(x: xLeft, y: yBase - 42))
        p.addLine(to: CGPoint(x: canvasSize.width * 0.28, y: yBase))
        p.addLine(to: CGPoint(x: canvasSize.width * 0.72, y: yBase))
        p.addLine(to: CGPoint(x: xRight, y: yBase - 42))
        crimsonDim.setStroke()
        p.lineWidth = 4
        p.lineCapStyle = .round
        p.lineJoinStyle = .round
        p.stroke()
    }

    static func saveImageToPhotos(_ image: UIImage) async -> (Bool, String) {
        let status = await PHPhotoLibrary.requestAuthorization(for: .addOnly)
        guard status == .authorized || status == .limited else {
            return (false, "Allow Photos (Add Photos Only) access in iPhone Settings -> U.L.T.R.O.N to save wallpapers.")
        }

        return await withCheckedContinuation { cont in
            PHPhotoLibrary.shared().performChanges {
                PHAssetChangeRequest.creationRequestForAsset(from: image)
            } completionHandler: { success, error in
                if success {
                    cont.resume(returning: (true, "Saved to Photos! Open Photos -> Share -> Use as Wallpaper."))
                } else {
                    cont.resume(returning: (false, error?.localizedDescription ?? "Could not save wallpaper to Photos."))
                }
            }
        }
    }
}
