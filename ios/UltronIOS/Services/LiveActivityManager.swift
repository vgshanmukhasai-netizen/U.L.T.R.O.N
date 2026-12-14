import ActivityKit
import Foundation

@MainActor
final class LiveActivityManager {
    func startOrUpdate(
        operatorName: String,
        status: String,
        routeLabel: String,
        pcOnline: Bool,
        batteryPercent: Int,
        unreadEmails: Int,
        missionTitle: String = "",
        missionProgress: Int = 0
    ) {
        if #available(iOS 16.2, *) {
            guard ActivityAuthorizationInfo().areActivitiesEnabled else { return }

            let state = UltronLiveActivityAttributes.ContentState(
                status: status,
                routeLabel: routeLabel,
                pcOnline: pcOnline,
                batteryPercent: batteryPercent,
                unreadEmails: unreadEmails,
                missionTitle: missionTitle,
                missionProgress: missionProgress
            )
            let content = ActivityContent(state: state, staleDate: nil)

            if let current = Activity<UltronLiveActivityAttributes>.activities.first {
                Task {
                    await current.update(content)
                }
            } else {
                let attrs = UltronLiveActivityAttributes(operatorName: operatorName)
                do {
                    _ = try Activity<UltronLiveActivityAttributes>.request(
                        attributes: attrs,
                        content: content,
                        pushType: nil
                    )
                } catch {
                    // Live Activity unavailable in current system state
                }
            }
        }
    }

    func stop() {
        if #available(iOS 16.2, *) {
            Task {
                for activity in Activity<UltronLiveActivityAttributes>.activities {
                    await activity.end(nil, dismissalPolicy: .immediate)
                }
            }
        }
    }
}
