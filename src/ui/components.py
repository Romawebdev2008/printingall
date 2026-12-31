from __future__ import annotations

from typing import Any, Callable, List, Optional, Sequence, Tuple

from ..qt_compat import QtCore, QtGui, QtWidgets

QRectF = QtCore.QRectF
QSize = QtCore.QSize
Qt = QtCore.Qt
QUrl = QtCore.QUrl
pyqtSignal = QtCore.pyqtSignal
QColor = QtGui.QColor
QBrush = QtGui.QBrush
QDesktopServices = QtGui.QDesktopServices
QMouseEvent = QtGui.QMouseEvent
QPainter = QtGui.QPainter
QPaintEvent = QtGui.QPaintEvent
QAbstractItemView = QtWidgets.QAbstractItemView
QApplication = QtWidgets.QApplication
QCheckBox = QtWidgets.QCheckBox
QComboBox = QtWidgets.QComboBox
QDoubleSpinBox = QtWidgets.QDoubleSpinBox
QFrame = QtWidgets.QFrame
QGridLayout = QtWidgets.QGridLayout
QHBoxLayout = QtWidgets.QHBoxLayout
QHeaderView = QtWidgets.QHeaderView
QLabel = QtWidgets.QLabel
QLineEdit = QtWidgets.QLineEdit
QMessageBox = QtWidgets.QMessageBox
QProgressBar = QtWidgets.QProgressBar
QPushButton = QtWidgets.QPushButton
QScrollArea = QtWidgets.QScrollArea
QSizePolicy = QtWidgets.QSizePolicy
QTableWidget = QtWidgets.QTableWidget
QTableWidgetItem = QtWidgets.QTableWidgetItem
QVBoxLayout = QtWidgets.QVBoxLayout
QWidget = QtWidgets.QWidget

from ..history import PrintHistoryStore
from ..licensing import LicenseManager
from ..models import CATEGORY_LABELS_AR, STATUS_LABELS_AR, FileCategory, ItemStatus, PrintSettings
from ..windows_integration import (
    create_desktop_shortcut,
    install_windows_integration,
    is_context_menu_installed,
    uninstall_windows_integration,
)
from .icons import svg_icon, svg_pixmap


class SegmentedControl(QFrame):
    """Sleek SaaS pill segmented selector replacing clunky dropdowns."""

    valueChanged = pyqtSignal(object)

    def __init__(
        self,
        options: Sequence[Tuple[str, Any]],
        initial_value: Any = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SegmentedTrack")
        self._buttons: List[Tuple[QPushButton, Any]] = []
        self._value = initial_value if initial_value is not None else options[0][1]

        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(3)

        for label, val in options:
            btn = QPushButton(label)
            btn.setObjectName("SegmentPill")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
            )
            btn.clicked.connect(lambda _chk=False, v=val: self._on_pick(v))
            lay.addWidget(btn)
            self._buttons.append((btn, val))

        self._refresh_visuals()

    def value(self) -> Any:
        return self._value

    def setValue(self, val: Any, emit: bool = False) -> None:
        self._value = val
        self._refresh_visuals()
        if emit:
            self.valueChanged.emit(val)

    def _on_pick(self, val: Any) -> None:
        if self._value != val:
            self._value = val
            self._refresh_visuals()
            self.valueChanged.emit(val)

    def _refresh_visuals(self) -> None:
        for btn, val in self._buttons:
            btn.setProperty("selected", "true" if val == self._value else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)


