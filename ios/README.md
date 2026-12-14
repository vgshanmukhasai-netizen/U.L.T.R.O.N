# U.L.T.R.O.N OS — Native iPhone 15 App

Native SwiftUI iOS 17+ app built specifically for **iPhone 15** with:
- **Exact Laptop ULTRON App Icon** (`1024×1024` opaque `AppIcon.png` exported from `assets/ultron.png`).
- **3-Tier ULTRON Neural Voice on iPhone (Zero Siri)**:
  1. **PC ULTRON Edge TTS MP3** (`POST /api/voice/synthesize`, `en-US-ChristopherNeural`, `-7Hz`) over Wi-Fi, played cleanly via `AVFileType.mp3` temp file.
  2. **Gemini 2.5 Flash Cloud Neural Voice** (`gemini-2.5-flash-preview-tts` with `Charon` / `Fenrir` / `Orus` wrapped into WAV) — real ULTRON neural voice even on cellular 5G!
  3. **Siri-Filtered Deep Offline Voice**: excludes Siri / female defaults and picks deep enhanced male speech with lowered pitch if completely offline.
- **Bidirectional Device Tracking (iPhone 15 ↔ Windows Laptop)**: Live CoreLocation GPS + MapKit map on iPhone, OpenStreetMap radar + trail in PC ULTRON **Device Tracker**, distance calculation, **Ring My Laptop** (chime + voice alert), **Ring My iPhone** (ping alert), Apple Maps / Google Maps launch, and remote **Lock Laptop**.
- **Ultra-Low Battery OLED Always-On Screensaver**: Uses true `#000000` OLED black, pauses GPU rotation animations, slows timer ticks to 60s, shifts pixels `±3pt` to prevent burn-in, and dims brightness cleanly (`0.10` -> restores on touch).
- **Gold & Crimson Concentric HUD Dial + 6 Radial Actions**: Briefing/Calendar, Music (`youtubemusic://` / Apple Music), Voice Mic, Quick Apps & Skills Launchpad, Read WhatsApp, and Study Mode.
- **Lock Screen & StandBy Widgets (`WidgetKit`)** + **Dynamic Island Live Activity (`ActivityKit`, optional)** + **Siri / Back-Tap / Shortcuts Auto-Start (`AppIntents`)**.
- **Pure `#000000` OLED Cool-Running HUD**: Zero background camera capture, zero continuous dial rotation animations, zero shadow blur passes, and 60-second clock updates so your iPhone 15 stays cool while every radial & core button responds instantaneously.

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

1. **Pairing, Wi-Fi vs 5G+, & Real ULTRON Voice**:
   - On your Windows PC ULTRON app: **Settings → iPhone 15 Native Companion Pairing** → Enable **LAN Mobile Bridge** → copy URL & token and restart ULTRON once.
   - Note: A `192.168.x.x` PC URL is only reachable while your iPhone 15 is on the **same Wi-Fi network** as your PC. When you are away on **5G+**, ULTRON skips the local PC URL cleanly and runs AI + **Gemini 2.5 Flash Cloud Neural Voice (`Charon`/`Fenrir`/`Orus`)** directly from your Gemini API key!

2. **Ultra-Low Battery OLED Screensaver**:
   - In **U.L.T.R.O.N → Settings**, keep **Keep Screen Always-On** and **Ultra-Low Battery Eco Mode** ON.
   - After your configured idle delay (default `30s`), animations pause, screen dims to `0.10`, and ticks drop to 1/minute — touching anywhere wakes ULTRON immediately.

3. **Auto-Start on Unlock / Charger / Back-Tap**:
   - *Apple iOS security note*: iOS does not expose a silent background "screen unlocked" app-launch API to third-party apps.
   - The native Apple way:
     - **Lock Screen & StandBy**: Add the **U.L.T.R.O.N HUD** widget on your Lock Screen or StandBy charging dock — one tap launches `ultron://assist`.
     - **Back-Tap**: **iPhone Settings → Accessibility → Touch → Back Tap → Double Tap → Ask ULTRON** (or **Start ULTRON HUD**).
     - **Shortcuts Automation**: Apple **Shortcuts → Automation → Charger Connected / Focus Turned On / When App Opens → Run Immediately → Start ULTRON HUD**.

4. **On-Command Call Screening & Busy Callback (No Auto-Answering)**:
   - ULTRON **never answers calls on its own**. Keep iOS **Auto-Answer Calls OFF**.
   - **During a call (Speaker) or on Missed Call**: Tap **LOGS → Speak Busy & Record** (or say `"tell caller I am busy"` / run the **Busy Call Greeting** Shortcut). ULTRON speaks Shannu's busy greeting, plays a tone, records the caller's message, and logs it into **Calls & WhatsApp Activity**.
   - **Instant Callback / Busy Reply**: Tap **Call**, **Busy WA**, or **Busy SMS** in the **LOGS** Activity Hub (or **Busy Callback** on PC ULTRON — optionally with Twilio Voice API credentials).

5. **Unified WhatsApp Messages & Call Logs Activity Hub**:
   - Tap **LOGS** on iPhone (or **Calls & WhatsApp** in PC ULTRON) to view recent WhatsApp messages, missed calls, and screened caller transcripts in one timeline.
   - Use **Paste WA**, `"Read Message with ULTRON"`, `"Log Call to ULTRON"` (`ultron://logcall?caller=...&phone=...`), or `POST /api/comms/calls` & `POST /api/comms/whatsapp` to sync activity live across iPhone 15 and PC.

6. **Seamless Interactive Home Screen & Lock Screen Wallpaper Setup**:
   - Open **U.L.T.R.O.N → Settings (Gear) → Home Screen & Lock Screen Wallpaper** and tap **Save Seamless Home Screen Wallpaper** and **Save Matching Lock Screen Wallpaper** (`1179×2556` OLED black).
   - Set those in **iPhone Wallpaper**, then long-press your **Home Screen → `+` → U.L.T.R.O.N HUD (Large or Medium)** — the pure `#000000` edges blend invisibly so the interactive Gold & Crimson AI dial sits directly on your Home Screen.
   - *(Sideloading tip)*: Free Apple ID Sideloadly certificates can strip app extensions unless kept signed with **AltStore** or an Apple Developer Team in Xcode.

7. **Full ULTRON OS PC Feature Parity on iPhone 15**:
   - Tap the **bottom 3×3 grid button** on the dial (or say `"open command center"`) to access all 12 ULTRON OS modules natively on iPhone (over Wi-Fi with PC AND standalone on **5G+**):
     - **Neural Personalities** (`SOVEREIGN`, `ARCHITECT`, `OVERDRIVE`, `SENTINEL`), **Neural Schema**, **Tutor Studio & Mastery Audit**, **Permanent Memory Graph**, **Vision AI** (`PhotosPicker` + Live PC Screen Frame + Gemini Vision), **Coding / Research Agents**, **R&D Lab & ArXiv Search**, **Tasks & iOS Push Reminders**, **PC Remote Controls** (Volume, Media, Chrome, VS Code, Lock/Sleep PC), **Gmail & Calendar Briefing**, **iPhone + PC System Monitor**, **Device Tracker**, and **Calls & WhatsApp Hub**.
