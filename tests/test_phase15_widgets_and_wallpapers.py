"""Phase 15 tests: Interactive Large/Medium HUD Widgets and 1179x2556 OLED Wallpaper Generator."""

from pathlib import Path
import xml.etree.ElementTree as ET


def test_interactive_home_screen_widgets_and_wallpaper_generator() -> None:
    root = Path(__file__).resolve().parent.parent
    ios_root = root / "ios"

    widget_src = (ios_root / "UltronWidget" / "UltronWidget.swift").read_text(encoding="utf-8")
    assert ".systemLarge" in widget_src
    assert ".systemMedium" in widget_src
    assert ".contentMarginsDisabled()" in widget_src
    for deep_link in (
        "ultron://assist",
        "ultron://briefing",
        "ultron://music",
        "ultron://whatsapp",
        "ultron://tracker",
        "ultron://activity",
    ):
        assert deep_link in widget_src, f"Missing widget deep link: {deep_link}"
    assert "Link(destination:" in widget_src

    wg_path = ios_root / "UltronIOS" / "Services" / "WallpaperGenerator.swift"
    assert wg_path.exists()
    wg_src = wg_path.read_text(encoding="utf-8")
    assert "1179" in wg_src and "2556" in wg_src
    assert "generateHomeScreenWallpaper" in wg_src
    assert "generateLockScreenWallpaper" in wg_src
    assert "PHPhotoLibrary" in wg_src
    assert ".addOnly" in wg_src

    pbx_src = (ios_root / "UltronIOS.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")
    assert "WallpaperGenerator.swift" in pbx_src

    plist_src = (ios_root / "UltronIOS" / "Info.plist").read_text(encoding="utf-8")
    ET.fromstring(plist_src)
    assert "NSPhotoLibraryAddUsageDescription" in plist_src

    hud_src = (ios_root / "UltronIOS" / "Views" / "MainHUDView.swift").read_text(encoding="utf-8")
    assert "Save Seamless Home Screen Wallpaper" in hud_src
    assert "Save Matching Lock Screen Wallpaper" in hud_src
    assert "HudSearchBarView" in hud_src

    dial_src = (ios_root / "UltronIOS" / "Views" / "UltronCoreDialView.swift").read_text(encoding="utf-8")
    assert "DialStaticRingsView" in dial_src and ".drawingGroup()" in dial_src and "Equatable" in dial_src

    voice_src = (ios_root / "UltronIOS" / "Services" / "VoiceAssistantManager.swift").read_text(encoding="utf-8")
    assert "bufferSize: 4096" in voice_src

    assert "value: 30" in widget_src and "value: 1" not in widget_src

    sys_intel_src = (root / "core" / "system_intel.py").read_text(encoding="utf-8")
    assert "psutil.cpu_percent(interval=None)" in sys_intel_src

    for path in list(ios_root.rglob("*.swift")) + [ios_root / "UltronIOS.xcodeproj" / "project.pbxproj"]:
        src = path.read_text(encoding="utf-8")
        assert src.count("{") == src.count("}"), f"Unbalanced braces in {path.name}"
