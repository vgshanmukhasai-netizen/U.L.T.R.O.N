# U.L.T.R.O.N OS — Native iPhone 15 App

Native SwiftUI iOS 17+ app built specifically for **iPhone 15** with:
- **Exact Laptop ULTRON App Icon** (`1024×1024` opaque `AppIcon.png` exported from `assets/ultron.png`).
- **Exact ULTRON Neural Voice on iPhone**: Speaks using your laptop ULTRON's real Edge TTS bass neural voice (`POST /api/voice/synthesize`, `en-US-ChristopherNeural`, pitch `-7Hz`) over Wi-Fi, and selects the deepest enhanced male iOS voice when offline on 5G.
- **Ultra-Low Battery OLED Always-On Screensaver**: Uses true `#000000` OLED black, pauses GPU rotation animations, slows timer ticks to 60s, shifts pixels `±3pt` to prevent burn-in, and dims brightness cleanly (`0.10` -> restores on touch).
- **Gold & Crimson Concentric HUD Dial + 6 Radial Actions**: Briefing/Calendar, Music (`youtubemusic://` / Apple Music), Voice Mic, Quick Apps & Skills Launchpad, Read WhatsApp, and Study Mode.
- **Lock Screen & StandBy Widgets (`WidgetKit`)** + **Dynamic Island Live Activity (`ActivityKit`)** + **Siri / Back-Tap / Shortcuts Auto-Start (`AppIntents`)**.
- **Transparent Glass & See-Through AR Backdrops**: Switch anytime between **Frosted Glass** (float ULTRON over a screenshot of your iPhone Home Screen / wallpaper), **Live Camera AR** (rear camera softly visible behind frosted ULTRON glass), and **OLED Black** (`#000000` eco screensaver).

---

## Option A: Build & Install from Windows (No Mac Needed)
1. Push this repository to **GitHub** (ensure `.github/workflows/build-ios.yml` is included).
2. In GitHub → **Actions** → **Build ULTRON iOS (.ipa)** → click **Run workflow**.
3. Download the **`ULTRON-iOS-ipa`** artifact zip on Windows and extract `ULTRON-iOS.ipa`.
4. Plug your **iPhone 15** into Windows via USB-C and install **Sideloadly** (or **AltStore**).
5. Drag `ULTRON-iOS.ipa` into Sideloadly, enter your Apple ID, and click **Start**.
6. On your iPhone 15: **Settings → General → VPN & Device Management** → trust your developer certificate, then launch **U.L.T.R.O.N**.

## Option B: Deploy Directly from Xcode on a Mac
1. Open Terminal in `ios/` and run `./generate_xcode_project.sh` (generates both `UltronIOS` + `UltronWidgetExtension`), or open `UltronIOS.xcodeproj` directly in Xcode.
2. Select `UltronIOS` (and `UltronWidgetExtension`) → **Signing & Capabilities** → pick your **Team**.
3. Connect your **iPhone 15** via USB-C and hit **Run (`⌘R`)**.

---

## Setting Up Phone Features (With iOS Capabilities & Limits)

1. **Pairing & Getting Real ULTRON Voice**:
   - On your Windows PC ULTRON app: **Settings → iPhone 15 Native Companion Pairing** → Enable **LAN Mobile Bridge** → copy URL & token and restart ULTRON once.
   - On iPhone 15 **U.L.T.R.O.N → Settings (Gear)**: paste PC URL & token, tap **Test PC Connection**, and keep **Use Exact PC ULTRON Voice** ON.
   - Add your **Gemini API Key** too so ULTRON works standalone anywhere on 5G.

2. **Ultra-Low Battery OLED Screensaver**:
   - In **U.L.T.R.O.N → Settings**, keep **Keep Screen Always-On** and **Ultra-Low Battery Eco Mode** ON.
   - After your configured idle delay (default `30s`), animations pause, screen dims to `0.10`, and ticks drop to 1/minute — touching anywhere wakes ULTRON immediately.

3. **Auto-Start on Unlock / Charger / Back-Tap**:
   - *Apple iOS security note*: iOS does not expose a silent background "screen unlocked" app-launch API to third-party apps.
   - The native Apple way:
     - **Lock Screen & StandBy**: Add the **U.L.T.R.O.N HUD** widget on your Lock Screen or StandBy charging dock — one tap launches `ultron://assist`.
     - **Back-Tap**: **iPhone Settings → Accessibility → Touch → Back Tap → Double Tap → Ask ULTRON** (or **Start ULTRON HUD**).
     - **Shortcuts Automation**: Apple **Shortcuts → Automation → Charger Connected / Focus Turned On / When App Opens → Run Immediately → Start ULTRON HUD**.

4. **Answering Incoming Calls**:
   - *Apple iOS security note*: Apple restricts carrier phone-call interception/auto-answer to iOS system Accessibility & CallKit VoIP apps.
   - Enable native hands-free answering on iPhone 15: **Settings → Accessibility → Touch → Call Audio Routing → Auto-Answer Calls** (set e.g. `3 seconds`, Speaker/Bluetooth).
   - You can also tell ULTRON `"call <number>"` or `"text busy <number>"` directly from the HUD.

5. **Reading WhatsApp Messages**:
   - *Apple iOS security note*: iOS sandboxes WhatsApp's local database from other apps.
   - Three clean supported ways to have ULTRON read WhatsApp messages aloud in ULTRON's voice:
     1. **Copy & Tap**: Copy any WhatsApp message and tap **Read WhatsApp** (or say `"read whatsapp"`).
     2. **Share / Shortcuts**: Run the **Read Message with ULTRON** Shortcut (`ultron://read?text=...`), or relay notifications to `POST /api/mobile/messages/ingest` on your PC ULTRON.
     3. **Live Hands-Free**: **Settings → Siri & Search → Announce Notifications → WhatsApp**.
