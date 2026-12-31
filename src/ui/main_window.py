from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from dataclasses import replace

from ..qt_compat import QAction, QtCore, QtGui, QtWidgets

QSize = QtCore.QSize
Qt = QtCore.Qt
QThread = QtCore.QThread
QTimer = QtCore.QTimer
QUrl = QtCore.QUrl
pyqtSignal = QtCore.pyqtSignal
QDesktopServices = QtGui.QDesktopServices
QBrush = QtGui.QBrush
QColor = QtGui.QColor
QDragEnterEvent = QtGui.QDragEnterEvent
QDropEvent = QtGui.QDropEvent
QGuiApplication = QtGui.QGuiApplication
QIcon = QtGui.QIcon
QPixmap = QtGui.QPixmap
QAbstractItemView = QtWidgets.QAbstractItemView
QApplication = QtWidgets.QApplication
QComboBox = QtWidgets.QComboBox
QDialog = QtWidgets.QDialog
QDoubleSpinBox = QtWidgets.QDoubleSpinBox
QFileDialog = QtWidgets.QFileDialog
QFrame = QtWidgets.QFrame
QGridLayout = QtWidgets.QGridLayout
QHBoxLayout = QtWidgets.QHBoxLayout
QHeaderView = QtWidgets.QHeaderView
QLabel = QtWidgets.QLabel
QListWidget = QtWidgets.QListWidget
QListWidgetItem = QtWidgets.QListWidgetItem
QMainWindow = QtWidgets.QMainWindow
QMenu = QtWidgets.QMenu
QMessageBox = QtWidgets.QMessageBox
QProgressBar = QtWidgets.QProgressBar
QPushButton = QtWidgets.QPushButton
QScrollArea = QtWidgets.QScrollArea
QSpinBox = QtWidgets.QSpinBox
QSplitter = QtWidgets.QSplitter
QStackedWidget = QtWidgets.QStackedWidget
QTableWidget = QtWidgets.QTableWidget
QTableWidgetItem = QtWidgets.QTableWidgetItem
QVBoxLayout = QtWidgets.QVBoxLayout
QWidget = QtWidgets.QWidget

from .. import __version__
from ..archive_helper import expand_input_paths, natural_sort_key
from ..converter import QueueScannerWorker
from ..history import PrintHistoryStore
from ..licensing import LicenseManager
from ..updater import UpdateCheckResult, UpdateManager, is_newer_version
from ..models import (
    FileCategory,
    ItemStatus,
    PrintItem,
    PrintSettings,
    calculate_queue_totals,
)
from ..print_engine import PrintBatchWorker, list_installed_printers
from ..windows_integration import (
    ensure_app_icon,
    get_bundle_root,
    get_project_root,
    get_user_data_dir,
    install_windows_integration,
    is_context_menu_installed,
    open_printer_properties,
)
from .components import (
    DropzoneHero,
    HistoryAnalyticsPage,
    SegmentedControl,
    SubscriptionPage,
    SystemSettingsPage,
    ToggleSwitch,
    make_category_pill_widget,
    make_status_pill_widget,
    printer_accent_color,
    style_printer_list_item,
)
from .cover_a3_page import COVER_EXTENSIONS, CoverA3StudioPage
from .icons import load_bundled_arabic_font, svg_icon, svg_pixmap
from .id_card_page import IMAGE_EXTENSIONS, IdCardStudioPage
from .margin_dialog import InteractiveMarginStudioDialog
from .preview_widget import FullPreviewDialog, MiniPreviewCard
from .styles import build_stylesheet
from .update_dialog import UpdateCheckWorker, UpdateDialog

COL_ENABLED = 0
COL_INDEX = 1
COL_NAME = 2
COL_TYPE = 3
COL_PAGES = 4
COL_RANGE = 5
COL_COPIES = 6
COL_PRINTER = 7
COL_STATUS = 8


