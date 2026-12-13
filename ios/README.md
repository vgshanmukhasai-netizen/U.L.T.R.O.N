# U.L.T.R.O.N OS — Native iPhone 15 App

Native SwiftUI iOS 17+ app built specifically for **iPhone 15** with:
- **Gold & Crimson Concentric HUD Dial** matching your Windows desktop ULTRON core.
- **Always-On OLED Screensaver Mode**: Keeps your iPhone screen awake with true OLED black background, auto-dims cleanly with anti-burn-in pixel shift, and wakes immediately to **Touch-to-Assist** voice recognition when you touch anywhere.
- **6 Radial HUD Shortcuts**: Morning Briefing/Calendar, Music (`youtubemusic://` / Apple Music), Voice Mic, Quick Apps & Skills Launchpad, Gmail Check, and Study Mode.
- **Lock Screen & StandBy Widgets** (`WidgetKit`) + **Siri / iPhone Back-Tap** (`AppIntents`).
- **Dual Brain**: Connects over Wi-Fi directly to your Windows PC ULTRON (`X-ULTRON-Token` authenticated), with standalone **Gemini 2.5 Flash** cloud fallback on 5G/cellular.

---

## Option A: Build & Install from Windows (No Mac Needed)
1. Push this repository to **GitHub** (ensure `.github/workflows/build-ios.yml` is included).
2. In GitHub → **Actions** → **Build ULTRON iOS (.ipa)** → click **Run workflow**.
3. Download the **`ULTRON-iOS-ipa`** artifact zip on Windows and extract `ULTRON-iOS.ipa`.
4. Plug your **iPhone 15** into Windows via USB-C and install **Sideloadly** (or **AltStore**).
5. Drag `ULTRON-iOS.ipa` into Sideloadly, enter your Apple ID, and click **Start**.
6. On your iPhone 15: **Settings → General → VPN & Device Management** → trust your developer certificate, then launch **U.L.T.R.O.N**.

> Tip: With a free Apple ID, Sideloadly / AltStore automatically refreshes every 7 days over Wi-Fi; a paid Apple Developer account signs for 1 year.

## Option B: Deploy Directly from Xcode on a Mac
1. Open Terminal in `ios/` and run `./generate_xcode_project.sh` (generates both `UltronIOS` + `UltronWidgetExtension`), or open `UltronIOS.xcodeproj` directly in Xcode.
2. Select the `UltronIOS` target (and `UltronWidgetExtension` if generated) → **Signing & Capabilities** → pick your **Team**.
3. Connect your **iPhone 15** via USB-C and hit **Run (`⌘R`)**.

---

## Setting Up Always-On HUD, StandBy & Back-Tap on iPhone 15
1. **Always-On Screensaver**: Open **U.L.T.R.O.N** and tap the Gear icon → ensure **Keep Screen Always-On (HUD Screensaver)** is ON. Leave ULTRON open on your desk/stand — it automatically dims to an OLED clock screensaver and wakes to listen the moment you touch the screen.
2. **Lock Screen & StandBy Mode**: Long-press your Lock Screen (or place your iPhone 15 horizontally on a charger for **StandBy Mode**) and add the **U.L.T.R.O.N HUD** widget for one-tap assist.
3. **Summon From Any App (Back Tap)**: Go to **iPhone Settings → Accessibility → Touch → Back Tap → Double Tap** → choose **Ask ULTRON**.

## Pairing iPhone 15 to Your Windows PC ULTRON
1. On your Windows PC ULTRON app, go to **Settings → iPhone 15 Native Companion Pairing**.
2. Enable **LAN Mobile Bridge**, copy the **PC Companion URL** (`http://<PC-IP>:8765`) and **Pairing Token**, and restart ULTRON on your PC so it binds to your local Wi-Fi adapter.
3. On iPhone 15 **U.L.T.R.O.N → Settings (Gear)**, paste both and tap **Test PC Connection**. Optionally also add your **Gemini API Key** so ULTRON still works away from home Wi-Fi.
