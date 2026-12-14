import AudioToolbox
import CoreLocation
import Foundation
import UIKit

@MainActor
final class DeviceTrackerManager: NSObject, ObservableObject, CLLocationManagerDelegate {
    @Published var laptopDevice: TrackedDeviceInfo?
    @Published var phoneDevice: TrackedDeviceInfo?
    @Published var distanceMeters: Double?
    @Published var lastSyncAt: Date?
    @Published var isSyncing: Bool = false
    @Published var liveTrackingActive: Bool = false
    @Published var statusText: String = "Direct Link standby"
    @Published var authorizationStatus: CLAuthorizationStatus

    private let locationManager = CLLocationManager()
    private let geocoder = CLGeocoder()
    private var lastCoordinates: CLLocation?
    private var lastAddress: String = ""
    private var locationContinuation: CheckedContinuation<CLLocation?, Never>?
    private var liveLocationHandler: ((CLLocation, String) -> Void)?

    private let cacheKeyLaptop = "ultron_cached_laptop_device"
    private let cacheKeyPhone = "ultron_cached_phone_device"
    private static let isoFormatter = ISO8601DateFormatter()

    override init() {
        self.authorizationStatus = locationManager.authorizationStatus
        super.init()
        locationManager.delegate = self
        locationManager.desiredAccuracy = kCLLocationAccuracyHundredMeters
        locationManager.distanceFilter = 50
        loadCachedDevices()
    }

    var deviceId: String {
        let suffix = UIDevice.current.identifierForVendor?.uuidString.prefix(6).lowercased() ?? "shannu"
        return "iphone-15-\(suffix)"
    }

    var deviceDisplayName: String {
        let n = UIDevice.current.name.trimmingCharacters(in: .whitespacesAndNewlines)
        return n.isEmpty ? "Shannu's iPhone 15" : n
    }

    private func loadCachedDevices() {
        let dec = JSONDecoder()
        if let raw = UserDefaults.standard.data(forKey: cacheKeyLaptop),
           let decoded = try? dec.decode(TrackedDeviceInfo.self, from: raw) {
            laptopDevice = decoded
        }
        if let raw = UserDefaults.standard.data(forKey: cacheKeyPhone),
           let decoded = try? dec.decode(TrackedDeviceInfo.self, from: raw) {
            phoneDevice = decoded
        }
        recomputeDistance()
    }

    private func saveCachedDevices() {
        let enc = JSONEncoder()
        if let laptopDevice, let d = try? enc.encode(laptopDevice) {
            UserDefaults.standard.set(d, forKey: cacheKeyLaptop)
        }
        if let phoneDevice, let d = try? enc.encode(phoneDevice) {
            UserDefaults.standard.set(d, forKey: cacheKeyPhone)
        }
    }

    private func recomputeDistance() {
        guard let lat1 = laptopDevice?.lat, let lon1 = laptopDevice?.lon,
              let lat2 = phoneDevice?.lat, let lon2 = phoneDevice?.lon else {
            return
        }
        let a = CLLocation(latitude: lat1, longitude: lon1)
        let b = CLLocation(latitude: lat2, longitude: lon2)
        distanceMeters = a.distance(from: b)
    }

    func requestLocationPermissionIfNeeded() {
        let status = locationManager.authorizationStatus
        authorizationStatus = status
        if status == .notDetermined {
            locationManager.requestWhenInUseAuthorization()
        }
    }

    private func fetchOneShotLocation() async -> CLLocation? {
        let status = locationManager.authorizationStatus
        if status == .notDetermined {
            locationManager.requestWhenInUseAuthorization()
            try? await Task.sleep(nanoseconds: 1_200_000_000)
        }
        let updated = locationManager.authorizationStatus
        guard updated == .authorizedWhenInUse || updated == .authorizedAlways else {
            return locationManager.location ?? lastCoordinates
        }
        if let cached = locationManager.location, abs(cached.timestamp.timeIntervalSinceNow) < 45 {
            return cached
        }

        return await withCheckedContinuation { cont in
            self.locationContinuation?.resume(returning: self.lastCoordinates)
            self.locationContinuation = cont
            self.locationManager.requestLocation()

            Task { @MainActor [weak self] in
                try? await Task.sleep(nanoseconds: 3_500_000_000)
                guard let self, let pending = self.locationContinuation else { return }
                self.locationContinuation = nil
                pending.resume(returning: self.locationManager.location ?? self.lastCoordinates)
            }
        }
    }

    private func reverseGeocodeIfNeeded(_ loc: CLLocation?) async -> String {
        guard let loc else { return lastAddress }
        if !lastAddress.isEmpty, let prev = lastCoordinates, prev.distance(from: loc) < 100 {
            return lastAddress
        }
        lastCoordinates = loc
        do {
            let placemarks = try await geocoder.reverseGeocodeLocation(loc)
            if let p = placemarks.first {
                let parts = [p.name, p.subLocality, p.locality, p.administrativeArea]
                    .compactMap { $0?.trimmingCharacters(in: .whitespacesAndNewlines) }
                    .filter { !$0.isEmpty }
                if !parts.isEmpty {
                    lastAddress = Array(parts.prefix(3)).joined(separator: ", ")
                    return lastAddress
                }
            }
        } catch {
            // Best-effort geocode
        }
        lastAddress = String(format: "%.4f, %.4f", loc.coordinate.latitude, loc.coordinate.longitude)
        return lastAddress
    }

