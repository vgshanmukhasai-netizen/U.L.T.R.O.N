import Foundation
import UIKit

enum BackdropStorage {
    private static var fileUrl: URL? {
        FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first?
            .appendingPathComponent("ultron_backdrop.jpg")
    }

    static func load() -> UIImage? {
        guard let url = fileUrl, let data = try? Data(contentsOf: url) else {
            return nil
        }
        return UIImage(data: data)
    }

    static func save(data: Data) -> UIImage? {
        guard let img = UIImage(data: data),
              let jpeg = img.jpegData(compressionQuality: 0.88),
              let url = fileUrl else {
            return nil
        }
        try? jpeg.write(to: url, options: .atomic)
        return img
    }

    static func clear() {
        guard let url = fileUrl else { return }
        try? FileManager.default.removeItem(at: url)
    }
}
