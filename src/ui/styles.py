from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemeColors:
    dark: bool
    bg_canvas: str
    bg_rail: str
    bg_card: str
    bg_elevated: str
    bg_input: str
    bg_hover: str
    bg_table_alt: str
    border: str
    border_subtle: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    cta: str
    cta_hover: str
    gold: str
    danger: str
    danger_hover: str


DARK_PALETTE = ThemeColors(
    dark=True,
    bg_canvas="#090E1A",
    bg_rail="#060A12",
    bg_card="#111827",
    bg_elevated="#1A2336",
    bg_input="#0D1321",
    bg_hover="#243049",
    bg_table_alt="#0E1525",
    border="#22304A",
    border_subtle="#182235",
    text_primary="#F8FAFC",
    text_secondary="#94A3B8",
    text_muted="#64748B",
    accent="#6366F1",
    accent_hover="#4F46E5",
    accent_soft="rgba(99, 102, 241, 0.16)",
    cta="#10B981",
    cta_hover="#059669",
    gold="#F59E0B",
    danger="#EF4444",
    danger_hover="#DC2626",
)

LIGHT_PALETTE = ThemeColors(
    dark=False,
    bg_canvas="#F1F5F9",
    bg_rail="#0B1120",
    bg_card="#FFFFFF",
    bg_elevated="#F8FAFC",
    bg_input="#F8FAFC",
    bg_hover="#E2E8F0",
    bg_table_alt="#F8FAFC",
    border="#DCE3EE",
    border_subtle="#E9EEF5",
    text_primary="#0F172A",
    text_secondary="#475569",
    text_muted="#64748B",
    accent="#4F46E5",
    accent_hover="#4338CA",
    accent_soft="rgba(79, 70, 229, 0.11)",
    cta="#059669",
    cta_hover="#047857",
    gold="#D97706",
    danger="#DC2626",
    danger_hover="#B91C1C",
)


def get_palette(dark: bool) -> ThemeColors:
    return DARK_PALETTE if dark else LIGHT_PALETTE