    func syncNow(
        client: UltronClient,
        settings: UltronSettingsStore,
        batteryPercent: Int,
        isCharging: Bool,
        onRingRequested: ((String) async -> Void)? = nil
    ) async {
        guard !isSyncing else { return }
        isSyncing = true
        defer { isSyncing = false }

        let loc = await fetchOneShotLocation()
        let addr = await reverseGeocodeIfNeeded(loc)
        let lat = loc?.coordinate.latitude
        let lon = loc?.coordinate.longitude
        let acc = loc?.horizontalAccuracy

        // Always update local iPhone snapshot even if PC is offline on 5G
        phoneDevice = TrackedDeviceInfo(
            device_id: deviceId,
            name: deviceDisplayName,
            platform: "ios",
            lat: lat ?? phoneDevice?.lat,
            lon: lon ?? phoneDevice?.lon,
            accuracy_m: acc ?? phoneDevice?.accuracy_m,
            address: addr.isEmpty ? (phoneDevice?.address ?? "iPhone GPS ready") : addr,
            location_source: lat != nil ? "CoreLocation GPS" : "local",
            battery_percent: batteryPercent,
            is_charging: isCharging,
            network_name: "Wi-Fi / Cellular",
            local_ip: phoneDevice?.local_ip,
            status: "online",
            last_seen: Self.isoFormatter.string(from: Date())
        )

        if let snap = await client.checkInDevice(
            settings: settings,
            deviceId: deviceId,
            name: deviceDisplayName,
            lat: lat,
            lon: lon,
            accuracyM: acc,
            address: addr,
            batteryPercent: batteryPercent,
            isCharging: isCharging
        ) {
            if let laptop = snap.laptop {
                laptopDevice = laptop
            }
            if let remoteMobile = snap.primary_mobile {
                phoneDevice = remoteMobile
            }
            distanceMeters = snap.distance_meters
            lastSyncAt = Date()
            statusText = laptopDevice != nil
                ? "Synced with \(laptopDevice!.name)"
                : "iPhone location updated"
            saveCachedDevices()

            if let pending = snap.pending_commands {
                for cmd in pending where cmd.action == "ring" {
                    await client.ackDeviceCommand(commandId: cmd.id, settings: settings)
                    AudioServicesPlaySystemSound(1005)
                    if let onRingRequested {
                        await onRingRequested(cmd.message)
                    }
                }
            }
            return
        }

        recomputeDistance()
        saveCachedDevices()
        statusText = laptopDevice != nil
            ? "Offline/5G — showing cached laptop location"
            : "Local iPhone GPS updated (pair PC in Settings to sync laptop)"
    }

    func formattedDistanceText() -> String {
        guard let d = distanceMeters else { return "Distance pending" }
        if d < 1000 {
            return "\(Int(round(d))) meters apart"
        }
        return String(format: "%.2f km apart", d / 1000.0)
    }

    func openLaptopInAppleMaps() -> Bool {
        guard let lat = laptopDevice?.lat, let lon = laptopDevice?.lon else { return false }
        let label = (laptopDevice?.name ?? "ULTRON Laptop")
            .addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? "Laptop"
        guard let url = URL(string: "http://maps.apple.com/?ll=\(lat),\(lon)&q=\(label)") else {
            return false
        }
        UIApplication.shared.open(url)
        return true
    }

    func startLiveTracking(onLocationUpdate: @escaping (CLLocation, String) -> Void) {
        self.liveLocationHandler = onLocationUpdate
        requestLocationPermissionIfNeeded()
        let status = locationManager.authorizationStatus
        guard status == .authorizedWhenInUse || status == .authorizedAlways else { return }
        locationManager.distanceFilter = 25
        locationManager.pausesLocationUpdatesAutomatically = true
        locationManager.startUpdatingLocation()
        liveTrackingActive = true
        if let loc = locationManager.location ?? lastCoordinates {
            onLocationUpdate(loc, lastAddress)
        }
    }

    func stopLiveTracking() {
        locationManager.stopUpdatingLocation()
        liveTrackingActive = false
        liveLocationHandler = nil
    }

    func applyDirectSnapshot(_ snap: DeviceRegistrySnapshot) {
        if let laptop = snap.laptop {
            laptopDevice = laptop
        }
        if let mobile = snap.primary_mobile {
            phoneDevice = mobile
        }
        if let d = snap.distance_meters {
            distanceMeters = d
        } else {
            recomputeDistance()
        }
        lastSyncAt = Date()
        statusText = laptopDevice != nil
            ? "Direct Live · \(laptopDevice!.name)"
            : "Direct Live · Updated"
        saveCachedDevices()
    }

    nonisolated func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        let status = manager.authorizationStatus
        Task { @MainActor [weak self] in
            self?.authorizationStatus = status
        }
    }

    nonisolated func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        let latest = locations.last
        Task { @MainActor [weak self] in
            guard let self else { return }
            if let latest {
                self.lastCoordinates = latest
                let addr = await self.reverseGeocodeIfNeeded(latest)
                self.liveLocationHandler?(latest, addr)
            }
            if let cont = self.locationContinuation {
                self.locationContinuation = nil
                cont.resume(returning: latest ?? self.lastCoordinates)
            }
        }
    }

    nonisolated func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        Task { @MainActor [weak self] in
            guard let self else { return }
            if let cont = self.locationContinuation {
                self.locationContinuation = nil
                cont.resume(returning: self.lastCoordinates)
            }
        }
    }
}
