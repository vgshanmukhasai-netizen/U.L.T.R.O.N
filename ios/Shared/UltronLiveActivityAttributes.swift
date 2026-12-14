import ActivityKit
import Foundation

@available(iOS 16.2, *)
struct UltronLiveActivityAttributes: ActivityAttributes {
    struct ContentState: Codable, Hashable {
        var status: String
        var routeLabel: String
        var pcOnline: Bool
        var batteryPercent: Int
        var unreadEmails: Int
        var missionTitle: String = ""
        var missionProgress: Int = 0
    }

    var operatorName: String
}
