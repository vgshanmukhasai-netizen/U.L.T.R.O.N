import Foundation

enum UltronBroadcastConfig {
    static let appGroupId = "group.com.shannu.ultron"
    static let broadcastBundleId = "com.shannu.ultron.broadcast"

    private static let keyBaseUrl = "ultron_shared_pc_base_url"
    private static let keyRemoteUrl = "ultron_shared_pc_remote_url"
    private static let keyToken = "ultron_shared_pc_token"

    static func save(pcBaseUrl: String, pcRemoteUrl: String, pcToken: String) {
        let base = pcBaseUrl.trimmingCharacters(in: .whitespacesAndNewlines)
        let remote = pcRemoteUrl.trimmingCharacters(in: .whitespacesAndNewlines)
        let token = pcToken.trimmingCharacters(in: .whitespacesAndNewlines)

        if let shared = UserDefaults(suiteName: appGroupId) {
            shared.set(base, forKey: keyBaseUrl)
            shared.set(remote, forKey: keyRemoteUrl)
            shared.set(token, forKey: keyToken)
            shared.synchronize()
        }
        UserDefaults.standard.set(base, forKey: keyBaseUrl)
        UserDefaults.standard.set(remote, forKey: keyRemoteUrl)
        UserDefaults.standard.set(token, forKey: keyToken)
    }

    static func load() -> (pcBaseUrl: String, pcRemoteUrl: String, pcToken: String) {
        let shared = UserDefaults(suiteName: appGroupId)
        let base = (shared?.string(forKey: keyBaseUrl) ?? UserDefaults.standard.string(forKey: keyBaseUrl) ?? "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        let remote = (shared?.string(forKey: keyRemoteUrl) ?? UserDefaults.standard.string(forKey: keyRemoteUrl) ?? "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        let token = (shared?.string(forKey: keyToken) ?? UserDefaults.standard.string(forKey: keyToken) ?? "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        return (base, remote, token)
    }
}
