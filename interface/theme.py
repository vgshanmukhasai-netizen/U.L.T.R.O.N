"""Obsidian-black and glowing crimson theme palette and Qt stylesheet for ULTRON OS v7.0."""

BG_OBSIDIAN = "#050507"
PANEL_BG = "#0B0B10"
PANEL_BG_ALT = "#101017"
BORDER_CRIMSON = "#B0121E"
BORDER_DIM = "#4D0D14"
GLOW_RED = "#FF2222"
LED_ORANGE_RED = "#FF3B1F"
TEXT_PRIMARY = "#F2ECEC"
TEXT_MUTED = "#9E8A8C"
SUCCESS_GREEN = "#3CD070"
WARN_AMBER = "#FFB020"

ULTRON_QSS = f"""
QMainWindow, QDialog {{
    background-color: {BG_OBSIDIAN};
    color: {TEXT_PRIMARY};
    font-family: "Segoe UI", "Consolas", sans-serif;
}}

QFrame#HudShell {{
    background-color: {BG_OBSIDIAN};
    border: 1px solid {BORDER_CRIMSON};
    border-radius: 10px;
}}

QFrame#HudPanel {{
    background-color: rgba(11, 11, 16, 225);
    border: 1px solid {BORDER_DIM};
    border-top: 2px solid {BORDER_CRIMSON};
    border-radius: 6px;
}}

QLabel {{
    color: {TEXT_PRIMARY};
    background: transparent;
}}

QLabel#TitleBrand {{
    color: {TEXT_PRIMARY};
    font-size: 20px;
    font-weight: 800;
    letter-spacing: 5px;
}}

QLabel#TitleSub {{
    color: {TEXT_MUTED};
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 2px;
}}

QLabel#PanelHeader {{
    color: {GLOW_RED};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 2px;
}}

QLabel#StatKey {{
    color: {TEXT_MUTED};
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1px;
}}

QLabel#StatVal {{
    color: {TEXT_PRIMARY};
    font-family: "Consolas", monospace;
    font-size: 11px;
    font-weight: 700;
}}

QLabel#BadgeReady {{
    background-color: rgba(176, 18, 30, 50);
    border: 1px solid {BORDER_CRIMSON};
    border-radius: 4px;
    padding: 3px 8px;
    color: {TEXT_PRIMARY};
    font-family: "Consolas", monospace;
    font-size: 10px;
    font-weight: 700;
}}

QLabel#QuoteRibbon {{
    color: #D8C7C9;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 2px;
    padding: 6px 14px;
    background-color: rgba(18, 8, 10, 190);
    border: 1px solid {BORDER_DIM};
    border-left: 3px solid {GLOW_RED};
    border-right: 3px solid {GLOW_RED};
    border-radius: 4px;
}}

QTextEdit, QPlainTextEdit, QListWidget {{
    background-color: rgba(8, 8, 12, 220);
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_DIM};
    border-radius: 5px;
    padding: 6px;
    selection-background-color: {BORDER_CRIMSON};
}}

QPlainTextEdit#SystemLogBox {{
    font-family: "Consolas", monospace;
    font-size: 10px;
    color: #D9C4C6;
}}

QLineEdit {{
    background-color: #0D0D13;
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_CRIMSON};
    border-radius: 6px;
    padding: 8px 12px;
    font-size: 12px;
}}

QLineEdit:focus {{
    border: 1px solid {GLOW_RED};
}}

QPushButton {{
    background-color: rgba(28, 10, 14, 220);
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_CRIMSON};
    border-radius: 5px;
    padding: 6px 12px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
}}

QPushButton:hover {{
    background-color: rgba(176, 18, 30, 120);
    border: 1px solid {GLOW_RED};
}}

QPushButton:pressed {{
    background-color: {BORDER_CRIMSON};
}}

QPushButton:checked {{
    background-color: rgba(255, 34, 34, 75);
    border: 1px solid {GLOW_RED};
    color: #FFFFFF;
}}

QPushButton#WindowCtrl {{
    background-color: transparent;
    border: 1px solid {BORDER_DIM};
    border-radius: 4px;
    padding: 3px 9px;
    font-size: 11px;
}}

QPushButton#WindowCtrl:hover {{
    border: 1px solid {GLOW_RED};
    background-color: rgba(255, 34, 34, 50);
}}

QPushButton#DockBtn {{
    border-radius: 16px;
    padding: 7px 14px;
    font-size: 10px;
    font-weight: 700;
}}

QScrollBar:vertical {{
    background: #07070A;
    width: 7px;
    margin: 0px;
}}

QScrollBar::handle:vertical {{
    background: {BORDER_CRIMSON};
    min-height: 24px;
    border-radius: 3px;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
"""