def build_stylesheet(dark: bool = True, font_family: str = "Cairo") -> str:
    c = get_palette(dark)
    sel_bg = "rgba(99, 102, 241, 0.22)" if dark else "#EEF2FF"
    sel_fg = "#FFFFFF" if dark else "#1E1B4B"

    return f"""
    QMainWindow, QDialog {{
        background-color: {c.bg_canvas};
        color: {c.text_primary};
        font-family: "{font_family}", "Dubai", "Segoe UI", Tahoma;
        font-size: 8.8pt;
    }}
    QWidget {{
        color: {c.text_primary};
        font-family: "{font_family}", "Dubai", "Segoe UI", Tahoma;
        font-size: 8.8pt;
    }}

    /* Compact Navigation Rail */
    QFrame#NavRail {{
        background-color: {c.bg_rail};
        border-left: 1px solid #1E293B;
    }}
    QLabel#BrandTitle {{
        color: #FFFFFF;
        font-size: 10.8pt;
        font-weight: 800;
    }}
    QLabel#BrandSub {{
        color: #94A3B8;
        font-size: 7.6pt;
        font-weight: 600;
    }}
    QLabel#ProPill {{
        background-color: rgba(245, 158, 11, 0.18);
        color: #FBBF24;
        border: 1px solid rgba(245, 158, 11, 0.45);
        border-radius: 7px;
        padding: 0px 6px;
        font-size: 7.2pt;
        font-weight: 700;
    }}
    QPushButton#NavBtn {{
        background-color: transparent;
        color: #94A3B8;
        border: none;
        border-radius: 8px;
        padding: 7px 10px;
        text-align: right;
        font-size: 9pt;
        font-weight: 600;
    }}
    QPushButton#NavBtn:hover {{
        background-color: rgba(255, 255, 255, 0.06);
        color: #F8FAFC;
    }}
    QPushButton#NavBtn[active="true"] {{
        background-color: rgba(99, 102, 241, 0.20);
        color: #FFFFFF;
        border-right: 3px solid #818CF8;
        font-weight: 700;
    }}
    QFrame#RailPlanBox {{
        background-color: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(255, 255, 255, 0.09);
        border-radius: 10px;
    }}

    /* Surface Cards */
    QFrame#Card, QFrame#TopBarCard, QFrame#BottomCommandCard {{
        background-color: {c.bg_card};
        border: 1px solid {c.border};
        border-radius: 11px;
    }}
    QFrame#SubtleCard {{
        background-color: {c.bg_elevated};
        border: 1px solid {c.border_subtle};
        border-radius: 9px;
    }}
    QFrame#HeroSubCard {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                    stop:0 #1E1B4B, stop:0.55 #312E81, stop:1 #1E293B);
        border: 1px solid #4F46E5;
        border-radius: 12px;
    }}
    QFrame#DropzoneFrame {{
        background-color: {c.bg_elevated};
        border: 1.5px dashed {c.accent};
        border-radius: 12px;
    }}
    QFrame#DropzoneFrame:hover {{
        background-color: {c.accent_soft};
    }}

    /* Compact Typography */
    QLabel#PageTitle {{
        font-size: 11.4pt;
        font-weight: 800;
        color: {c.text_primary};
    }}
    QLabel#PageSubtitle {{
        font-size: 8.3pt;
        color: {c.text_secondary};
    }}
    QLabel#SectionHeader {{
        font-size: 9.4pt;
        font-weight: 700;
        color: {c.text_primary};
    }}
    QLabel#FieldLabel {{
        font-size: 8.2pt;
        font-weight: 600;
        color: {c.text_secondary};
    }}
    QLabel#KpiNumber {{
        font-size: 11pt;
        font-weight: 800;
        color: {c.text_primary};
    }}
    QLabel#KpiAccentNumber {{
        font-size: 11.4pt;
        font-weight: 800;
        color: {c.cta};
    }}
    QLabel#KpiCaption {{
        font-size: 7.7pt;
        font-weight: 600;
        color: {c.text_secondary};
    }}

    /* Buttons */
    QPushButton {{
        background-color: {c.bg_elevated};
        color: {c.text_primary};
        border: 1px solid {c.border};
        border-radius: 7px;
        padding: 4px 9px;
        font-size: 8.5pt;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: {c.bg_hover};
        border-color: {c.accent};
    }}
    QPushButton:disabled {{
        color: {c.text_muted};
        background-color: {c.bg_input};
        border-color: {c.border_subtle};
    }}
    QPushButton#AccentBtn {{
        background-color: {c.accent};
        color: #FFFFFF;
        border: none;
        border-radius: 7px;
        padding: 5px 11px;
        font-size: 8.6pt;
        font-weight: 700;
    }}
    QPushButton#AccentBtn:hover {{
        background-color: {c.accent_hover};
    }}
    QPushButton#PrintCtaBtn {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                    stop:0 {c.cta}, stop:1 #10B981);
        color: #FFFFFF;
        border: none;
        border-radius: 9px;
        padding: 6px 16px;
        font-size: 9.6pt;
        font-weight: 800;
    }}
    QPushButton#PrintCtaBtn:hover {{
        background-color: {c.cta_hover};
    }}
    QPushButton#PrintCtaBtn:disabled {{
        background: {c.bg_elevated};
        color: {c.text_muted};
        border: 1px solid {c.border_subtle};
    }}
    QPushButton#DangerBtn {{
        background-color: rgba(239, 68, 68, 0.14);
        color: {c.danger};
        border: 1px solid rgba(239, 68, 68, 0.35);
    }}
    QPushButton#DangerBtn:hover {{
        background-color: {c.danger};
        color: #FFFFFF;
    }}
    QPushButton#GhostToolBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 3px 6px;
        font-size: 8.3pt;
        color: {c.text_secondary};
    }}
    QPushButton#GhostToolBtn:hover {{
        background-color: {c.bg_elevated};
        border-color: {c.border};
        color: {c.text_primary};
    }}

    /* Segmented Pill Control */
    QFrame#SegmentedTrack {{
        background-color: {c.bg_input};
        border: 1px solid {c.border};
        border-radius: 7px;
    }}
    QPushButton#SegmentPill {{
        background-color: transparent;
        color: {c.text_secondary};
        border: none;
        border-radius: 5px;
        padding: 3px 6px;
        font-size: 8.1pt;
        font-weight: 600;
    }}
    QPushButton#SegmentPill:hover {{
        color: {c.text_primary};
    }}
    QPushButton#SegmentPill[selected="true"] {{
        background-color: {c.accent};
        color: #FFFFFF;
        font-weight: 700;
    }}

    /* Inputs */
    QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{
        background-color: {c.bg_input};
        color: {c.text_primary};
        border: 1px solid {c.border};
        border-radius: 6px;
        padding: 3px 7px;
        min-height: 19px;
        font-size: 8.5pt;
        font-weight: 600;
    }}
    QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {{
        border: 1.5px solid {c.accent};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 20px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {c.bg_card};
        color: {c.text_primary};
        selection-background-color: {c.accent};
        selection-color: #FFFFFF;
        border: 1px solid {c.border};
        border-radius: 6px;
        padding: 3px;
    }}

    /* Colorized Multi-Printer Selector List */
    QListWidget#PrintersList {{
        background-color: {c.bg_input};
        color: {c.text_primary};
        border: 1px solid {c.border};
        border-radius: 8px;
        padding: 3px;
        outline: none;
        font-size: 8.2pt;
    }}
    QListWidget#PrintersList::item {{
        padding: 4px 6px;
        margin: 1px 0px;
        border-radius: 6px;
        font-weight: 600;
    }}
    QListWidget#PrintersList::item:hover {{
        background-color: {c.bg_hover};
    }}
    QListWidget#PrintersList::item:selected {{
        background-color: {c.accent_soft};
        color: {c.text_primary};
    }}
    QListWidget#PrintersList::indicator {{
        width: 14px;
        height: 14px;
        border-radius: 4px;
        border: 1.5px solid {c.border};
        background-color: {c.bg_card};
    }}
    QListWidget#PrintersList::indicator:checked {{
        background-color: {c.cta};
        border-color: {c.cta};
    }}

    /* Modern Compact Queue Table */
    QTableWidget {{
        background-color: {c.bg_card};
        alternate-background-color: {c.bg_table_alt};
        gridline-color: {c.border_subtle};
        border: 1px solid {c.border_subtle};
        border-radius: 9px;
        selection-background-color: {sel_bg};
        selection-color: {sel_fg};
        outline: none;
        font-size: 8.5pt;
    }}
    QTableWidget::item {{
        padding: 2px 6px;
        border-bottom: 1px solid {c.border_subtle};
    }}
    QHeaderView::section {{
        background-color: {c.bg_elevated};
        color: {c.text_secondary};
        font-size: 8.2pt;
        font-weight: 700;
        padding: 5px 6px;
        border: none;
        border-bottom: 1px solid {c.border};
    }}

    /* Progress Bar */
    QProgressBar {{
        background-color: {c.bg_input};
        border: 1px solid {c.border_subtle};
        border-radius: 5px;
        text-align: center;
        font-size: 7.8pt;
        font-weight: 700;
        min-height: 9px;
        max-height: 9px;
    }}
    QProgressBar::chunk {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                    stop:0 {c.accent}, stop:1 {c.cta});
        border-radius: 4px;
    }}

    /* Splitter Handle */
    QSplitter::handle {{
        background-color: transparent;
        width: 7px;
        height: 7px;
    }}

    /* Modern Slim Scrollbars & Transparent Scroll Viewports */
    QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget, QWidget#ScrollBody {{
        border: none;
        background-color: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 6px;
        margin: 1px;
    }}
    QScrollBar::handle:vertical {{
        background: {c.border};
        border-radius: 3px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {c.text_muted};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 6px;
        margin: 1px;
    }}
    QScrollBar::handle:horizontal {{
        background: {c.border};
        border-radius: 3px;
        min-width: 24px;
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0px;
    }}
    """
