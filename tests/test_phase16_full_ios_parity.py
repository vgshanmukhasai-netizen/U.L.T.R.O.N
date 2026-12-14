"""Phase 16 tests: Full PC-to-iPhone 15 ULTRON OS feature parity structural and safety verification."""

from pathlib import Path
import xml.etree.ElementTree as ET


def test_full_ultron_os_feature_parity_on_ios() -> None:
    root = Path(__file__).resolve().parent.parent
    ios_root = root / "ios"

    store_path = ios_root / "UltronIOS" / "Services" / "UltronFeatureStore.swift"
    cmd_center_path = ios_root / "UltronIOS" / "Views" / "UltronCommandCenterView.swift"
    assert store_path.exists()
    assert cmd_center_path.exists()

    pbx_src = (ios_root / "UltronIOS.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")
    assert "UltronFeatureStore.swift" in pbx_src
    assert "UltronCommandCenterView.swift" in pbx_src

    models_src = (ios_root / "UltronIOS" / "Models" / "UltronModels.swift").read_text(encoding="utf-8")
    for mod in (
        "launcher",
        "neural",
        "tutor",
        "memory",
        "vision",
        "agents",
        "rnd",
        "tasks",
        "automation",
        "briefing",
        "monitor",
        "tracker",
        "comms",
    ):
        assert f"case {mod}" in models_src, f"Missing UltronFeatureModule case: {mod}"
    for persona_id in ("sovereign", "architect", "overdrive", "sentinel"):
        assert f'id: "{persona_id}"' in models_src

    store_src = store_path.read_text(encoding="utf-8")
    for fn in (
        "buildDynamicSystemPrompt",
        "scheduleLocalReminder",
        "UNUserNotificationCenter",
        "calculateOhm",
        "calculateRCFilter",
        "calculateRLC",
        "calculateVoltageDivider",
        "calculateLEDResistor",
        "calculateProjectile",
        "computeLocalMasteryAudit",
        "buildLocalNeuralNodes",
        "collectLocalIphoneTelemetry",
    ):
        assert fn in store_src, f"Missing UltronFeatureStore capability: {fn}"

    client_src = (ios_root / "UltronIOS" / "Services" / "UltronClient.swift").read_text(encoding="utf-8")
    for api_fn in (
        "customSystemPrompt",
        "analyzeVisionImage",
        "fetchPCLiveScreenFrame",
        "searchArxiv",
        "export.arxiv.org",
        "executePCAutomation",
        "fetchPCTelemetry",
        "fetchGoogleBriefingFromPC",
        "setPersonalityOnPC",
        "fetchMemoryFromPC",
        "fetchTutorStatusFromPC",
        "fetchTasksFromPC",
    ):
        assert api_fn in client_src, f"Missing UltronClient parity hook: {api_fn}"
    assert "cloudSession.data(from: url)" in client_src
    assert "cloudSession.data(for: url)" not in client_src

    cmd_src = cmd_center_path.read_text(encoding="utf-8")
    assert "PhotosPicker" in cmd_src
    assert "VisionParityPanel" in cmd_src
    assert "RndEngineeringParityPanel" in cmd_src
    assert "AutomationParityPanel" in cmd_src
    assert "MonitorParityPanel" in cmd_src
    assert "PcControlItem" in cmd_src
    assert r"id: \.0" not in cmd_src

    dial_src = (ios_root / "UltronIOS" / "Views" / "UltronCoreDialView.swift").read_text(encoding="utf-8")
    assert "nonisolated static func ==" in dial_src

    voice_src = (ios_root / "UltronIOS" / "Services" / "VoiceAssistantManager.swift").read_text(encoding="utf-8")
    assert "private final class AudioTapThrottle" in voice_src
    assert "final class TapThrottle" not in voice_src

    app_src = (ios_root / "UltronIOS" / "UltronIOSApp.swift").read_text(encoding="utf-8")
    assert "showCommandCenterSheet" in app_src
    assert "customSystemPrompt: dynamicPrompt" in app_src
    assert 'case "suite":' in app_src

    # Preserve regression invariants: NO PhotosPicker in MainHUDView and NO NSCameraUsageDescription in Info.plist
    hud_src = (ios_root / "UltronIOS" / "Views" / "MainHUDView.swift").read_text(encoding="utf-8")
    assert "PhotosPicker" not in hud_src
    assert "showCommandCenterSheet" in hud_src

    plist_src = (ios_root / "UltronIOS" / "Info.plist").read_text(encoding="utf-8")
    ET.fromstring(plist_src)
    assert "NSCameraUsageDescription" not in plist_src

    for path in list(ios_root.rglob("*.swift")) + [ios_root / "UltronIOS.xcodeproj" / "project.pbxproj"]:
        src = path.read_text(encoding="utf-8")
        assert src.count("{") == src.count("}"), f"Unbalanced braces in {path.name}"