class _HeartbeatWorker(QThread):
    heartbeatResult = pyqtSignal(bool, str, str)

    def __init__(self, license_mgr: LicenseManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.license_mgr = license_mgr

    def run(self) -> None:
        ok, code, msg = self.license_mgr.heartbeat_online(timeout=4.5)
        self.heartbeatResult.emit(ok, code, msg)


class MainWindow(QMainWindow):
    sessionRevoked = pyqtSignal(str)  # emits reason when banned, expired, offline, or logged out

    def __init__(
        self,
        initial_paths: Optional[List[str]] = None,
        font_family: Optional[str] = None,
        license_mgr: Optional[LicenseManager] = None,
    ) -> None:
        super().__init__()
        self.font_family = font_family or load_bundled_arabic_font()
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setWindowTitle("Printing All Pro — نظام الطباعة المجمّعة الذكي")
        self.setMinimumSize(880, 540)
        self._fit_window_to_screen()
        self.setAcceptDrops(True)

        self.project_root = get_bundle_root()
        self.data_dir = get_user_data_dir()
        ico_path = ensure_app_icon()
        if ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        self.config_path = self.data_dir / "config.json"
        self.settings = PrintSettings.load(self.config_path)
        self.license_mgr = license_mgr or LicenseManager(
            self.data_dir / "client_auth.json"
        )
        self.updater = UpdateManager(self.license_mgr)
        self.history_store = PrintHistoryStore(self.data_dir / "print_history.json")

        self.items: List[PrintItem] = []
        self.items_by_id: Dict[str, PrintItem] = {}
        self._updating_table = False
        self._scanner_worker: Optional[QueueScannerWorker] = None
        self._active_workers: List[PrintBatchWorker] = []
        self._installed_printers: List[str] = []
        self._hb_worker: Optional[_HeartbeatWorker] = None
        self._upd_worker: Optional[UpdateCheckWorker] = None
        self._manual_upd_check: bool = False
        self._latest_update_result: Optional[UpdateCheckResult] = None
        self._dismissed_update_version: str = ""
        self._offline_strikes: int = 0
        self._revoking: bool = False
        self._is_paused = False
        self._nav_buttons: List[Tuple[QPushButton, str]] = []

        self._build_ui()
        self._apply_theme()
        self._apply_always_on_top(initial=True)
        self._refresh_printers(initial=True)
        self._load_settings_into_controls()
        self._refresh_rail_subscription_card()
        self._refresh_quick_integration_pill()
        self._update_summary()

        # Live Cloud Heartbeat Watcher (every 25 seconds)
        self._hb_timer = QTimer(self)
        self._hb_timer.setInterval(25_000)
        self._hb_timer.timeout.connect(self._trigger_background_heartbeat)
        if self.license_mgr.is_authenticated:
            self._hb_timer.start()

        # Silent update check shortly after launch
        QTimer.singleShot(2500, self._check_updates_silently)

        if initial_paths:
            self.enqueue_external_paths(initial_paths)

    def _fit_window_to_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            self.resize(1120, 660)
            return
        avail = screen.availableGeometry()
        target_w = max(880, min(1150, int(avail.width() * 0.88)))
        target_h = max(540, min(680, int(avail.height() * 0.88)))
        self.resize(target_w, target_h)
        cx = avail.x() + (avail.width() - target_w) // 2
        cy = avail.y() + (avail.height() - target_h) // 2
        self.move(max(avail.x(), cx), max(avail.y(), cy))

    # ------------------------------------------------------------------
    # Master Shell: Right Navigation Rail + Main Content Stack
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        shell = QHBoxLayout(central)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        # 1. Executive Dark Navigation Rail (Right side in RTL)
        rail = self._build_navigation_rail()
        shell.addWidget(rail)

        # 2. Content Workspace Area
        content_wrap = QWidget()
        c_lay = QVBoxLayout(content_wrap)
        c_lay.setContentsMargins(10, 8, 10, 8)
        c_lay.setSpacing(6)

        # Top Studio Header Bar
        top_bar = self._build_top_header()
        c_lay.addWidget(top_bar)

        # Multi-Page Stacked Views
        self.pages_stack = QStackedWidget()

        self.page_studio = self._build_print_studio_page()
        self.page_id_card = IdCardStudioPage(self)
        self.page_id_card.addMergedPdfToQueue.connect(
            self._on_add_merged_id_pdf_to_queue
        )
        self.page_id_card.printMergedPdfNow.connect(
            self._on_print_merged_id_pdf_now
        )
        self.page_cover_a3 = CoverA3StudioPage(self)
        self.page_cover_a3.addCoverPdfToQueue.connect(
            self._on_add_a3_cover_to_queue
        )
        self.page_cover_a3.printCoverPdfNow.connect(
            self._on_print_a3_cover_now
        )
        self.page_history = HistoryAnalyticsPage(
            self.history_store, self.settings, self
        )
        self.page_subscription = SubscriptionPage(self.license_mgr, self)
        self.page_subscription.licenseChanged.connect(
            self._on_subscription_manual_sync
        )
        self.page_subscription.logoutRequested.connect(self._on_user_logout)
        self.page_settings = SystemSettingsPage(
            self.settings,
            on_save_callback=lambda: self.settings.save(self.config_path),
            parent=self,
        )
        self.page_settings.settingsUpdated.connect(self._on_external_settings_updated)
        self.page_settings.checkUpdatesRequested.connect(self._on_manual_check_updates)

        self.pages_stack.addWidget(self.page_studio)       # 0
        self.pages_stack.addWidget(self.page_id_card)      # 1
        self.pages_stack.addWidget(self.page_cover_a3)     # 2
        self.pages_stack.addWidget(self.page_history)      # 3
        self.pages_stack.addWidget(self.page_subscription) # 4
        self.pages_stack.addWidget(self.page_settings)     # 5

        c_lay.addWidget(self.pages_stack, 1)
        shell.addWidget(content_wrap, 1)

        self._switch_nav_page(0)

    def _build_navigation_rail(self) -> QFrame:
        rail = QFrame()
        rail.setObjectName("NavRail")
        rail.setFixedWidth(186)

        lay = QVBoxLayout(rail)
        lay.setContentsMargins(10, 12, 10, 10)
        lay.setSpacing(5)

        # Brand Identity Block
        brand_row = QHBoxLayout()
        brand_row.setSpacing(7)

        logo_lbl = QLabel()
        logo_lbl.setFixedSize(30, 30)
        logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        png_logo = self.project_root / "assets" / "app_icon.png"
        if png_logo.exists():
            logo_lbl.setPixmap(
                QPixmap(str(png_logo)).scaled(
                    28,
                    28,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        else:
            logo_lbl.setPixmap(svg_pixmap("printer", "#818CF8", 20))
        brand_row.addWidget(logo_lbl)

        b_col = QVBoxLayout()
        b_col.setSpacing(0)
        t_row = QHBoxLayout()
        t_row.setSpacing(4)
        b_title = QLabel("Printing All")
        b_title.setObjectName("BrandTitle")
        pro_pill = QLabel("PRO")
        pro_pill.setObjectName("ProPill")
        t_row.addWidget(b_title)
        t_row.addWidget(pro_pill)
        t_row.addStretch()

        b_sub = QLabel("منصة الطباعة المجمّعة")
        b_sub.setObjectName("BrandSub")
        b_col.addLayout(t_row)
        b_col.addWidget(b_sub)
        brand_row.addLayout(b_col, 1)
        lay.addLayout(brand_row)

        lay.addSpacing(8)

        nav_items = [
            ("استوديو الطباعة", "layers", 0),
            ("دمج البطاقة الشخصية", "id_card", 1),
            ("أغلفة A3 وتظبيطها", "book_cover", 2),
            ("السجل والإيرادات", "bar_chart", 3),
            ("الاشتراك والترخيص", "crown", 4),
            ("الإعدادات والدمج", "sliders", 5),
        ]
        for label, icon_name, page_idx in nav_items:
            btn = QPushButton(f"  {label}")
            btn.setObjectName("NavBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setIconSize(QSize(16, 16))
            btn.clicked.connect(lambda _c=False, idx=page_idx: self._switch_nav_page(idx))
            lay.addWidget(btn)
            self._nav_buttons.append((btn, icon_name))

        lay.addStretch()

        # Subscription Quick Status Box inside Rail
        plan_box = QFrame()
        plan_box.setObjectName("RailPlanBox")
        p_lay = QVBoxLayout(plan_box)
        p_lay.setContentsMargins(9, 7, 9, 7)
        p_lay.setSpacing(2)

        p_top = QHBoxLayout()
        p_crown = QLabel()
        p_crown.setPixmap(svg_pixmap("crown", "#FBBF24", 13))
        p_top.addWidget(p_crown)
        self.rail_plan_lbl = QLabel("الباقة الاحترافية")
        self.rail_plan_lbl.setStyleSheet("color: #F8FAFC; font-weight: 700; font-size: 8.3pt;")
        p_top.addWidget(self.rail_plan_lbl)
        p_top.addStretch()
        p_lay.addLayout(p_top)

        self.rail_days_lbl = QLabel("● اشتراك نشط")
        self.rail_days_lbl.setStyleSheet("color: #34D399; font-size: 7.7pt; font-weight: 600;")
        p_lay.addWidget(self.rail_days_lbl)

        manage_sub_btn = QPushButton("إدارة الحساب والترخيص")
        manage_sub_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        manage_sub_btn.setStyleSheet(
            "background-color: rgba(99, 102, 241, 0.22); color: #C7D2FE; "
            "border: 1px solid rgba(99, 102, 241, 0.40); border-radius: 6px; "
            "padding: 3px 6px; font-size: 7.8pt; font-weight: 700;"
        )
        manage_sub_btn.clicked.connect(lambda: self._switch_nav_page(4))
        p_lay.addWidget(manage_sub_btn)
        lay.addWidget(plan_box)

        lay.addSpacing(4)

        # Bottom Rail Quick Utility Buttons (Theme + Pin)
        util_row = QHBoxLayout()
        util_row.setSpacing(5)

        self.theme_btn = QPushButton()
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.setStyleSheet(
            "background-color: rgba(255,255,255,0.06); color: #E2E8F0; "
            "border: 1px solid rgba(255,255,255,0.10); border-radius: 7px; padding: 4px 7px; font-size: 8pt;"
        )
        self.theme_btn.clicked.connect(self._on_toggle_theme)
        util_row.addWidget(self.theme_btn, 1)

        self.pin_btn = QPushButton()
        self.pin_btn.setCheckable(True)
        self.pin_btn.setChecked(self.settings.always_on_top)
        self.pin_btn.setToolTip("تثبيت النافذة فوق باقي البرامج دوماً")
        self.pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pin_btn.setFixedWidth(30)
        self.pin_btn.clicked.connect(self._on_toggle_pin)
        util_row.addWidget(self.pin_btn)

        lay.addLayout(util_row)
        return rail

    def _build_top_header(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("TopBarCard")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(12, 7, 12, 7)
        lay.setSpacing(8)

        t_col = QVBoxLayout()
        t_col.setSpacing(1)
        self.page_header_title = QLabel("استوديو الطباعة المجمّعة")
        self.page_header_title.setObjectName("PageTitle")
        self.page_header_sub = QLabel(
            "أضف ملفاتك أو اسحبها هنا لطباعتها بالترتيب مع معاينة فورية وحساب دقيق للورق والتكلفة"
        )
        self.page_header_sub.setObjectName("PageSubtitle")
        t_col.addWidget(self.page_header_title)
        t_col.addWidget(self.page_header_sub)
        lay.addLayout(t_col)
        lay.addStretch()

        self.update_pill_btn = QPushButton("  جلب التحديثات")
        self.update_pill_btn.setVisible(True)
        self.update_pill_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_pill_btn.setIcon(svg_icon("download", "#818CF8", 15))
        self.update_pill_btn.setToolTip("الاتصال بالسيرفر وفحص وجلب آخر تحديث للبرنامج")
        self.update_pill_btn.clicked.connect(self._on_update_pill_clicked)
        lay.addWidget(self.update_pill_btn)

        self.quick_ctx_btn = QPushButton()
        self.quick_ctx_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quick_ctx_btn.clicked.connect(self._on_quick_activate_context_menu)
        lay.addWidget(self.quick_ctx_btn)

        quick_add_btn = QPushButton("  إضافة ملفات سريعة")
        quick_add_btn.setObjectName("AccentBtn")
        quick_add_btn.setIcon(svg_icon("plus", "#FFFFFF", 16))
        quick_add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        quick_add_btn.clicked.connect(self._on_add_files)
        lay.addWidget(quick_add_btn)

        return bar

    def _switch_nav_page(self, index: int) -> None:
        self.pages_stack.setCurrentIndex(index)
        headers = [
            (
                "استوديو الطباعة المجمّعة",
                "أضف ملفات PDF و Office والصور والملفات المضغوطة لطباعتها بالترتيب بدقة عالية",
            ),
            (
                "استوديو دمج البطاقات والكارنيهات",
                "دمج وش وضهر البطاقة الشخصية في صفحة A4 واحدة بالمقاس الحقيقي مع استعدال الزوايا وتصفية الخلفية",
            ),
            (
                "استوديو طباعة أغلفة A3 وتظبيطها",
                "تجهيز أغلفة الكتب (وجه + كعب + ظهر) أو غلاف A3 كامل أو غلافين A4 مع حاسبة الكعب وإزاحة الدرج وتعديل الألوان",
            ),
            (
                "سجل الطباعة وإحصائيات الإيرادات",
                "متابعة يومية وشهرية لعدد الملفات المطبوعة، استهلاك الورق الفعلي، وإجمالي الإيرادات",
            ),
            (
                "إدارة الاشتراك والترخيص",
                "تفاصيل الباقة الحالية، معرّف الجهاز، وتفعيل الحساب أو مفاتيح الترخيص",
            ),
            (
                "إعدادات النظام والتسعير",
                "التحكم في دمج كليك يمين الويندوز وأسعار الطباعة للألوان والأبيض والأسود",
            ),
        ]
        if 0 <= index < len(headers):
            self.page_header_title.setText(headers[index][0])
            self.page_header_sub.setText(headers[index][1])

        if index == 2:
            self.page_cover_a3.sync_printers(
                self._installed_printers, self.settings.active_printers()
            )
        elif index == 3:
            self.page_history.refresh_view()
        elif index == 4:
            self.page_subscription.refresh_view()
        elif index == 5:
            self.page_settings.sync_from_settings()

        for i, (btn, icon_name) in enumerate(self._nav_buttons):
            active = i == index
            btn.setProperty("active", "true" if active else "false")
            btn.setIcon(
                svg_icon(icon_name, "#818CF8" if active else "#94A3B8", 19)
            )
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    # ------------------------------------------------------------------
    # Page 0: Print Studio (Queue + Segmented Inspector + Command Bar)
    # ------------------------------------------------------------------
    def _build_print_studio_page(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        queue_card = self._build_queue_card()
        inspector_panel = self._build_inspector_panel()

        splitter.addWidget(queue_card)
        splitter.addWidget(inspector_panel)
        inspector_panel.setMinimumWidth(250)
        inspector_panel.setMaximumWidth(288)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([720, 265])
        root.addWidget(splitter, 1)

        cmd_bar = self._build_bottom_command_bar()
        root.addWidget(cmd_bar)
        return page

    def _build_queue_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)

        # Sleek Compact Toolbar with SVG icons (fits even 900px-wide screens cleanly!)
        tb = QHBoxLayout()
        tb.setSpacing(3)

        btn_folder = QPushButton(" مجلد")
        btn_folder.setIcon(svg_icon("folder_plus", "#818CF8", 14))
        btn_folder.setToolTip("إضافة مجلد كامل بكل محتوياته")
        btn_folder.clicked.connect(self._on_add_folder)
        tb.addWidget(btn_folder)

        btn_up = QPushButton()
        btn_up.setObjectName("GhostToolBtn")
        btn_up.setIcon(svg_icon("arrow_up", "#94A3B8", 14))
        btn_up.setToolTip("تحريك الملف المحدد لأعلى")
        btn_up.clicked.connect(lambda: self._move_selected(-1))
        tb.addWidget(btn_up)

        btn_down = QPushButton()
        btn_down.setObjectName("GhostToolBtn")
        btn_down.setIcon(svg_icon("arrow_down", "#94A3B8", 14))
        btn_down.setToolTip("تحريك الملف المحدد لأسفل")
        btn_down.clicked.connect(lambda: self._move_selected(1))
        tb.addWidget(btn_down)

        btn_sort = QPushButton(" ترتيب")
        btn_sort.setObjectName("GhostToolBtn")
        btn_sort.setIcon(svg_icon("sort", "#94A3B8", 14))
        btn_sort.setToolTip("ترتيب الملفات أبجدياً ورقمياً (1، 2، 10)")
        btn_sort.clicked.connect(self._sort_queue_naturally)
        tb.addWidget(btn_sort)

        btn_prev = QPushButton(" معاينة")
        btn_prev.setObjectName("GhostToolBtn")
        btn_prev.setIcon(svg_icon("eye", "#818CF8", 14))
        btn_prev.setToolTip("معاينة الملف المحدد بالحجم الكامل")
        btn_prev.clicked.connect(self._open_selected_full_preview)
        tb.addWidget(btn_prev)

        btn_margins = QPushButton(" الهوامش")
        btn_margins.setObjectName("GhostToolBtn")
        btn_margins.setIcon(svg_icon("margins", "#F59E0B", 14))
        btn_margins.setToolTip("فتح استوديو ضبط الهوامش مع المعاينة التفاعلية الحية")
        btn_margins.clicked.connect(self._open_interactive_margin_studio)
        tb.addWidget(btn_margins)

        btn_id_merge = QPushButton(" بطاقة")
        btn_id_merge.setObjectName("GhostToolBtn")
        btn_id_merge.setIcon(svg_icon("id_card", "#10B981", 14))
        btn_id_merge.setToolTip(
            "فتح استوديو دمج البطاقة (أو دمج صورتين محددتين من الجدول كوش وضهر)"
        )
        btn_id_merge.clicked.connect(self._on_quick_merge_selected_as_id)
        tb.addWidget(btn_id_merge)

        tb.addStretch()

        btn_sel_all = QPushButton(" الكل")
        btn_sel_all.setObjectName("GhostToolBtn")
        btn_sel_all.setIcon(svg_icon("check_square", "#94A3B8", 14))
        btn_sel_all.setToolTip("تحديد أو إلغاء تحديد كل الملفات")
        btn_sel_all.clicked.connect(self._toggle_select_all)
        tb.addWidget(btn_sel_all)

        btn_clear_done = QPushButton(" المكتمل")
        btn_clear_done.setObjectName("GhostToolBtn")
        btn_clear_done.setIcon(svg_icon("check_circle", "#10B981", 14))
        btn_clear_done.setToolTip("إخفاء الملفات التي اكتملت طباعتها")
        btn_clear_done.clicked.connect(self._clear_completed_items)
        tb.addWidget(btn_clear_done)

        btn_del = QPushButton(" حذف")
        btn_del.setObjectName("GhostToolBtn")
        btn_del.setIcon(svg_icon("trash", "#EF4444", 14))
        btn_del.setToolTip("حذف الصفوف المحددة")
        btn_del.clicked.connect(self._remove_selected_rows)
        tb.addWidget(btn_del)

        btn_clear_all = QPushButton(" تفريغ")
        btn_clear_all.setObjectName("DangerBtn")
        btn_clear_all.setIcon(svg_icon("x", "#EF4444", 13))
        btn_clear_all.setToolTip("تفريغ قائمة الطباعة بالكامل")
        btn_clear_all.clicked.connect(self._clear_all_items)
        tb.addWidget(btn_clear_all)

        lay.addLayout(tb)

        # Stacked Queue Body: [0] Hero Empty Dropzone | [1] Modern Queue Table
        self.queue_stack = QStackedWidget()

        self.dropzone_hero = DropzoneHero(self)
        self.dropzone_hero.addFilesClicked.connect(self._on_add_files)
        self.dropzone_hero.addFolderClicked.connect(self._on_add_folder)
        self.queue_stack.addWidget(self.dropzone_hero)

        self.table = QTableWidget(0, 9)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_table_context_menu)
        self.table.setHorizontalHeaderLabels(
            [
                "✓",
                "#",
                "الملف",
                "الصيغة",
                "الصفحات",
                "نطاق الصفحات",
                "النسخ",
                "الطابعة",
                "الحالة",
            ]
        )

        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(COL_ENABLED, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(COL_INDEX, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(COL_TYPE, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(COL_PAGES, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(COL_RANGE, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(COL_COPIES, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(COL_PRINTER, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(COL_STATUS, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(COL_ENABLED, 32)
        self.table.setColumnWidth(COL_INDEX, 30)
        self.table.setColumnWidth(COL_TYPE, 84)
        self.table.setColumnWidth(COL_RANGE, 78)
        self.table.setColumnWidth(COL_COPIES, 48)
        self.table.setColumnWidth(COL_PRINTER, 108)
        self.table.setColumnWidth(COL_STATUS, 120)

        self.table.cellChanged.connect(self._on_table_cell_changed)
        self.table.itemSelectionChanged.connect(self._on_table_selection_changed)
        self.table.cellDoubleClicked.connect(self._on_table_double_clicked)

        self.queue_stack.addWidget(self.table)
        lay.addWidget(self.queue_stack, 1)
        return card

    def _build_inspector_panel(self) -> QWidget:
        panel = QWidget()
        v_lay = QVBoxLayout(panel)
        v_lay.setContentsMargins(0, 0, 0, 0)
        v_lay.setSpacing(6)

        insp_card = QFrame()
        insp_card.setObjectName("Card")
        card_wrap = QVBoxLayout(insp_card)
        card_wrap.setContentsMargins(2, 2, 2, 2)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("ScrollBody")
        s_lay = QVBoxLayout(inner)
        s_lay.setContentsMargins(9, 7, 9, 7)
        s_lay.setSpacing(5)

        # Header + Multi-Printer Selector
        hdr_row = QHBoxLayout()
        sec_lbl = QLabel("الطابعات المحددة")
        sec_lbl.setObjectName("SectionHeader")
        hdr_row.addWidget(sec_lbl)

        self.printers_count_badge = QLabel("0")
        self.printers_count_badge.setStyleSheet(
            "background-color: rgba(99, 102, 241, 0.18); color: #818CF8; "
            "border-radius: 6px; padding: 0px 6px; font-size: 7.4pt; font-weight: 700;"
        )
        hdr_row.addWidget(self.printers_count_badge)
        hdr_row.addStretch()

        toggle_all_p_btn = QPushButton()
        toggle_all_p_btn.setObjectName("GhostToolBtn")
        toggle_all_p_btn.setIcon(svg_icon("check_square", "#10B981", 14))
        toggle_all_p_btn.setToolTip("تحديد كل الطابعات أو الاكتفاء بطابعة واحدة")
        toggle_all_p_btn.clicked.connect(self._on_toggle_all_printers)
        hdr_row.addWidget(toggle_all_p_btn)

        ref_btn = QPushButton()
        ref_btn.setObjectName("GhostToolBtn")
        ref_btn.setIcon(svg_icon("refresh", "#94A3B8", 14))
        ref_btn.setToolTip("تحديث قائمة الطابعات")
        ref_btn.clicked.connect(lambda: self._refresh_printers(initial=False))
        hdr_row.addWidget(ref_btn)

        prop_btn = QPushButton()
        prop_btn.setObjectName("GhostToolBtn")
        prop_btn.setIcon(svg_icon("settings", "#818CF8", 14))
        prop_btn.setToolTip("فتح إعدادات أول طابعة محددة في الويندوز")
        prop_btn.clicked.connect(
            lambda: open_printer_properties(
                (self.settings.active_printers() or [""])[0]
            )
        )
        hdr_row.addWidget(prop_btn)
        s_lay.addLayout(hdr_row)

        self.printers_list = QListWidget()
        self.printers_list.setObjectName("PrintersList")
        self.printers_list.setMinimumHeight(74)
        self.printers_list.setMaximumHeight(118)
        self.printers_list.itemChanged.connect(self._on_printers_selection_changed)
        s_lay.addWidget(self.printers_list)

        self.multi_mode_seg = SegmentedControl(
            [
                ("توزيع ذكي (أسرع)", "distribute"),
                ("نفس الأمر للكل", "broadcast"),
            ],
            initial_value=self.settings.multi_printer_mode,
        )
        self.multi_mode_seg.valueChanged.connect(lambda _v: self._on_settings_ui_changed())
        s_lay.addWidget(self.multi_mode_seg)

        self.multi_mode_hint = QLabel("")
        self.multi_mode_hint.setWordWrap(True)
        self.multi_mode_hint.setStyleSheet("color: #94A3B8; font-size: 7.3pt;")
        self.multi_mode_hint.setVisible(False)
        s_lay.addWidget(self.multi_mode_hint)

        # Segmented Pill Controls
        s_lay.addWidget(self._field_caption("نظام الألوان"))
        self.color_seg = SegmentedControl(
            [("ألوان كاملة", "color"), ("أبيض وأسود", "grayscale")],
            initial_value=self.settings.color_mode,
        )
        self.color_seg.valueChanged.connect(lambda _v: self._on_settings_ui_changed())
        s_lay.addWidget(self.color_seg)

        s_lay.addWidget(self._field_caption("الطباعة على الوجهين (Duplex)"))
        self.duplex_seg = SegmentedControl(
            [
                ("وجه واحد", "simplex"),
                ("وجهين (كتاب)", "long_edge"),
                ("وجهين (مفكرة)", "short_edge"),
            ],
            initial_value=self.settings.duplex_mode,
        )
        self.duplex_seg.valueChanged.connect(lambda _v: self._on_settings_ui_changed())
        s_lay.addWidget(self.duplex_seg)

        s_lay.addWidget(self._field_caption("عدد الصفحات في الورقة (N-up)"))
        self.nup_seg = SegmentedControl(
            [("1 صفحة", 1), ("2 بورقة", 2), ("4 بورقة", 4)],
            initial_value=self.settings.pages_per_sheet,
        )
        self.nup_seg.valueChanged.connect(lambda _v: self._on_settings_ui_changed())
        s_lay.addWidget(self.nup_seg)

        s_lay.addWidget(self._field_caption("اتجاه الورق"))
        self.orient_seg = SegmentedControl(
            [("تلقائي ذكي", "auto"), ("عمودي", "portrait"), ("أفقي", "landscape")],
            initial_value=self.settings.orientation,
        )
        self.orient_seg.valueChanged.connect(lambda _v: self._on_settings_ui_changed())
        s_lay.addWidget(self.orient_seg)

        # Compact 2-column grid for Copies, Paper Size, Filter, Scale, DPI
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)

        self.copies_spin = QSpinBox()
        self.copies_spin.setRange(1, 999)
        self.copies_spin.valueChanged.connect(self._on_settings_ui_changed)

        self.paper_combo = QComboBox()
        for ps in ("A4", "A3", "A5", "Letter", "Legal"):
            self.paper_combo.addItem(ps, ps)
        self.paper_combo.currentIndexChanged.connect(self._on_settings_ui_changed)

        grid.addWidget(self._field_caption("عدد النسخ العام"), 0, 0)
        grid.addWidget(self._field_caption("حجم الورق"), 0, 1)
        grid.addWidget(self.copies_spin, 1, 0)
        grid.addWidget(self.paper_combo, 1, 1)

        self.filter_combo = QComboBox()
        self.filter_combo.addItem("كل الصفحات", "all")
        self.filter_combo.addItem("الفردية فقط", "odd")
        self.filter_combo.addItem("الزوجية فقط", "even")
        self.filter_combo.currentIndexChanged.connect(self._on_settings_ui_changed)

        self.scale_combo = QComboBox()
        self.scale_combo.addItem("ملاءمة للصفحة", "fit")
        self.scale_combo.addItem("تصغير الكبير فقط", "shrink_only")
        self.scale_combo.addItem("الحجم الأصلي 100%", "actual")
        self.scale_combo.addItem("ملء الصفحة", "fill")
        self.scale_combo.currentIndexChanged.connect(self._on_settings_ui_changed)

        grid.addWidget(self._field_caption("تصفية الصفحات"), 2, 0)
        grid.addWidget(self._field_caption("مقاس المحتوى"), 2, 1)
        grid.addWidget(self.filter_combo, 3, 0)
        grid.addWidget(self.scale_combo, 3, 1)

        self.dpi_combo = QComboBox()
        self.dpi_combo.addItem("قياسية واضحة (300 DPI)", 300)
        self.dpi_combo.addItem("فائقة الدقة (600 DPI)", 600)
        self.dpi_combo.addItem("مسودة سريعة (150 DPI)", 150)
        self.dpi_combo.currentIndexChanged.connect(self._on_settings_ui_changed)

        grid.addWidget(self._field_caption("دقة الطباعة"), 4, 0, 1, 2)
        grid.addWidget(self.dpi_combo, 5, 0, 1, 2)
        s_lay.addLayout(grid)

        # Compact 4-Side Page Margins Section + Interactive Live Margin Studio Button
        m_hdr = QHBoxLayout()
        m_hdr.addWidget(self._field_caption("هوامش الورقة (مم)"))
        m_hdr.addStretch()
        open_m_btn = QPushButton(" ضبط ومعاينة حية")
        open_m_btn.setObjectName("AccentBtn")
        open_m_btn.setStyleSheet("padding: 2px 8px; font-size: 7.9pt;")
        open_m_btn.setIcon(svg_icon("margins", "#FFFFFF", 13))
        open_m_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_m_btn.clicked.connect(self._open_interactive_margin_studio)
        m_hdr.addWidget(open_m_btn)
        s_lay.addLayout(m_hdr)

        m_grid = QGridLayout()
        m_grid.setHorizontalSpacing(6)
        m_grid.setVerticalSpacing(4)

        self.margin_top_spin = self._make_margin_spin("أعلى ", "top")
        self.margin_bottom_spin = self._make_margin_spin("أسفل ", "bottom")
        self.margin_right_spin = self._make_margin_spin("يمين ", "right")
        self.margin_left_spin = self._make_margin_spin("يسار ", "left")

        m_grid.addWidget(self.margin_top_spin, 0, 0)
        m_grid.addWidget(self.margin_bottom_spin, 0, 1)
        m_grid.addWidget(self.margin_right_spin, 1, 0)
        m_grid.addWidget(self.margin_left_spin, 1, 1)
        s_lay.addLayout(m_grid)

        self.margins_link_toggle = ToggleSwitch("ربط الهوامش الأربعة معاً")
        self.margins_link_toggle.stateChanged.connect(self._on_margins_link_changed)
        s_lay.addWidget(self.margins_link_toggle)

        # Sleek Toggle Switches
        self.collate_toggle = ToggleSwitch("ترتيب النسخ متسلسلة (Collate)")
        self.collate_toggle.stateChanged.connect(self._on_settings_ui_changed)
        s_lay.addWidget(self.collate_toggle)

        self.merge_job_toggle = ToggleSwitch("دمج الكل في أمر طباعة موحّد")
        self.merge_job_toggle.stateChanged.connect(self._on_settings_ui_changed)
        s_lay.addWidget(self.merge_job_toggle)

        self.reverse_toggle = ToggleSwitch("عكس ترتيب الصفحات")
        self.reverse_toggle.stateChanged.connect(self._on_settings_ui_changed)
        s_lay.addWidget(self.reverse_toggle)

        self.nup_border_toggle = ToggleSwitch("إطار حول الصفحات المدمجة")
        self.nup_border_toggle.stateChanged.connect(self._on_settings_ui_changed)
        s_lay.addWidget(self.nup_border_toggle)

        s_lay.addStretch()
        scroll.setWidget(inner)
        card_wrap.addWidget(scroll)

        v_lay.addWidget(insp_card, 1)

        # Mini Live Page Preview Card
        self.mini_preview = MiniPreviewCard(self)
        self.mini_preview.openMarginStudioRequested.connect(
            self._open_interactive_margin_studio
        )
        v_lay.addWidget(self.mini_preview)
        return panel

    def _make_margin_spin(self, prefix_ar: str, side: str) -> QDoubleSpinBox:
        sp = QDoubleSpinBox()
        sp.setRange(0.0, 65.0)
        sp.setDecimals(1)
        sp.setSingleStep(1.0)
        sp.setPrefix(prefix_ar)
        sp.setSuffix(" مم")
        sp.valueChanged.connect(
            lambda val, s=side: self._on_inspector_margin_changed(s, val)
        )
        return sp

    @staticmethod
    def _field_caption(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("FieldLabel")
        return lbl

    def _build_bottom_command_bar(self) -> QFrame:
        card = QFrame()
        card.setObjectName("BottomCommandCard")
        outer = QVBoxLayout(card)
        outer.setContentsMargins(12, 7, 12, 7)
        outer.setSpacing(5)

        row = QHBoxLayout()
        row.setSpacing(14)

        self.kpi_files_val = self._make_kpi_item(row, "الملفات المحددة")
        self.kpi_pages_val = self._make_kpi_item(row, "إجمالي الصفحات")
        self.kpi_sheets_val = self._make_kpi_item(row, "الورق الفعلي")

        # Inline quick unit price adjuster synced with active color mode
        price_col = QVBoxLayout()
        price_col.setSpacing(1)
        p_spin_row = QHBoxLayout()
        p_spin_row.setSpacing(3)
        self.quick_price_spin = QDoubleSpinBox()
        self.quick_price_spin.setRange(0.0, 10000.0)
        self.quick_price_spin.setDecimals(2)
        self.quick_price_spin.setSingleStep(0.25)
        self.quick_price_spin.setFixedWidth(74)
        self.quick_price_spin.valueChanged.connect(self._on_quick_price_edited)
        p_spin_row.addWidget(self.quick_price_spin)
        self.quick_price_caption = QLabel("سعر الأبيض والأسود")
        self.quick_price_caption.setObjectName("KpiCaption")
        self.quick_price_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        price_col.addLayout(p_spin_row)
        price_col.addWidget(self.quick_price_caption)
        row.addLayout(price_col)

        self.kpi_cost_val = self._make_kpi_item(
            row, "الإجمالي التقديري", accent=True
        )
        row.addStretch()

        self.export_pdf_btn = QPushButton("  تصدير PDF موحّد")
        self.export_pdf_btn.setIcon(svg_icon("file_export", "#818CF8", 17))
        self.export_pdf_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_pdf_btn.setToolTip(
            "دمج وتصدير كل الملفات المحددة بالإعدادات الحالية في ملف PDF واحد"
        )
        self.export_pdf_btn.clicked.connect(self._on_export_combined_pdf)
        row.addWidget(self.export_pdf_btn)

        self.pause_btn = QPushButton("  إيقاف مؤقت")
        self.pause_btn.setIcon(svg_icon("pause", "#F59E0B", 15))
        self.pause_btn.setVisible(False)
        self.pause_btn.clicked.connect(self._on_pause_resume_print)
        row.addWidget(self.pause_btn)

        self.cancel_btn = QPushButton("  إلغاء")
        self.cancel_btn.setObjectName("DangerBtn")
        self.cancel_btn.setIcon(svg_icon("stop", "#EF4444", 15))
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self._on_cancel_print)
        row.addWidget(self.cancel_btn)

        self.print_btn = QPushButton("  ابدأ الطباعة الآن")
        self.print_btn.setObjectName("PrintCtaBtn")
        self.print_btn.setIcon(svg_icon("printer", "#FFFFFF", 16))
        self.print_btn.setIconSize(QSize(16, 16))
        self.print_btn.setMinimumWidth(148)
        self.print_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.print_btn.clicked.connect(self._on_start_printing)
        row.addWidget(self.print_btn)

        outer.addLayout(row)

        prog_row = QHBoxLayout()
        prog_row.setSpacing(12)
        self.status_msg_lbl = QLabel("النظام جاهز لاستقبال الملفات.")
        self.status_msg_lbl.setObjectName("PageSubtitle")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        prog_row.addWidget(self.status_msg_lbl, 2)
        prog_row.addWidget(self.progress_bar, 3)
        outer.addLayout(prog_row)
        return card

    @staticmethod
    def _make_kpi_item(
        parent_row: QHBoxLayout, caption: str, accent: bool = False
    ) -> QLabel:
        col = QVBoxLayout()
        col.setSpacing(0)
        val = QLabel("0")
        val.setObjectName("KpiAccentNumber" if accent else "KpiNumber")
        val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cap = QLabel(caption)
        cap.setObjectName("KpiCaption")
        cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(val)
        col.addWidget(cap)
        parent_row.addLayout(col)
        return val

    # ------------------------------------------------------------------
    # Theme, Rail Sync & Settings Persistence
    # ------------------------------------------------------------------
    def _apply_theme(self) -> None:
        self.setStyleSheet(
            build_stylesheet(
                dark=self.settings.dark_mode, font_family=self.font_family
            )
        )
        if self.settings.dark_mode:
            self.theme_btn.setText("  الوضع النهاري")
            self.theme_btn.setIcon(svg_icon("sun", "#FBBF24", 15))
        else:
            self.theme_btn.setText("  الوضع الليلي")
            self.theme_btn.setIcon(svg_icon("moon", "#C7D2FE", 15))

        pin_color = "#818CF8" if self.settings.always_on_top else "#94A3B8"
        self.pin_btn.setIcon(svg_icon("pin", pin_color, 15))
        self.pin_btn.setStyleSheet(
            "background-color: rgba(99,102,241,0.24); border: 1px solid #6366F1; border-radius: 8px; padding: 6px;"
            if self.settings.always_on_top
            else "background-color: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.10); border-radius: 8px; padding: 6px;"
        )
        if hasattr(self, "printers_list"):
            self._restyle_printers_list()
        if hasattr(self, "page_cover_a3"):
            self.page_cover_a3.set_dark_mode(self.settings.dark_mode)

    def _on_toggle_theme(self) -> None:
        self.settings.dark_mode = not self.settings.dark_mode
        self._apply_theme()
        self.settings.save(self.config_path)
        self._refresh_all_table_rows()

    def _apply_always_on_top(self, initial: bool = False) -> None:
        flags = self.windowFlags()
        if self.settings.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self._apply_theme()
        if not initial:
            self.show()

    def _on_toggle_pin(self, checked: bool) -> None:
        self.settings.always_on_top = checked
        self._apply_always_on_top(initial=False)
        self.settings.save(self.config_path)

    def _refresh_rail_subscription_card(self) -> None:
        p = self.license_mgr.profile
        name_short = (p.full_name or p.username or "حساب المشترك")[:20]
        self.rail_plan_lbl.setText(name_short)
        self.rail_days_lbl.setText(
            f"● متصل ({p.remaining_days}ي و {p.remaining_hours}س)"
        )

    def _on_subscription_manual_sync(self) -> None:
        if not self.license_mgr.is_authenticated:
            self._force_lockout("انتهت الجلسة أو تم إيقاف الاشتراك من الخادم.")
            return
        self._refresh_rail_subscription_card()

    def _on_user_logout(self) -> None:
        ans = QMessageBox.question(
            self,
            "تسجيل الخروج",
            "هل تريد تسجيل الخروج من حسابك الحالي وإغلاق الجلسة؟",
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._hb_timer.stop()
            self.license_mgr.logout_online()
            self._force_lockout("")

    def _trigger_background_heartbeat(self) -> None:
        if self._revoking or (self._hb_worker and self._hb_worker.isRunning()):
            return
        self._hb_worker = _HeartbeatWorker(self.license_mgr, self)
        self._hb_worker.heartbeatResult.connect(self._on_heartbeat_result)
        self._hb_worker.start()

    def _on_heartbeat_result(self, ok: bool, code: str, msg: str) -> None:
        if self._revoking:
            return
        if ok:
            self._offline_strikes = 0
            self._refresh_rail_subscription_card()
            if self.pages_stack.currentIndex() == 4:
                self.page_subscription.refresh_view()
            hint = self.license_mgr.latest_update_hint
            if isinstance(hint, dict):
                h_ver = str(hint.get("version") or "").strip().lstrip("vV")
                curr_known = (
                    self._latest_update_result.release.version
                    if (self._latest_update_result and self._latest_update_result.release)
                    else ""
                )
                if h_ver and is_newer_version(h_ver, __version__) and h_ver != curr_known:
                    self._check_updates_silently()
            return

        if code == "offline":
            self._offline_strikes += 1
            if self._offline_strikes < 2:
                # Retry once quickly after 3s before locking out
                QTimer.singleShot(3000, self._trigger_background_heartbeat)
                return

        self._force_lockout(msg)

    def _verify_online_before_action(self) -> bool:
        """Mandatory synchronous online verification before any print or PDF export job."""
        if not self.license_mgr.is_authenticated:
            self._force_lockout("يجب تسجيل الدخول بحساب نشط ومتصل بالإنترنت.")
            return False
        ok, _code, msg = self.license_mgr.heartbeat_online(timeout=4.5)
        if not ok:
            self._force_lockout(msg)
            return False
        self._refresh_rail_subscription_card()
        return True

    def _force_lockout(self, reason: str) -> None:
        if self._revoking:
            return
        self._revoking = True
        self._hb_timer.stop()
        for w in list(self._active_workers):
            if w.isRunning():
                w.cancel()
        if self._scanner_worker and self._scanner_worker.isRunning():
            self._scanner_worker.cancel()
        if reason:
            QMessageBox.warning(self, "تنبيه الاشتراك والاتصال", reason)
        self.sessionRevoked.emit(reason)
        self.close()

    def _check_updates_silently(self) -> None:
        if self._revoking or (self._upd_worker and self._upd_worker.isRunning()):
            return
        self._manual_upd_check = False
        self._upd_worker = UpdateCheckWorker(self.updater, self)
        self._upd_worker.checkFinished.connect(self._on_update_check_result)
        self._upd_worker.start()

    def _on_update_pill_clicked(self) -> None:
        res = self._latest_update_result
        if res is not None and res.update_available and res.release is not None:
            self._open_update_dialog()
        else:
            self._on_manual_check_updates()

    def _on_manual_check_updates(self) -> None:
        if self._upd_worker and self._upd_worker.isRunning():
            return
        self._manual_upd_check = True
        self.update_pill_btn.setEnabled(False)
        self.update_pill_btn.setText("  جاري فحص السيرفر...")
        self.status_msg_lbl.setText("جاري الاتصال بالسيرفر لجلب التحديثات...")
        self.page_settings.set_update_status("جاري الاتصال بسيرفر التحديثات...")
        self._upd_worker = UpdateCheckWorker(self.updater, self)
        self._upd_worker.checkFinished.connect(self._on_update_check_result)
        self._upd_worker.start()

    def _on_update_check_result(self, res: UpdateCheckResult) -> None:
        if self._revoking:
            return
        manual = self._manual_upd_check
        self._manual_upd_check = False
        self.update_pill_btn.setEnabled(True)
        self.update_pill_btn.setVisible(True)

        if not res.ok:
            self.update_pill_btn.setText("  جلب التحديثات")
            self.update_pill_btn.setIcon(svg_icon("download", "#818CF8", 15))
            self.update_pill_btn.setStyleSheet("")
            self.status_msg_lbl.setText(res.error_message)
            if manual:
                self.page_settings.set_update_status(res.error_message)
                QMessageBox.warning(self, "فحص التحديثات", res.error_message)
            return

        if not res.update_available or res.release is None:
            self.update_pill_btn.setText("  جلب التحديثات")
            self.update_pill_btn.setIcon(svg_icon("download", "#818CF8", 15))
            self.update_pill_btn.setStyleSheet("")
            self._latest_update_result = res
            self.status_msg_lbl.setText(f"أنت تستخدم أحدث إصدار متاح (v{__version__}).")
            self.page_settings.set_update_status(f"أنت تستخدم أحدث إصدار متاح (v{__version__}).")
            if manual:
                QMessageBox.information(
                    self,
                    "تحديثات البرنامج",
                    f"أنت تستخدم أحدث إصدار بالفعل (v{__version__})!",
                )
            return

        self._latest_update_result = res
        self.update_pill_btn.setText(f"  تحديث v{res.release.version}")
        self.update_pill_btn.setIcon(svg_icon("download", "#FFFFFF", 15))
        self.update_pill_btn.setStyleSheet(
            "background-color: #059669; color: #FFFFFF; "
            "border: 1px solid #10B981; border-radius: 9px; padding: 6px 12px; font-weight: 800;"
        )
        self.update_pill_btn.setVisible(True)
        self.page_settings.set_update_status(
            f"يتوفر تحديث جديد: v{res.release.version} ({res.release.title or 'جاهز للتثبيت'})"
        )

        if manual or res.force_update:
            self._open_update_dialog()
        elif self._dismissed_update_version != res.release.version:
            self._open_update_dialog()

    def _open_update_dialog(self) -> None:
        res = self._latest_update_result
        if res is None or res.release is None:
            self._on_manual_check_updates()
            return
        dlg = UpdateDialog(
            updater=self.updater,
            result=res,
            font_family=self.font_family,
            dark_mode=self.settings.dark_mode,
            parent=self,
        )
        dlg.exec()
        if dlg.update_launched:
            self._revoking = True
            self._hb_timer.stop()
            self.close()
            QApplication.quit()
            return
        if res.force_update:
            self._revoking = True
            self._hb_timer.stop()
            self.close()
            QApplication.quit()
            return
        self._dismissed_update_version = res.release.version

    def _refresh_quick_integration_pill(self) -> None:
        if is_context_menu_installed():
            self.quick_ctx_btn.setText("  مدمج في كليك يمين الويندوز")
            self.quick_ctx_btn.setIcon(svg_icon("check_circle", "#10B981", 15))
            self.quick_ctx_btn.setStyleSheet(
                "background-color: rgba(16, 185, 129, 0.14); color: #10B981; "
                "border: 1px solid rgba(16, 185, 129, 0.40); border-radius: 9px; padding: 6px 12px; font-weight: 700;"
            )
        else:
            self.quick_ctx_btn.setText("  تفعيل كليك يمين الويندوز")
            self.quick_ctx_btn.setIcon(svg_icon("zap", "#F59E0B", 15))
            self.quick_ctx_btn.setStyleSheet("")

    def _on_quick_activate_context_menu(self) -> None:
        if is_context_menu_installed():
            self._switch_nav_page(5)
            return
        ok, msg = install_windows_integration()
        self._refresh_quick_integration_pill()
        self.page_settings.sync_from_settings()
        if ok:
            QMessageBox.information(self, "دمج الويندوز", msg)
        else:
            QMessageBox.warning(self, "تنبيه", msg)

    def _on_external_settings_updated(self) -> None:
        self._refresh_quick_integration_pill()
        self._sync_quick_price_box()
        self._update_summary()

    def _refresh_printers(self, initial: bool = False) -> None:
        names, default_name = list_installed_printers()
        self._installed_printers = list(names)
        if initial:
            desired = set(self.settings.active_printers())
        else:
            desired = {
                self.printers_list.item(i).text()
                for i in range(self.printers_list.count())
                if self.printers_list.item(i).checkState() == Qt.CheckState.Checked
            }
        # Keep only currently installed printers
        desired = {n for n in desired if n in names}
        if not desired and default_name and default_name in names:
            desired.add(default_name)

        self.printers_list.blockSignals(True)
        self.printers_list.clear()
        for name in names:
            item = QListWidgetItem(name)
            item.setFlags(
                Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
            )
            item.setCheckState(
                Qt.CheckState.Checked if name in desired else Qt.CheckState.Unchecked
            )
            self.printers_list.addItem(item)
        self.printers_list.blockSignals(False)

        self._sync_selected_printers_to_settings()
        if hasattr(self, "page_cover_a3"):
            self.page_cover_a3.sync_printers(
                self._installed_printers, self.settings.active_printers()
            )
        if not initial:
            self._on_settings_ui_changed()

    def _restyle_printers_list(self) -> None:
        self.printers_list.blockSignals(True)
        for i in range(self.printers_list.count()):
            style_printer_list_item(
                self.printers_list.item(i),
                index=i,
                dark=self.settings.dark_mode,
            )
        self.printers_list.blockSignals(False)

    def _sync_selected_printers_to_settings(self) -> None:
        checked = [
            self.printers_list.item(i).text()
            for i in range(self.printers_list.count())
            if self.printers_list.item(i).checkState() == Qt.CheckState.Checked
        ]
        self._restyle_printers_list()
        self.settings.selected_printers = checked
        self.settings.printer_name = checked[0] if checked else ""
        cnt = len(checked)
        if cnt == 0:
            self.printers_count_badge.setText("غير محدد")
            self.printers_count_badge.setStyleSheet(
                "background-color: rgba(239, 68, 68, 0.18); color: #F87171; "
                "border-radius: 6px; padding: 0px 6px; font-size: 7.4pt; font-weight: 700;"
            )
        elif cnt == 1:
            self.printers_count_badge.setText("1 طابعة")
            self.printers_count_badge.setStyleSheet(
                "background-color: rgba(99, 102, 241, 0.18); color: #818CF8; "
                "border-radius: 6px; padding: 0px 6px; font-size: 7.4pt; font-weight: 700;"
            )
        else:
            self.printers_count_badge.setText(f"{cnt} طابعات بالتوازي")
            self.printers_count_badge.setStyleSheet(
                "background-color: rgba(16, 185, 129, 0.20); color: #34D399; "
                "border: 1px solid rgba(16, 185, 129, 0.40); border-radius: 6px; "
                "padding: 0px 7px; font-size: 7.4pt; font-weight: 700;"
            )

        show_multi = cnt > 1
        self.multi_mode_seg.setVisible(show_multi)
        self.multi_mode_hint.setVisible(show_multi)
        if show_multi:
            if self.settings.multi_printer_mode == "broadcast":
                self.multi_mode_hint.setText(
                    f"وضع النسخ المتزامن: نفس الملفات ستُطبع على الـ {cnt} طابعات معاً في نفس اللحظة."
                )
            else:
                self.multi_mode_hint.setText(
                    f"وضع التوزيع الذكي: سيتم توزيع الملفات أو تقسيم النسخ بالتساوي على الـ {cnt} طابعات لأقصى سرعة."
                )

    def _on_printers_selection_changed(self, _item=None) -> None:
        self._sync_selected_printers_to_settings()
        if hasattr(self, "page_cover_a3"):
            self.page_cover_a3.sync_printers(
                self._installed_printers, self.settings.active_printers()
            )
        self.settings.save(self.config_path)
        self._update_summary()

    def _on_toggle_all_printers(self) -> None:
        if self.printers_list.count() == 0:
            return
        all_checked = all(
            self.printers_list.item(i).checkState() == Qt.CheckState.Checked
            for i in range(self.printers_list.count())
        )
        self.printers_list.blockSignals(True)
        for i in range(self.printers_list.count()):
            target = (
                Qt.CheckState.Checked
                if (not all_checked or i == 0)
                else Qt.CheckState.Unchecked
            )
            self.printers_list.item(i).setCheckState(target)
        self.printers_list.blockSignals(False)
        self._on_printers_selection_changed()

    def _load_settings_into_controls(self) -> None:
        block_list = [
            self.copies_spin,
            self.paper_combo,
            self.filter_combo,
            self.scale_combo,
            self.dpi_combo,
            self.margin_top_spin,
            self.margin_bottom_spin,
            self.margin_right_spin,
            self.margin_left_spin,
            self.margins_link_toggle,
            self.collate_toggle,
            self.merge_job_toggle,
            self.reverse_toggle,
            self.nup_border_toggle,
        ]
        for w in block_list:
            w.blockSignals(True)

        self.color_seg.setValue(self.settings.color_mode, emit=False)
        self.duplex_seg.setValue(self.settings.duplex_mode, emit=False)
        self.nup_seg.setValue(self.settings.pages_per_sheet, emit=False)
        self.orient_seg.setValue(self.settings.orientation, emit=False)
        self.multi_mode_seg.setValue(self.settings.multi_printer_mode, emit=False)

        self.copies_spin.setValue(max(1, self.settings.copies))
        self._set_combo_by_data(self.paper_combo, self.settings.paper_size)
        self._set_combo_by_data(self.filter_combo, self.settings.page_filter)
        self._set_combo_by_data(self.scale_combo, self.settings.scale_mode)
        self._set_combo_by_data(self.dpi_combo, self.settings.dpi)

        self.margin_top_spin.setValue(self.settings.margin_top_mm)
        self.margin_bottom_spin.setValue(self.settings.margin_bottom_mm)
        self.margin_right_spin.setValue(self.settings.margin_right_mm)
        self.margin_left_spin.setValue(self.settings.margin_left_mm)
        self.margins_link_toggle.setChecked(self.settings.margins_linked)

        self.collate_toggle.setChecked(self.settings.collate)
        self.merge_job_toggle.setChecked(self.settings.merge_single_job)
        self.reverse_toggle.setChecked(self.settings.reverse_order)
        self.nup_border_toggle.setChecked(self.settings.draw_nup_border)

        for w in block_list:
            w.blockSignals(False)

        self._sync_quick_price_box()
        self.mini_preview.set_settings(self.settings)

    def _sync_quick_price_box(self) -> None:
        self.quick_price_spin.blockSignals(True)
        if self.settings.color_mode == "color":
            self.quick_price_spin.setValue(self.settings.price_color)
            self.quick_price_caption.setText(
                f"سعر الألوان ({self.settings.currency_label})"
            )
        else:
            self.quick_price_spin.setValue(self.settings.price_bw)
            self.quick_price_caption.setText(
                f"سعر أبيض وأسود ({self.settings.currency_label})"
            )
        self.quick_price_spin.blockSignals(False)

    def _on_quick_price_edited(self, val: float) -> None:
        if self.settings.color_mode == "color":
            self.settings.price_color = val
        else:
            self.settings.price_bw = val
        self.settings.price_per_unit = val
        self.settings.save(self.config_path)
        self._update_summary()

    @staticmethod
    def _set_combo_by_data(combo: QComboBox, value) -> None:
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _on_settings_ui_changed(self) -> None:
        self.settings.multi_printer_mode = str(self.multi_mode_seg.value())
        self._sync_selected_printers_to_settings()
        self.settings.color_mode = str(self.color_seg.value())
        self.settings.duplex_mode = str(self.duplex_seg.value())
        self.settings.pages_per_sheet = int(self.nup_seg.value())
        self.settings.orientation = str(self.orient_seg.value())

        self.settings.copies = self.copies_spin.value()
        self.settings.paper_size = self.paper_combo.currentData()
        self.settings.page_filter = self.filter_combo.currentData()
        self.settings.scale_mode = self.scale_combo.currentData()
        self.settings.dpi = int(self.dpi_combo.currentData())

        self.settings.collate = self.collate_toggle.isChecked()
        self.settings.merge_single_job = self.merge_job_toggle.isChecked()
        self.settings.reverse_order = self.reverse_toggle.isChecked()
        self.settings.draw_nup_border = self.nup_border_toggle.isChecked()

        self._sync_quick_price_box()
        self.mini_preview.set_settings(self.settings)
        self.settings.save(self.config_path)
        self._update_summary()

    def _on_inspector_margin_changed(self, side: str, val: float) -> None:
        if self.settings.margins_linked:
            self.settings.margin_top_mm = val
            self.settings.margin_bottom_mm = val
            self.settings.margin_right_mm = val
            self.settings.margin_left_mm = val
            for sp in (
                self.margin_top_spin,
                self.margin_bottom_spin,
                self.margin_right_spin,
                self.margin_left_spin,
            ):
                sp.blockSignals(True)
                sp.setValue(val)
                sp.blockSignals(False)
        else:
            setattr(self.settings, f"margin_{side}_mm", val)

        self.mini_preview.set_settings(self.settings)
        self.settings.save(self.config_path)

    def _on_margins_link_changed(self) -> None:
        self.settings.margins_linked = self.margins_link_toggle.isChecked()
        if self.settings.margins_linked:
            self._on_inspector_margin_changed("top", self.margin_top_spin.value())
        else:
            self.settings.save(self.config_path)

    def _open_interactive_margin_studio(self) -> None:
        dlg = InteractiveMarginStudioDialog(
            settings=self.settings,
            queue_items=self.items,
            initial_item=self._get_single_selected_item(),
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._load_settings_into_controls()
            self.settings.save(self.config_path)
            self._update_summary()

    # ------------------------------------------------------------------
    # File Ingestion, Drag & Drop, and Background Scanning
    # ------------------------------------------------------------------
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]
        if not paths:
            return
        # If user is currently inside A3 Cover Studio and drops images/PDFs, load directly into Cover slots!
        if self.pages_stack.currentIndex() == 2:
            covers = [
                p for p in paths if Path(p).suffix.lower() in COVER_EXTENSIONS
            ]
            if covers:
                self.page_cover_a3.load_paths(covers)
                event.acceptProposedAction()
                return

        # If user is currently inside ID Card Studio and drops 1-2 images, load directly into ID Card slots!
        if self.pages_stack.currentIndex() == 1:
            imgs = [
                p for p in paths if Path(p).suffix.lower() in IMAGE_EXTENSIONS
            ]
            if len(imgs) >= 2:
                self.page_id_card.load_pair_from_paths(imgs[0], imgs[1])
                event.acceptProposedAction()
                return
            if len(imgs) == 1:
                if self.page_id_card.front_slot.current_image is None:
                    self.page_id_card.front_slot.load_from_path(imgs[0])
                else:
                    self.page_id_card.back_slot.load_from_path(imgs[0])
                event.acceptProposedAction()
                return

        self.enqueue_external_paths(paths)
        event.acceptProposedAction()

    def _on_quick_merge_selected_as_id(self) -> None:
        rows = sorted({idx.row() for idx in self.table.selectedIndexes()})
        selected_imgs = [
            self.items[r].working_path
            for r in rows
            if 0 <= r < len(self.items)
            and self.items[r].category == FileCategory.IMAGE
        ]
        self._switch_nav_page(1)
        if len(selected_imgs) >= 2:
            self.page_id_card.load_pair_from_paths(
                selected_imgs[0], selected_imgs[1]
            )
        elif len(selected_imgs) == 1:
            self.page_id_card.front_slot.load_from_path(selected_imgs[0])

    def _on_add_merged_id_pdf_to_queue(self, pdf_path: str) -> None:
        item = PrintItem(
            original_path=pdf_path,
            working_path=pdf_path,
            display_name="بطاقة_شخصية_مدمجة_A4.pdf",
            category=FileCategory.PDF,
            page_count=1,
            status=ItemStatus.READY,
            cached_pdf_path=pdf_path,
        )
        self.items.append(item)
        self.items_by_id[item.id] = item
        self._switch_nav_page(0)
        self._refresh_all_table_rows()
        self.table.selectRow(len(self.items) - 1)
        self.mini_preview.set_item(item)
        self._update_summary()
        self.status_msg_lbl.setText(
            "تمت إضافة البطاقة المدمجة (A4) إلى طابور الطباعة بنجاح."
        )

    def _on_add_a3_cover_to_queue(self, pdf_path: str, display_name: str) -> None:
        item = PrintItem(
            original_path=pdf_path,
            working_path=pdf_path,
            display_name=display_name,
            category=FileCategory.PDF,
            page_count=1,
            status=ItemStatus.READY,
            cached_pdf_path=pdf_path,
        )
        self.items.append(item)
        self.items_by_id[item.id] = item
        self._switch_nav_page(0)
        self._refresh_all_table_rows()
        self.table.selectRow(len(self.items) - 1)
        self.mini_preview.set_item(item)
        self._update_summary()
        self.status_msg_lbl.setText(f"تمت إضافة الغلاف ({display_name}) إلى طابور الطباعة.")

    def _on_print_a3_cover_now(
        self,
        pdf_path: str,
        copies: int,
        paper_preset: str,
        color_mode: str,
        target_printers: list,
    ) -> None:
        if not target_printers:
            QMessageBox.warning(
                self, "لا توجد طابعة", "يرجى تحديد طابعة واحدة على الأقل."
            )
            return
        if not self._verify_online_before_action():
            return

        cover_item = PrintItem(
            original_path=pdf_path,
            working_path=pdf_path,
            display_name=f"غلاف_{paper_preset}.pdf",
            category=FileCategory.PDF,
            page_count=1,
            status=ItemStatus.READY,
            copies_override=max(1, copies),
            cached_pdf_path=pdf_path,
        )
        cover_settings = replace(
            self.settings,
            paper_size=paper_preset,
            orientation="landscape",
            color_mode=color_mode,
            pages_per_sheet=1,
            page_filter="all",
            scale_mode="actual",
            duplex_mode="simplex",
            margin_top_mm=0.0,
            margin_bottom_mm=0.0,
            margin_right_mm=0.0,
            margin_left_mm=0.0,
            selected_printers=list(target_printers),
            printer_name=target_printers[0],
        )
        self._start_concurrent_worker(
            items=[cover_item],
            settings=cover_settings,
            export_pdf_path=None,
            target_printers=list(target_printers),
            job_label=f"غلاف {paper_preset}",
            switch_to_studio=True,
        )

    def _on_print_merged_id_pdf_now(
        self, pdf_path: str, sheet_copies: int
    ) -> None:
        if not self._verify_online_before_action():
            return
        target_printers = self.settings.active_printers()
        if not target_printers:
            QMessageBox.warning(
                self, "لا توجد طابعة", "يرجى اختيار طابعة من استوديو الطباعة أولاً."
            )
            self._switch_nav_page(0)
            return

        temp_item = PrintItem(
            original_path=pdf_path,
            working_path=pdf_path,
            display_name="بطاقة_شخصية_مدمجة_A4.pdf",
            category=FileCategory.PDF,
            page_count=1,
            status=ItemStatus.READY,
            copies_override=max(1, sheet_copies),
            cached_pdf_path=pdf_path,
        )
        # Preserve exact 1:1 physical 85.6 x 54 mm ID card geometry on A4 portrait!
        id_print_settings = replace(
            self.settings,
            paper_size="A4",
            orientation="portrait",
            pages_per_sheet=1,
            page_filter="all",
            scale_mode="actual",
            duplex_mode="simplex",
        )
        self._start_concurrent_worker(
            items=[temp_item],
            settings=id_print_settings,
            export_pdf_path=None,
            target_printers=target_printers,
            job_label="بطاقة شخصية مدمجة",
            switch_to_studio=True,
        )

    def _on_add_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "اختر الملفات أو الأرشيفات المضغوطة للطباعة",
            "",
            "كل الملفات المدعومة (*.pdf *.docx *.doc *.rtf *.pptx *.ppt *.xlsx *.xls *.csv "
            "*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff *.gif *.txt *.md *.zip *.rar *.7z);;"
            "ملفات PDF (*.pdf);;"
            "ملفات Office (*.docx *.doc *.pptx *.ppt *.xlsx *.xls);;"
            "الصور (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff);;"
            "ملفات مضغوطة (*.zip *.rar *.7z);;"
            "كل الملفات (*.*)",
        )
        if files:
            self.enqueue_external_paths(files)

    def _on_add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "اختر مجلداً لإضافة جميع الملفات القابلة للطباعة بداخله"
        )
        if folder:
            self.enqueue_external_paths([folder])

    def enqueue_external_paths(self, raw_paths: List[str]) -> None:
        if self.pages_stack.currentIndex() != 0:
            self._switch_nav_page(0)

        new_items, warnings = expand_input_paths(raw_paths)
        if new_items:
            for item in new_items:
                self.items.append(item)
                self.items_by_id[item.id] = item
            self._refresh_all_table_rows()
            self._update_summary()
            if self.table.rowCount() > 0 and not self.table.selectedItems():
                self.table.selectRow(self.table.rowCount() - len(new_items))
            self._kickoff_scanner()

        if warnings and not new_items:
            self.status_msg_lbl.setText(" | ".join(warnings[:2]))
        elif new_items:
            self.status_msg_lbl.setText(
                f"تمت إضافة {len(new_items)} ملف إلى استوديو الطباعة."
            )

    def _kickoff_scanner(self) -> None:
        if self._scanner_worker is not None and self._scanner_worker.isRunning():
            return
        pending = [it for it in self.items if it.status == ItemStatus.SCANNING]
        if not pending:
            return

        worker = QueueScannerWorker(pending, self)
        worker.item_updated.connect(self._on_scanned_item_updated)
        worker.progress_changed.connect(self._on_scanner_progress)
        worker.finished_all.connect(self._on_scanner_finished)
        self._scanner_worker = worker
        worker.start()

    def _on_scanned_item_updated(self, item_id: str) -> None:
        row = self._find_row_by_id(item_id)
        if row >= 0:
            self._populate_row(row, self.items[row])
        sel = self._get_single_selected_item()
        if sel and sel.id == item_id:
            self.mini_preview.set_item(sel)
        elif sel is None and self.items and self.items[0].page_count > 0:
            self.mini_preview.set_item(self.items[0])
        self._update_summary()

    def _on_scanner_progress(self, done: int, total: int, name: str) -> None:
        pct = int((done / max(1, total)) * 100)
        self.progress_bar.setValue(pct)
        self.status_msg_lbl.setText(
            f"جاري فحص وحساب الصفحات ({done}/{total}): {name}"
        )

    def _on_scanner_finished(self) -> None:
        self._scanner_worker = None
        still_pending = [
            it for it in self.items if it.status == ItemStatus.SCANNING
        ]
        if still_pending:
            self._kickoff_scanner()
            return
        self.progress_bar.setValue(100 if self.items else 0)
        self.status_msg_lbl.setText(
            f"اكتمل فحص الطابور بنجاح ({len(self.items)} ملف جاهز)."
            if self.items
            else "النظام جاهز لاستقبال الملفات."
        )
        self._update_summary()

    # ------------------------------------------------------------------
    # Modern Queue Table Rendering & Interactions
    # ------------------------------------------------------------------
    def _find_row_by_id(self, item_id: str) -> int:
        for idx, it in enumerate(self.items):
            if it.id == item_id:
                return idx
        return -1

    def _refresh_all_table_rows(self) -> None:
        self._updating_table = True
        try:
            self.table.setRowCount(len(self.items))
            for row, item in enumerate(self.items):
                self._populate_row(row, item)
        finally:
            self._updating_table = False

        self.queue_stack.setCurrentIndex(1 if len(self.items) > 0 else 0)

    def _populate_row(self, row: int, item: PrintItem) -> None:
        prev_flag = self._updating_table
        self._updating_table = True
        try:
            # 0. Enabled checkbox
            chk_item = QTableWidgetItem()
            chk_item.setFlags(
                Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
            )
            chk_item.setCheckState(
                Qt.CheckState.Checked
                if item.enabled
                else Qt.CheckState.Unchecked
            )
            chk_item.setData(Qt.ItemDataRole.UserRole, item.id)
            self.table.setItem(row, COL_ENABLED, chk_item)

            # 1. Row Index
            self.table.setItem(
                row, COL_INDEX, self._readonly_cell(str(row + 1), center=True)
            )

            # 2. File Name + Archive Origin Tag
            label = item.display_name
            if item.source_archive:
                label = f"{item.display_name}   [{item.source_archive}]"
            name_cell = self._readonly_cell(label, center=False)
            name_cell.setIcon(svg_icon("file_text", "#818CF8", 16))
            name_cell.setToolTip(item.original_path)
            self.table.setItem(row, COL_NAME, name_cell)

            # 3. Colored Category Pill Widget
            self.table.setItem(row, COL_TYPE, self._readonly_cell("", center=True))
            self.table.setCellWidget(
                row, COL_TYPE, make_category_pill_widget(item.category)
            )

            # 4. Page Count
            pages_str = (
                str(item.page_count)
                if item.page_count > 0
                else (
                    "..."
                    if item.status
                    in (ItemStatus.SCANNING, ItemStatus.CONVERTING)
                    else "—"
                )
            )
            self.table.setItem(
                row, COL_PAGES, self._readonly_cell(pages_str, center=True)
            )

            # 5. Inline Editable Page Range
            range_cell = QTableWidgetItem(
                item.page_range if item.page_range else "الكل"
            )
            range_cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            range_cell.setToolTip("اكتب نطاقاً مخصصاً مثل: 1-5 أو 1, 3, 8")
            self.table.setItem(row, COL_RANGE, range_cell)

            # 6. Inline Editable Per-File Copies
            copies_cell = QTableWidgetItem(
                str(item.copies_override)
                if item.copies_override is not None
                else "عام"
            )
            copies_cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            copies_cell.setToolTip("عدد نسخ خاص بهذا الملف، أو 'عام' لإتباع الإعداد العام")
            self.table.setItem(row, COL_COPIES, copies_cell)

            # 7. Per-File Printer Routing Cell (color-coded per printer!)
            p_label = item.printer_override if item.printer_override else "تلقائي"
            printer_cell = self._readonly_cell(p_label, center=True)
            if item.printer_override:
                p_hex = printer_accent_color(item.printer_override)
                p_col = QColor(p_hex)
                printer_cell.setIcon(svg_icon("printer", p_hex, 13))
                printer_cell.setForeground(
                    QBrush(p_col if self.settings.dark_mode else p_col.darker(135))
                )
            printer_cell.setToolTip(
                f"الطابعة المخصصة: {p_label}\n(انقر مرتين أو كليك يمين للتخصيص)"
            )
            self.table.setItem(row, COL_PRINTER, printer_cell)

            # 8. Colored Status Pill Widget
            self.table.setItem(
                row, COL_STATUS, self._readonly_cell("", center=True)
            )
            self.table.setCellWidget(
                row,
                COL_STATUS,
                make_status_pill_widget(item.status, item.error_message),
            )
        finally:
            self._updating_table = prev_flag

    @staticmethod
    def _readonly_cell(text: str, center: bool = False) -> QTableWidgetItem:
        cell = QTableWidgetItem(text)
        cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        if center:
            cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        return cell

    def _on_table_cell_changed(self, row: int, col: int) -> None:
        if self._updating_table or row < 0 or row >= len(self.items):
            return
        item = self.items[row]
        cell = self.table.item(row, col)
        if cell is None:
            return

        if col == COL_ENABLED:
            item.enabled = cell.checkState() == Qt.CheckState.Checked
            self._update_summary()
        elif col == COL_RANGE:
            txt = cell.text().strip()
            item.page_range = "" if txt in ("", "الكل", "كل") else txt
            self._populate_row(row, item)
            self._update_summary()
        elif col == COL_COPIES:
            txt = cell.text().strip().translate(
                str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
            )
            if txt in ("", "عام", "0"):
                item.copies_override = None
            elif txt.isdigit() and int(txt) >= 1:
                item.copies_override = min(999, int(txt))
            self._populate_row(row, item)
            self._update_summary()

    def _get_single_selected_item(self) -> Optional[PrintItem]:
        rows = sorted({idx.row() for idx in self.table.selectedIndexes()})
        if not rows:
            return None
        r = rows[0]
        return self.items[r] if 0 <= r < len(self.items) else None

    def _on_table_selection_changed(self) -> None:
        self.mini_preview.set_item(self._get_single_selected_item())

    def _on_table_double_clicked(self, row: int, col: int) -> None:
        if col in (COL_RANGE, COL_COPIES, COL_ENABLED):
            return
        if col == COL_PRINTER and 0 <= row < len(self.items):
            cell_rect = self.table.visualItemRect(self.table.item(row, col))
            self._open_printer_override_menu(
                [row], self.table.viewport().mapToGlobal(cell_rect.bottomLeft())
            )
            return
        if 0 <= row < len(self.items):
            item = self.items[row]
            if item.page_count > 0:
                dlg = FullPreviewDialog(
                    item,
                    initial_page=0,
                    grayscale=(self.settings.color_mode == "grayscale"),
                    settings=self.settings,
                    parent=self,
                )
                dlg.exec()

    def _open_selected_full_preview(self) -> None:
        item = self._get_single_selected_item()
        if not item:
            QMessageBox.information(
                self, "معاينة", "اختر ملفاً من الطابور أولاً لمعاينته."
            )
            return
        if item.page_count <= 0:
            QMessageBox.information(
                self, "معاينة", "يرجى الانتظار حتى يكتمل فحص صفحات الملف."
            )
            return
        dlg = FullPreviewDialog(
            item,
            initial_page=0,
            grayscale=(self.settings.color_mode == "grayscale"),
            settings=self.settings,
            parent=self,
        )
        dlg.exec()

    def _on_table_context_menu(self, pos) -> None:
        row = self.table.rowAt(pos.y())
        if row < 0 or row >= len(self.items):
            return
        item = self.items[row]

        menu = QMenu(self)
        menu.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        act_preview = QAction("معاينة الملف بالحجم الكامل", self)
        act_preview.triggered.connect(self._open_selected_full_preview)
        menu.addAction(act_preview)

        act_open_file = QAction("فتح الملف بالبرنامج الأصلي", self)
        act_open_file.triggered.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(item.working_path))
        )
        menu.addAction(act_open_file)

        act_open_folder = QAction("إظهار مكان الملف في الويندوز", self)
        act_open_folder.triggered.connect(
            lambda: subprocess.Popen(
                ["explorer.exe", f"/select,{os.path.normpath(item.original_path)}"]
            )
        )
        menu.addAction(act_open_folder)

        menu.addSeparator()

        sel_rows = sorted({idx.row() for idx in self.table.selectedIndexes()})
        if row not in sel_rows:
            sel_rows = [row]
        printer_menu = menu.addMenu("تخصيص طابعة لهذا الملف")
        act_auto = QAction("تلقائي (حسب الطابعات المحددة)", self)
        act_auto.triggered.connect(
            lambda _c=False, rs=sel_rows: self._assign_printer_override(rs, "")
        )
        printer_menu.addAction(act_auto)
        if self._installed_printers:
            printer_menu.addSeparator()
            for pname in self._installed_printers:
                act_p = QAction(pname, self)
                act_p.triggered.connect(
                    lambda _c=False, rs=sel_rows, p=pname: self._assign_printer_override(rs, p)
                )
                printer_menu.addAction(act_p)

        menu.addSeparator()

        act_reset = QAction("إعادة تعيين الحالة إلى (جاهز للطباعة)", self)
        act_reset.triggered.connect(lambda: self._reset_item_status(row))
        menu.addAction(act_reset)

        act_remove = QAction("حذف من القائمة", self)
        act_remove.triggered.connect(self._remove_selected_rows)
        menu.addAction(act_remove)

        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _open_printer_override_menu(self, rows: List[int], global_pos) -> None:
        menu = QMenu(self)
        menu.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        act_auto = QAction("تلقائي (حسب الطابعات المحددة)", self)
        act_auto.triggered.connect(
            lambda _c=False, rs=rows: self._assign_printer_override(rs, "")
        )
        menu.addAction(act_auto)
        if self._installed_printers:
            menu.addSeparator()
            for pname in self._installed_printers:
                act_p = QAction(pname, self)
                act_p.triggered.connect(
                    lambda _c=False, rs=rows, p=pname: self._assign_printer_override(rs, p)
                )
                menu.addAction(act_p)
        menu.exec(global_pos)

    def _assign_printer_override(self, rows: List[int], printer_name: str) -> None:
        for r in rows:
            if 0 <= r < len(self.items):
                self.items[r].printer_override = printer_name
                self._populate_row(r, self.items[r])
        self._update_summary()

    def _reset_item_status(self, row: int) -> None:
        if 0 <= row < len(self.items):
            it = self.items[row]
            if it.page_count > 0:
                it.status = ItemStatus.READY
                it.error_message = ""
                self._populate_row(row, it)
                self._update_summary()

    # ------------------------------------------------------------------
    # Queue Ordering & Cleanup
    # ------------------------------------------------------------------
    def _move_selected(self, direction: int) -> None:
        rows = sorted({idx.row() for idx in self.table.selectedIndexes()})
        if not rows:
            return
        if direction < 0 and rows[0] == 0:
            return
        if direction > 0 and rows[-1] >= len(self.items) - 1:
            return

        iter_rows = rows if direction < 0 else list(reversed(rows))
        for r in iter_rows:
            self.items[r], self.items[r + direction] = (
                self.items[r + direction],
                self.items[r],
            )
        self._refresh_all_table_rows()
        self.table.clearSelection()
        for r in rows:
            self.table.selectRow(r + direction)

    def _sort_queue_naturally(self) -> None:
        if len(self.items) < 2:
            return
        self.items.sort(
            key=lambda it: natural_sort_key(
                f"{it.source_archive}/{it.display_name}"
            )
        )
        self._refresh_all_table_rows()

    def _toggle_select_all(self) -> None:
        if not self.items:
            return
        target = not all(it.enabled for it in self.items)
        for it in self.items:
            it.enabled = target
        self._refresh_all_table_rows()
        self._update_summary()

    def _remove_selected_rows(self) -> None:
        rows = sorted(
            {idx.row() for idx in self.table.selectedIndexes()}, reverse=True
        )
        if not rows:
            return
        for r in rows:
            if 0 <= r < len(self.items):
                removed = self.items.pop(r)
                self.items_by_id.pop(removed.id, None)
        self._refresh_all_table_rows()
        self.mini_preview.set_item(self._get_single_selected_item())
        self._update_summary()

    def _clear_completed_items(self) -> None:
        self.items = [it for it in self.items if it.status != ItemStatus.DONE]
        self.items_by_id = {it.id: it for it in self.items}
        self._refresh_all_table_rows()
        self.mini_preview.set_item(self._get_single_selected_item())
        self._update_summary()

    def _clear_all_items(self) -> None:
        if not self.items:
            return
        if self._scanner_worker and self._scanner_worker.isRunning():
            self._scanner_worker.cancel()
        self.items.clear()
        self.items_by_id.clear()
        self._refresh_all_table_rows()
        self.mini_preview.set_item(None)
        self.progress_bar.setValue(0)
        self.status_msg_lbl.setText("تم تفريغ طابور الطباعة.")
        self._update_summary()

    # ------------------------------------------------------------------
    # Summary, Printing Execution (Concurrent Pool) & Analytics Recording
    # ------------------------------------------------------------------
    def _busy_printers(self) -> set:
        busy = set()
        for w in self._active_workers:
            if w.isRunning() and not w.export_pdf_path:
                busy.update(w.used_printers)
        return busy

    def _update_summary(self) -> None:
        totals = calculate_queue_totals(self.items, self.settings)
        cur = self.settings.currency_label
        self.kpi_files_val.setText(str(totals["selected_files"]))
        self.kpi_pages_val.setText(str(totals["total_logical_pages"]))
        self.kpi_sheets_val.setText(str(totals["total_physical_sheets"]))
        cost_suffix = " (نسخ متزامن)" if totals.get("is_broadcast") else ""
        self.kpi_cost_val.setText(f"{totals['estimated_cost']:.2f} {cur}{cost_suffix}")

        active_count = len([w for w in self._active_workers if w.isRunning()])
        has_enabled = totals["selected_files"] > 0
        # Non-blocking: allow printing even if another worker is running on different printers!
        self.print_btn.setEnabled(has_enabled)
        self.export_pdf_btn.setEnabled(has_enabled)
        self.pause_btn.setVisible(active_count > 0)
        self.cancel_btn.setVisible(active_count > 0)
        if active_count > 1:
            self.cancel_btn.setText(f"  إلغاء ({active_count})")
        else:
            self.cancel_btn.setText("  إلغاء")

    def _on_start_printing(self) -> None:
        active_printers = self.settings.active_printers()
        has_overrides = any(it.enabled and it.printer_override for it in self.items)
        if not active_printers and not has_overrides:
            QMessageBox.warning(
                self, "لا توجد طابعة", "يرجى تحديد طابعة واحدة على الأقل من القائمة أولاً."
            )
            return
        if not any(it.enabled for it in self.items):
            QMessageBox.information(
                self, "تنبيه", "لا توجد ملفات محددة للطباعة."
            )
            return
        self._launch_print_worker(export_pdf_path=None)

    def _on_export_combined_pdf(self) -> None:
        if not any(it.enabled for it in self.items):
            QMessageBox.information(
                self, "تنبيه", "لا توجد ملفات محددة للتصدير."
            )
            return
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "حفظ الملفات المدمجة كملف PDF موحّد",
            str(Path.home() / "Desktop" / "ملف_الطباعة_المجمع.pdf"),
            "ملف PDF (*.pdf)",
        )
        if out_path:
            self._launch_print_worker(export_pdf_path=out_path)

    def _launch_print_worker(self, export_pdf_path: Optional[str]) -> None:
        if not self._verify_online_before_action():
            return
        if self._scanner_worker and self._scanner_worker.isRunning():
            self._scanner_worker.wait(1500)

        target_printers = (
            [] if export_pdf_path else list(self.settings.active_printers())
        )
        snapshot_settings = replace(
            self.settings,
            selected_printers=list(target_printers),
            printer_name=target_printers[0] if target_printers else self.settings.printer_name,
        )
        self._start_concurrent_worker(
            items=list(self.items),
            settings=snapshot_settings,
            export_pdf_path=export_pdf_path,
            target_printers=target_printers,
            job_label="دفعة طباعة",
            switch_to_studio=False,
        )

    def _start_concurrent_worker(
        self,
        items: List[PrintItem],
        settings: PrintSettings,
        export_pdf_path: Optional[str],
        target_printers: List[str],
        job_label: str = "",
        switch_to_studio: bool = False,
    ) -> None:
        effective_targets = list(target_printers)
        if not export_pdf_path:
            busy = self._busy_printers()
            conflicting = [p for p in effective_targets if p in busy]
            free = [p for p in effective_targets if p not in busy]
            if conflicting and free:
                ans = QMessageBox.question(
                    self,
                    "طابعة مشغولة حالياً",
                    f"الطابعة التالية قيد الطباعة الآن:\n{', '.join(conflicting)}\n\n"
                    f"هل تريد الطباعة فوراً على الطابعات المتاحة الأخرى؟\n{', '.join(free)}",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if ans != QMessageBox.StandardButton.Yes:
                    return
                effective_targets = free
            elif conflicting and not free:
                QMessageBox.information(
                    self,
                    "الطابعة مشغولة",
                    f"الطابعة المحددة ({', '.join(conflicting)}) تعمل حالياً على مهمة أخرى.\n"
                    "يمكنك تحديد طابعة أخرى متاحة للطباعة بالتوازي فوراً أو انتظار انتهاء المهمة.",
                )
                return

        if switch_to_studio:
            self._switch_nav_page(0)

        self._is_paused = False
        self.pause_btn.setText("  إيقاف مؤقت")
        self.pause_btn.setIcon(svg_icon("pause", "#F59E0B", 15))
        self.progress_bar.setValue(0)

        worker = PrintBatchWorker(
            items=items,
            settings=settings,
            export_pdf_path=export_pdf_path,
            target_printers=effective_targets,
            job_label=job_label,
            parent=self,
        )
        worker.item_status_changed.connect(self._on_worker_item_status)
        worker.overall_progress.connect(self._on_worker_progress)
        worker.batch_finished.connect(
            lambda ok, fail, msg, w=worker: self._on_worker_finished(w, ok, fail, msg)
        )
        self._active_workers.append(worker)
        self._update_summary()
        worker.start()

    def _on_pause_resume_print(self) -> None:
        running = [w for w in self._active_workers if w.isRunning()]
        if not running:
            return
        self._is_paused = not self._is_paused
        for w in running:
            w.set_paused(self._is_paused)
        if self._is_paused:
            self.pause_btn.setText("  استئناف")
            self.pause_btn.setIcon(svg_icon("play", "#10B981", 15))
            self.status_msg_lbl.setText("تم إيقاف الطباعة مؤقتاً...")
        else:
            self.pause_btn.setText("  إيقاف مؤقت")
            self.pause_btn.setIcon(svg_icon("pause", "#F59E0B", 15))

    def _on_cancel_print(self) -> None:
        for w in list(self._active_workers):
            if w.isRunning():
                w.cancel()
        self.status_msg_lbl.setText("جاري إلغاء عمليات الطباعة...")

    def _on_worker_item_status(
        self, item_id: str, status_val: str, err_msg: str
    ) -> None:
        item = self.items_by_id.get(item_id)
        if not item:
            return
        item.status = ItemStatus(status_val)
        if err_msg:
            item.error_message = err_msg
        row = self._find_row_by_id(item_id)
        if row >= 0:
            self._populate_row(row, item)
            if item.status == ItemStatus.PRINTING:
                self.table.scrollToItem(self.table.item(row, COL_NAME))

    def _on_worker_progress(self, step: int, total: int, msg: str) -> None:
        pct = int((step / max(1, total)) * 100)
        self.progress_bar.setValue(pct)
        self.status_msg_lbl.setText(msg)

    def _on_worker_finished(
        self,
        worker: PrintBatchWorker,
        printed_ok: int,
        failed_count: int,
        summary_msg: str,
    ) -> None:
        export_target = worker.export_pdf_path
        used_printers = list(worker.used_printers)
        if worker in self._active_workers:
            self._active_workers.remove(worker)

        still_running = any(w.isRunning() for w in self._active_workers)
        if not still_running:
            self.progress_bar.setValue(100 if printed_ok > 0 else 0)
        self.status_msg_lbl.setText(summary_msg)

        if printed_ok > 0:
            totals = calculate_queue_totals(worker.items, worker.settings)
            printer_summary = (
                "تصدير PDF موحّد"
                if export_target
                else (" + ".join(used_printers) if used_printers else worker.settings.printer_name)
            )
            self.history_store.record_batch(
                printer_name=printer_summary,
                job_type="تصدير PDF موحّد" if export_target else (worker.job_label or "طباعة مباشرة"),
                files_count=printed_ok,
                total_pages=totals["total_logical_pages"],
                physical_sheets=totals["total_physical_sheets"],
                color_mode=worker.settings.color_mode,
                duplex_mode=worker.settings.duplex_mode,
                estimated_cost=totals["estimated_cost"],
                currency=worker.settings.currency_label,
            )

        self._update_summary()

        if export_target and printed_ok > 0 and os.path.exists(export_target):
            ans = QMessageBox.question(
                self,
                "اكتمل تصدير PDF",
                f"{summary_msg}\n\nهل تريد فتح ملف PDF الموحّد الآن؟",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl.fromLocalFile(export_target))
        elif failed_count > 0:
            QMessageBox.warning(self, "نتيجة الطباعة", summary_msg)

    def bring_to_front(self) -> None:
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