class ToggleSwitch(QCheckBox):
    """Modern compact painted pill toggle switch."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(21)

    def sizeHint(self) -> QSize:
        base = super().sizeHint()
        return QSize(base.width() + 28, max(21, base.height()))

    def hitButton(self, pos) -> bool:
        return self.contentsRect().contains(pos)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        sw_w, sw_h = 32, 17
        is_rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        sw_x = self.width() - sw_w - 2 if is_rtl else 2
        sw_y = (self.height() - sw_h) / 2.0

        track_color = QColor("#6366F1") if self.isChecked() else QColor("#475569")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track_color)
        painter.drawRoundedRect(QRectF(sw_x, sw_y, sw_w, sw_h), 8.5, 8.5)

        knob_d = 13
        if self.isChecked():
            knob_x = (sw_x + 2) if is_rtl else (sw_x + sw_w - knob_d - 2)
        else:
            knob_x = (sw_x + sw_w - knob_d - 2) if is_rtl else (sw_x + 2)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QRectF(knob_x, sw_y + 2, knob_d, knob_d))

        if self.text():
            painter.setPen(self.palette().windowText().color())
            if is_rtl:
                text_rect = QRectF(0, 0, sw_x - 7, self.height())
                align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            else:
                text_rect = QRectF(sw_x + sw_w + 7, 0, self.width() - sw_w - 11, self.height())
                align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            painter.drawText(text_rect, align, self.text())

        painter.end()


PRINTER_PALETTE = [
    "#10B981",  # Emerald
    "#6366F1",  # Indigo
    "#F59E0B",  # Amber
    "#06B6D4",  # Cyan
    "#EC4899",  # Pink
    "#8B5CF6",  # Violet
    "#F97316",  # Orange
    "#14B8A6",  # Teal
]


def printer_accent_color(printer_name: str, index: int = 0) -> str:
    """Return a consistent vibrant hex color for a given printer name across all views."""
    import hashlib

    cleaned = (printer_name or "").strip().lower()
    if cleaned:
        digest = hashlib.md5(cleaned.encode("utf-8")).digest()
        return PRINTER_PALETTE[digest[0] % len(PRINTER_PALETTE)]
    return PRINTER_PALETTE[index % len(PRINTER_PALETTE)]


def style_printer_list_item(item, index: int = 0, dark: bool = True) -> None:
    """Apply tinted background, colored printer icon, and crisp typography to a printer list item."""
    checked = item.checkState() == Qt.CheckState.Checked
    hex_col = printer_accent_color(item.text(), index)
    qc = QColor(hex_col)

    item.setIcon(svg_icon("printer", hex_col if checked else ("#64748B" if dark else "#94A3B8"), 15))
    f = item.font()
    f.setBold(checked)
    item.setFont(f)

    if checked:
        bg = QColor(qc.red(), qc.green(), qc.blue(), 42 if dark else 28)
        item.setBackground(QBrush(bg))
        fg = QColor(hex_col) if dark else qc.darker(135)
        item.setForeground(QBrush(fg))
    else:
        item.setBackground(QBrush(Qt.BrushStyle.NoBrush))
        item.setForeground(QBrush(QColor("#94A3B8" if dark else "#64748B")))


CATEGORY_BADGE_STYLES = {
    FileCategory.PDF: ("#EF4444", "rgba(239, 68, 68, 0.15)"),
    FileCategory.WORD: ("#3B82F6", "rgba(59, 130, 246, 0.15)"),
    FileCategory.POWERPOINT: ("#F97316", "rgba(249, 115, 22, 0.15)"),
    FileCategory.EXCEL: ("#10B981", "rgba(16, 185, 129, 0.15)"),
    FileCategory.IMAGE: ("#A855F7", "rgba(168, 85, 247, 0.15)"),
    FileCategory.TEXT: ("#06B6D4", "rgba(6, 182, 212, 0.15)"),
}

STATUS_BADGE_STYLES = {
    ItemStatus.READY: ("#6366F1", "rgba(99, 102, 241, 0.15)", "●"),
    ItemStatus.DONE: ("#10B981", "rgba(16, 185, 129, 0.16)", "✓"),
    ItemStatus.PRINTING: ("#F59E0B", "rgba(245, 158, 11, 0.18)", "◉"),
    ItemStatus.CONVERTING: ("#F59E0B", "rgba(245, 158, 11, 0.15)", "◌"),
    ItemStatus.SCANNING: ("#94A3B8", "rgba(148, 163, 184, 0.15)", "◌"),
    ItemStatus.SKIPPED: ("#64748B", "rgba(100, 116, 139, 0.15)", "—"),
    ItemStatus.ERROR: ("#EF4444", "rgba(239, 68, 68, 0.16)", "✕"),
}


def make_category_pill_widget(category: FileCategory) -> QWidget:
    fg, bg = CATEGORY_BADGE_STYLES.get(
        category, ("#64748B", "rgba(100, 116, 139, 0.15)")
    )
    wrap = QWidget()
    wrap.setStyleSheet("background: transparent;")
    lay = QHBoxLayout(wrap)
    lay.setContentsMargins(2, 2, 2, 2)
    lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

    lbl = QLabel(CATEGORY_LABELS_AR.get(category, "ملف"))
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lbl.setStyleSheet(
        f"background-color: {bg}; color: {fg}; border: 1px solid {fg}; "
        f"border-radius: 6px; padding: 0px 7px; font-size: 7.6pt; font-weight: 700;"
    )
    lay.addWidget(lbl)
    return wrap


def make_status_pill_widget(status: ItemStatus, error_msg: str = "") -> QWidget:
    fg, bg, sym = STATUS_BADGE_STYLES.get(
        status, ("#64748B", "rgba(100, 116, 139, 0.15)", "•")
    )
    wrap = QWidget()
    wrap.setStyleSheet("background: transparent;")
    lay = QHBoxLayout(wrap)
    lay.setContentsMargins(2, 2, 2, 2)
    lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

    txt = f"{sym} {STATUS_LABELS_AR.get(status, status.value)}"
    lbl = QLabel(txt)
    if error_msg:
        lbl.setToolTip(error_msg)
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lbl.setStyleSheet(
        f"background-color: {bg}; color: {fg}; "
        f"border-radius: 7px; padding: 1px 8px; font-size: 7.7pt; font-weight: 700;"
    )
    lay.addWidget(lbl)
    return wrap


class DropzoneHero(QFrame):
    """Compact commercial empty-state interactive dropzone."""

    addFilesClicked = pyqtSignal()
    addFolderClicked = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("DropzoneFrame")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(8)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        icon_circle = QLabel()
        icon_circle.setFixedSize(52, 52)
        icon_circle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_circle.setStyleSheet(
            "background-color: rgba(99, 102, 241, 0.15); "
            "border: 1px solid rgba(99, 102, 241, 0.45); border-radius: 26px;"
        )
        icon_circle.setPixmap(svg_pixmap("upload_cloud", "#818CF8", 24))
        lay.addWidget(icon_circle, alignment=Qt.AlignmentFlag.AlignCenter)

        headline = QLabel("اسحب ملفاتك أو مجلداتك وأفلتها هنا للبدء فوراً")
        headline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        headline.setStyleSheet("font-size: 11pt; font-weight: 800; background: transparent;")
        lay.addWidget(headline)

        sub = QLabel(
            "أو حدد الملفات في الويندوز واضغط كليك يمين ← طباعة عبر Printing All\n"
            "يفك البرنامج الملفات المضغوطة ويحسب الصفحات ويجهز المعاينة تلقائياً."
        )
        sub.setObjectName("PageSubtitle")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setStyleSheet("background: transparent;")
        lay.addWidget(sub)

        # Format chips row
        chips_row = QHBoxLayout()
        chips_row.setSpacing(6)
        chips_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for badge_txt, hex_c in (
            ("PDF", "#EF4444"),
            ("Word", "#3B82F6"),
            ("PowerPoint", "#F97316"),
            ("Excel", "#10B981"),
            ("الصور", "#A855F7"),
            ("ZIP / RAR / 7Z", "#F59E0B"),
        ):
            chip = QLabel(badge_txt)
            chip.setStyleSheet(
                f"background-color: rgba(148, 163, 184, 0.10); color: {hex_c}; "
                f"border: 1px solid {hex_c}; border-radius: 6px; "
                f"padding: 1px 8px; font-size: 7.7pt; font-weight: 700;"
            )
            chips_row.addWidget(chip)
        lay.addLayout(chips_row)

        lay.addSpacing(3)

        btns_row = QHBoxLayout()
        btns_row.setSpacing(8)
        btns_row.setAlignment(Qt.AlignmentFlag.AlignCenter)

        btn_files = QPushButton(" اختيار ملفات أو أرشيفات")
        btn_files.setObjectName("AccentBtn")
        btn_files.setIcon(svg_icon("plus", "#FFFFFF", 14))
        btn_files.setMinimumWidth(155)
        btn_files.clicked.connect(self.addFilesClicked.emit)

        btn_folder = QPushButton(" إضافة مجلد كامل")
        btn_folder.setIcon(svg_icon("folder_plus", "#818CF8", 14))
        btn_folder.setMinimumWidth(135)
        btn_folder.clicked.connect(self.addFolderClicked.emit)

        btns_row.addWidget(btn_files)
        btns_row.addWidget(btn_folder)
        lay.addLayout(btns_row)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.addFilesClicked.emit()
        super().mousePressEvent(event)


class StatMetricCard(QFrame):
    """Compact executive analytics metric card."""

    def __init__(
        self,
        title: str,
        icon_name: str,
        accent_hex: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(11, 9, 11, 9)
        lay.setSpacing(9)

        badge = QLabel()
        badge.setFixedSize(34, 34)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            f"background-color: rgba(99, 102, 241, 0.12); "
            f"border: 1px solid {accent_hex}; border-radius: 9px;"
        )
        badge.setPixmap(svg_pixmap(icon_name, accent_hex, 17))
        lay.addWidget(badge)

        col = QVBoxLayout()
        col.setSpacing(0)
        self.val_lbl = QLabel("0")
        self.val_lbl.setStyleSheet(f"font-size: 12pt; font-weight: 800; color: {accent_hex};")
        cap_lbl = QLabel(title)
        cap_lbl.setObjectName("KpiCaption")
        col.addWidget(self.val_lbl)
        col.addWidget(cap_lbl)
        lay.addLayout(col, 1)

    def set_value(self, text: str) -> None:
        self.val_lbl.setText(text)


class SubscriptionPage(QWidget):
    """Live Cloud Subscriber Profile, Remaining Duration, Support Contacts & Logout View."""

    licenseChanged = pyqtSignal()
    logoutRequested = pyqtSignal()

    def __init__(
        self,
        license_mgr: LicenseManager,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.license_mgr = license_mgr

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        body = QWidget()
        body.setObjectName("ScrollBody")
        scroll.setWidget(body)
        root = QVBoxLayout(body)
        root.setContentsMargins(4, 2, 4, 8)
        root.setSpacing(10)

        # 1. Hero Live Subscriber Profile Banner
        hero = QFrame()
        hero.setObjectName("HeroSubCard")
        h_lay = QVBoxLayout(hero)
        h_lay.setContentsMargins(16, 14, 16, 14)
        h_lay.setSpacing(8)

        top_line = QHBoxLayout()
        crown_lbl = QLabel()
        crown_lbl.setPixmap(svg_pixmap("crown", "#FBBF24", 20))
        top_line.addWidget(crown_lbl)

        self.plan_title_lbl = QLabel()
        self.plan_title_lbl.setStyleSheet(
            "color: #FFFFFF; font-size: 12pt; font-weight: 800; background: transparent;"
        )
        top_line.addWidget(self.plan_title_lbl)

        self.status_badge_lbl = QLabel("● متصل بالسيرفر — اشتراك نشط")
        self.status_badge_lbl.setStyleSheet(
            "background-color: rgba(16, 185, 129, 0.22); color: #34D399; "
            "border: 1px solid #10B981; border-radius: 8px; padding: 1px 9px; font-size: 8pt; font-weight: 700;"
        )
        top_line.addWidget(self.status_badge_lbl)
        top_line.addStretch()

        dev_btn = QPushButton(f" بصمة الجهاز: {self.license_mgr.device_id}")
        dev_btn.setIcon(svg_icon("copy", "#E2E8F0", 13))
        dev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        dev_btn.setStyleSheet(
            "background-color: rgba(255,255,255,0.10); color: #F8FAFC; font-size: 8pt; "
            "border: 1px solid rgba(255,255,255,0.22); border-radius: 7px; padding: 4px 9px;"
        )
        dev_btn.clicked.connect(self._copy_device_id)
        top_line.addWidget(dev_btn)
        h_lay.addLayout(top_line)

        self.customer_info_lbl = QLabel()
        self.customer_info_lbl.setWordWrap(True)
        self.customer_info_lbl.setStyleSheet(
            "color: #E2E8F0; font-size: 8.8pt; font-weight: 600; background: transparent;"
        )
        h_lay.addWidget(self.customer_info_lbl)

        prog_row = QHBoxLayout()
        self.days_lbl = QLabel()
        self.days_lbl.setStyleSheet(
            "color: #FBBF24; font-weight: 800; font-size: 8.6pt; background: transparent;"
        )
        self.days_bar = QProgressBar()
        self.days_bar.setRange(0, 100)
        prog_row.addWidget(self.days_lbl)
        prog_row.addWidget(self.days_bar, 1)
        h_lay.addLayout(prog_row)

        root.addWidget(hero)

        # 2. Two-Column Cards: Live Session Management + Official Contact & Renewal Numbers
        grid = QGridLayout()
        grid.setSpacing(10)

        # Card A: Subscriber Account & Live Server Sync
        acct_card = QFrame()
        acct_card.setObjectName("Card")
        a_lay = QVBoxLayout(acct_card)
        a_lay.setContentsMargins(15, 13, 15, 13)
        a_lay.setSpacing(8)

        a_hdr = QHBoxLayout()
        a_icon = QLabel()
        a_icon.setPixmap(svg_pixmap("shield_check", "#6366F1", 19))
        a_hdr.addWidget(a_icon)
        a_title = QLabel("بيانات المشترك وحالة الجلسة السحابية")
        a_title.setObjectName("SectionHeader")
        a_hdr.addWidget(a_title)
        a_hdr.addStretch()
        a_lay.addLayout(a_hdr)

        self.account_details_lbl = QLabel()
        self.account_details_lbl.setWordWrap(True)
        self.account_details_lbl.setStyleSheet("line-height: 1.6; font-size: 8.6pt;")
        a_lay.addWidget(self.account_details_lbl)

        a_lay.addStretch()

        btns_row = QHBoxLayout()
        btns_row.setSpacing(8)
        sync_btn = QPushButton(" تحديث الاشتراك الآن")
        sync_btn.setObjectName("AccentBtn")
        sync_btn.setIcon(svg_icon("refresh", "#FFFFFF", 14))
        sync_btn.clicked.connect(self._on_sync_now)
        btns_row.addWidget(sync_btn, 1)

        logout_btn = QPushButton(" تسجيل الخروج")
        logout_btn.setObjectName("DangerBtn")
        logout_btn.setIcon(svg_icon("x", "#EF4444", 13))
        logout_btn.clicked.connect(self.logoutRequested.emit)
        btns_row.addWidget(logout_btn)
        a_lay.addLayout(btns_row)

        # Card B: Support, Renewal & Contact Numbers (Live from Server)
        contact_card = QFrame()
        contact_card.setObjectName("Card")
        c_lay = QVBoxLayout(contact_card)
        c_lay.setContentsMargins(15, 13, 15, 13)
        c_lay.setSpacing(8)

        c_hdr = QHBoxLayout()
        c_icon = QLabel()
        c_icon.setPixmap(svg_pixmap("zap", "#10B981", 19))
        c_hdr.addWidget(c_icon)
        c_title = QLabel("أرقام التواصل وتجديد الباقة")
        c_title.setObjectName("SectionHeader")
        c_hdr.addWidget(c_title)
        c_hdr.addStretch()
        c_lay.addLayout(c_hdr)

        self.contact_details_lbl = QLabel()
        self.contact_details_lbl.setWordWrap(True)
        self.contact_details_lbl.setStyleSheet("line-height: 1.6; font-size: 8.6pt;")
        c_lay.addWidget(self.contact_details_lbl)

        c_lay.addStretch()

        c_btns = QHBoxLayout()
        c_btns.setSpacing(8)
        wa_btn = QPushButton(" تجديد أو تواصل عبر واتساب")
        wa_btn.setObjectName("PrintCtaBtn")
        wa_btn.setStyleSheet("font-size: 8.5pt; padding: 6px 12px;")
        wa_btn.clicked.connect(self._open_whatsapp)
        c_btns.addWidget(wa_btn, 1)

        site_btn = QPushButton(" موقع الباقات")
        site_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(self.license_mgr.server_url))
        )
        c_btns.addWidget(site_btn)
        c_lay.addLayout(c_btns)

        grid.addWidget(acct_card, 0, 0)
        grid.addWidget(contact_card, 0, 1)
        root.addLayout(grid)

        # 3. Security Notice Card
        sec_card = QFrame()
        sec_card.setObjectName("Card")
        s_lay = QVBoxLayout(sec_card)
        s_lay.setContentsMargins(15, 11, 15, 11)
        s_lay.setSpacing(4)
        s_title = QLabel("🛡 نظام الحماية السحابي المفعّل")
        s_title.setObjectName("SectionHeader")
        s_lay.addWidget(s_title)
        s_note = QLabel(
            "• هذا الحساب مرخّص ومربوط ببصمة هذا الجهاز فقط ولا يعمل بدون اتصال بالإنترنت.\n"
            "• أي محاولة للتلاعب بتاريخ الجهاز أو مشاركة بيانات الدخول على أجهزة غير مصرحة تؤدي لحظر الحساب تلقائياً."
        )
        s_note.setObjectName("PageSubtitle")
        s_note.setWordWrap(True)
        s_lay.addWidget(s_note)
        root.addWidget(sec_card)
        root.addStretch()

        self.refresh_view()

    def refresh_view(self) -> None:
        p = self.license_mgr.profile
        c = self.license_mgr.contact
        self.plan_title_lbl.setText(p.plan_label_ar or "اشتراك نشط")
        biz = f" ({p.business_name})" if p.business_name else ""
        self.customer_info_lbl.setText(
            f"المشترك: {p.full_name or p.username}{biz}   |   "
            f"اسم المستخدم: {p.username}   |   صالح حتى: {p.expires_at[:16]}"
        )

        total_span = 4 if p.plan_type == "trial_4d" else (30 if p.plan_type == "monthly" else 365)
        pct = min(100, max(3, int(((p.remaining_days + p.remaining_hours / 24.0) / max(1, total_span)) * 100)))
        self.days_lbl.setText(
            f"المتبقي في الاشتراك: {p.remaining_days} يوم و {p.remaining_hours} ساعة"
        )
        self.days_bar.setValue(pct)

        self.account_details_lbl.setText(
            f"👤 الاسم المسجل: {p.full_name or '—'}\n"
            f"🏢 الجهة / المكتبة: {p.business_name or '—'}\n"
            f"📱 رقم الهاتف: {p.phone or '—'}   |   📍 المحافظة: {p.city or '—'}\n"
            f"🖥 الحد الأقصى للأجهزة: {p.max_devices} جهاز   |   🌐 الاتصال: خادم الاشتراكات الرسمي (متصل)"
        )

        self.contact_details_lbl.setText(
            f"💬 واتساب الإدارة: {c.whatsapp_number}\n"
            f"📞 هاتف الدعم والمبيعات: {c.support_phone}\n"
            f"💳 الدفع والتجديد: {c.payment_wallet}\n"
            f"📦 الباقات: الشهري ({c.price_monthly}) — السنوي ({c.price_yearly})"
        )

    def _copy_device_id(self) -> None:
        QApplication.clipboard().setText(self.license_mgr.device_id)
        QMessageBox.information(
            self,
            "تم النسخ",
            f"تم نسخ بصمة الجهاز إلى الحافظة:\n{self.license_mgr.device_id}",
        )

    def _on_sync_now(self) -> None:
        ok, _code, msg = self.license_mgr.heartbeat_online()
        if ok:
            self.refresh_view()
            self.licenseChanged.emit()
            QMessageBox.information(
                self, "مزامنة الاشتراك", "تم تحديث بيانات الاشتراك من السيرفر بنجاح!"
            )
        else:
            QMessageBox.warning(self, "تنبيه الاشتراك", msg)
            self.licenseChanged.emit()

    def _open_whatsapp(self) -> None:
        wa = self.license_mgr.contact.whatsapp_wa_digits
        p = self.license_mgr.profile
        txt = f"السلام عليكم، المشترك ({p.full_name} - يوزر: {p.username}) أرغب في تجديد/ترقية اشتراكي في Printing All Pro"
        QDesktopServices.openUrl(QUrl(f"https://wa.me/{wa}?text={txt}"))


class HistoryAnalyticsPage(QWidget):
    """Print History & Revenue Analytics View for Offices and Print Shops."""

    def __init__(
        self,
        history_store: PrintHistoryStore,
        settings: PrintSettings,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.history_store = history_store
        self.settings = settings

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 4, 6, 8)
        root.setSpacing(12)

        # KPI Cards Row
        kpis = QHBoxLayout()
        kpis.setSpacing(12)
        self.card_today = StatMetricCard("عمليات الطباعة اليوم", "zap", "#6366F1")
        self.card_files = StatMetricCard("إجمالي الملفات المنجزة", "layers", "#3B82F6")
        self.card_sheets = StatMetricCard("إجمالي الورق المطبوع", "printer", "#F59E0B")
        self.card_rev = StatMetricCard("إجمالي الإيرادات التقديرية", "bar_chart", "#10B981")
        kpis.addWidget(self.card_today)
        kpis.addWidget(self.card_files)
        kpis.addWidget(self.card_sheets)
        kpis.addWidget(self.card_rev)
        root.addLayout(kpis)

        # Table Card
        t_card = QFrame()
        t_card.setObjectName("Card")
        t_lay = QVBoxLayout(t_card)
        t_lay.setContentsMargins(16, 14, 16, 14)
        t_lay.setSpacing(10)

        hdr = QHBoxLayout()
        title = QLabel("سجل عمليات الطباعة والتصدير السابقة")
        title.setObjectName("SectionHeader")
        hdr.addWidget(title)
        hdr.addStretch()

        clear_btn = QPushButton("  تصفير السجل")
        clear_btn.setObjectName("DangerBtn")
        clear_btn.setIcon(svg_icon("trash", "#EF4444", 15))
        clear_btn.clicked.connect(self._on_clear)
        hdr.addWidget(clear_btn)
        t_lay.addLayout(hdr)

        self.table = QTableWidget(0, 7)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.setHorizontalHeaderLabels(
            [
                "التاريخ والوقت",
                "العملية",
                "الطابعة",
                "الملفات",
                "الصفحات",
                "الورق الفعلي",
                "التكلفة / الإيراد",
            ]
        )
        th = self.table.horizontalHeader()
        th.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        t_lay.addWidget(self.table, 1)

        root.addWidget(t_card, 1)
        self.refresh_view()

    def refresh_view(self) -> None:
        stats = self.history_store.summary_stats()
        cur = self.settings.currency_label
        self.card_today.set_value(str(stats["today_jobs"]))
        self.card_files.set_value(str(stats["total_files"]))
        self.card_sheets.set_value(str(stats["total_sheets"]))
        self.card_rev.set_value(f"{stats['total_revenue']:.2f} {cur}")

        entries = self.history_store.entries
        self.table.setRowCount(len(entries))
        for r, e in enumerate(entries):
            vals = [
                e.timestamp,
                e.job_type,
                e.printer_name,
                str(e.files_count),
                str(e.total_pages),
                str(e.physical_sheets),
                f"{e.estimated_cost:.2f} {e.currency}",
            ]
            for c_idx, v in enumerate(vals):
                cell = QTableWidgetItem(v)
                cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(r, c_idx, cell)

    def _on_clear(self) -> None:
        if not self.history_store.entries:
            return
        ans = QMessageBox.question(
            self,
            "تصفير السجل",
            "هل أنت متأكد من مسح سجل عمليات الطباعة والإحصائيات بالكامل؟",
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.history_store.clear()
            self.refresh_view()


class SystemSettingsPage(QWidget):
    """Dedicated System Integration, Pricing Defaults & Preferences View."""

    settingsUpdated = pyqtSignal()
    checkUpdatesRequested = pyqtSignal()

    def __init__(
        self,
        settings: PrintSettings,
        on_save_callback: Callable[[], None],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.on_save_callback = on_save_callback

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        body = QWidget()
        body.setObjectName("ScrollBody")
        scroll.setWidget(body)

        root = QVBoxLayout(body)
        root.setContentsMargins(4, 2, 4, 8)
        root.setSpacing(10)

        # 1. Windows Explorer Integration Card
        win_card = QFrame()
        win_card.setObjectName("Card")
        w_lay = QVBoxLayout(win_card)
        w_lay.setContentsMargins(15, 12, 15, 12)
        w_lay.setSpacing(8)

        w_title = QLabel("الدمج الذكي مع نظام الويندوز")
        w_title.setObjectName("SectionHeader")
        w_lay.addWidget(w_title)

        ctx_row = QHBoxLayout()
        ctx_info = QVBoxLayout()
        ctx_lbl = QLabel("إضافة (طباعة عبر Printing All) في قائمة كليك يمين الويندوز و Send To")
        ctx_lbl.setStyleSheet("font-weight: 700;")
        ctx_sub = QLabel(
            "يتيح تحديد أي مجموعة ملفات أو مجلدات في الويندوز وإرسالها مباشرة لطابور الطباعة بنافذة واحدة."
        )
        ctx_sub.setObjectName("PageSubtitle")
        ctx_info.addWidget(ctx_lbl)
        ctx_info.addWidget(ctx_sub)
        ctx_row.addLayout(ctx_info, 1)

        self.ctx_toggle = ToggleSwitch()
        self.ctx_toggle.setChecked(is_context_menu_installed())
        self.ctx_toggle.clicked.connect(self._on_toggle_context_menu)
        ctx_row.addWidget(self.ctx_toggle)
        w_lay.addLayout(ctx_row)

        desk_row = QHBoxLayout()
        desk_lbl = QLabel("إنشاء أيقونة اختصار سريعة للبرنامج على سطح المكتب")
        desk_lbl.setStyleSheet("font-weight: 600;")
        desk_row.addWidget(desk_lbl, 1)
        desk_btn = QPushButton("  إنشاء اختصار سطح المكتب")
        desk_btn.setIcon(svg_icon("monitor", "#818CF8", 16))
        desk_btn.clicked.connect(self._on_desktop_shortcut)
        desk_row.addWidget(desk_btn)
        w_lay.addLayout(desk_row)

        root.addWidget(win_card)

        # 2. Commercial Dual Pricing Card (B&W vs Color!)
        price_card = QFrame()
        price_card.setObjectName("Card")
        p_lay = QVBoxLayout(price_card)
        p_lay.setContentsMargins(15, 12, 15, 12)
        p_lay.setSpacing(8)

        p_title = QLabel("إعدادات تسعير الطباعة (للمكتبات ومراكز الخدمات)")
        p_title.setObjectName("SectionHeader")
        p_lay.addWidget(p_title)

        p_sub = QLabel(
            "يتم تحديث التكلفة التقديرية أسفل شاشة الطباعة تلقائياً حسب اختيارك لنظام (أبيض وأسود) أو (ألوان)."
        )
        p_sub.setObjectName("PageSubtitle")
        p_lay.addWidget(p_sub)

        p_grid = QGridLayout()
        p_grid.setSpacing(12)

        self.bw_spin = QDoubleSpinBox()
        self.bw_spin.setRange(0.0, 10000.0)
        self.bw_spin.setDecimals(2)
        self.bw_spin.setSingleStep(0.25)
        self.bw_spin.setValue(self.settings.price_bw)
        self.bw_spin.valueChanged.connect(self._save_pricing)

        self.color_spin = QDoubleSpinBox()
        self.color_spin.setRange(0.0, 10000.0)
        self.color_spin.setDecimals(2)
        self.color_spin.setSingleStep(0.50)
        self.color_spin.setValue(self.settings.price_color)
        self.color_spin.valueChanged.connect(self._save_pricing)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("حساب السعر لكل وجه مطبوع", False)
        self.mode_combo.addItem("حساب السعر لكل ورقة فعلية", True)
        idx = self.mode_combo.findData(self.settings.price_by_sheet)
        if idx >= 0:
            self.mode_combo.setCurrentIndex(idx)
        self.mode_combo.currentIndexChanged.connect(self._save_pricing)

        self.cur_combo = QComboBox()
        for cur in ("ج.م", "ر.س", "د.إ", "د.ك", "$"):
            self.cur_combo.addItem(cur, cur)
        c_idx = self.cur_combo.findData(self.settings.currency_label)
        if c_idx >= 0:
            self.cur_combo.setCurrentIndex(c_idx)
        self.cur_combo.currentIndexChanged.connect(self._save_pricing)

        p_grid.addWidget(QLabel("سعر الأبيض والأسود:"), 0, 0)
        p_grid.addWidget(self.bw_spin, 0, 1)
        p_grid.addWidget(QLabel("سعر الطباعة الألوان:"), 0, 2)
        p_grid.addWidget(self.color_spin, 0, 3)

        p_grid.addWidget(QLabel("وحدة المحاسبة:"), 1, 0)
        p_grid.addWidget(self.mode_combo, 1, 1)
        p_grid.addWidget(QLabel("العملة المعروضة:"), 1, 2)
        p_grid.addWidget(self.cur_combo, 1, 3)

        p_lay.addLayout(p_grid)
        root.addWidget(price_card)

        # 3. App Version & Auto-Update Card
        from .. import __version__ as app_version

        upd_card = QFrame()
        upd_card.setObjectName("Card")
        u_lay = QVBoxLayout(upd_card)
        u_lay.setContentsMargins(15, 12, 15, 12)
        u_lay.setSpacing(6)

        u_title = QLabel("التحديثات وإصدار البرنامج")
        u_title.setObjectName("SectionHeader")
        u_lay.addWidget(u_title)

        u_row = QHBoxLayout()
        u_info = QVBoxLayout()
        u_ver_lbl = QLabel(f"الإصدار المثبت حالياً: v{app_version}")
        u_ver_lbl.setStyleSheet("font-weight: 700;")
        self.update_status_lbl = QLabel("يتم فحص التحديثات تلقائياً من سيرفر الموقع عند التشغيل.")
        self.update_status_lbl.setObjectName("PageSubtitle")
        u_info.addWidget(u_ver_lbl)
        u_info.addWidget(self.update_status_lbl)
        u_row.addLayout(u_info, 1)

        self.check_upd_btn = QPushButton("  فحص التحديثات الآن")
        self.check_upd_btn.setObjectName("AccentBtn")
        self.check_upd_btn.setIcon(svg_icon("download", "#FFFFFF", 16))
        self.check_upd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check_upd_btn.clicked.connect(self.checkUpdatesRequested.emit)
        u_row.addWidget(self.check_upd_btn)
        u_lay.addLayout(u_row)

        root.addWidget(upd_card)
        root.addStretch()

    def set_update_status(self, text: str) -> None:
        self.update_status_lbl.setText(text)

    def sync_from_settings(self) -> None:
        self.ctx_toggle.setChecked(is_context_menu_installed())
        for w in (self.bw_spin, self.color_spin, self.mode_combo, self.cur_combo):
            w.blockSignals(True)
        self.bw_spin.setValue(self.settings.price_bw)
        self.color_spin.setValue(self.settings.price_color)
        idx = self.mode_combo.findData(self.settings.price_by_sheet)
        if idx >= 0:
            self.mode_combo.setCurrentIndex(idx)
        c_idx = self.cur_combo.findData(self.settings.currency_label)
        if c_idx >= 0:
            self.cur_combo.setCurrentIndex(c_idx)
        for w in (self.bw_spin, self.color_spin, self.mode_combo, self.cur_combo):
            w.blockSignals(False)

    def _on_toggle_context_menu(self, checked: bool) -> None:
        if checked:
            ok, msg = install_windows_integration()
        else:
            ok, msg = uninstall_windows_integration()
        self.ctx_toggle.setChecked(is_context_menu_installed())
        self.settingsUpdated.emit()
        if ok:
            QMessageBox.information(self, "دمج الويندوز", msg)
        else:
            QMessageBox.warning(self, "تنبيه", msg)

    def _on_desktop_shortcut(self) -> None:
        ok, msg = create_desktop_shortcut()
        if ok:
            QMessageBox.information(self, "اختصار سطح المكتب", msg)
        else:
            QMessageBox.warning(self, "تنبيه", msg)

    def _save_pricing(self) -> None:
        self.settings.price_bw = self.bw_spin.value()
        self.settings.price_color = self.color_spin.value()
        self.settings.price_per_unit = self.settings.active_unit_price()
        self.settings.price_by_sheet = bool(self.mode_combo.currentData())
        self.settings.currency_label = str(self.cur_combo.currentData())
        self.on_save_callback()
        self.settingsUpdated.emit()
