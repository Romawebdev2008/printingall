from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional

from PIL import Image

from ..archive_helper import SESSION_TEMP
from ..converter import pil_to_qimage
from ..cover_a3_engine import (
    CoverA3Config,
    compose_a3_cover_sheet,
    estimate_spine_width_mm,
    export_a3_cover_to_pdf,
    get_cover_sheet_mm,
    load_cover_source,
)
from ..qt_compat import QtCore, QtGui, QtWidgets
from .components import SegmentedControl, ToggleSwitch, style_printer_list_item
from .icons import svg_icon

QSize = QtCore.QSize
Qt = QtCore.Qt
QTimer = QtCore.QTimer
pyqtSignal = QtCore.pyqtSignal
QColor = QtGui.QColor
QDragEnterEvent = QtGui.QDragEnterEvent
QDropEvent = QtGui.QDropEvent
QPixmap = QtGui.QPixmap
QResizeEvent = QtGui.QResizeEvent
QCheckBox = QtWidgets.QCheckBox
QColorDialog = QtWidgets.QColorDialog
QComboBox = QtWidgets.QComboBox
QDoubleSpinBox = QtWidgets.QDoubleSpinBox
QFileDialog = QtWidgets.QFileDialog
QFrame = QtWidgets.QFrame
QGridLayout = QtWidgets.QGridLayout
QHBoxLayout = QtWidgets.QHBoxLayout
QLabel = QtWidgets.QLabel
QLineEdit = QtWidgets.QLineEdit
QListWidget = QtWidgets.QListWidget
QListWidgetItem = QtWidgets.QListWidgetItem
QMessageBox = QtWidgets.QMessageBox
QPushButton = QtWidgets.QPushButton
QScrollArea = QtWidgets.QScrollArea
QSlider = QtWidgets.QSlider
QSpinBox = QtWidgets.QSpinBox
QVBoxLayout = QtWidgets.QVBoxLayout
QWidget = QtWidgets.QWidget

COVER_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff", ".pdf"}


class _CoverDropCard(QFrame):
    """Upload card for Front or Back cover accepting Images AND multi-page PDF files."""

    changed = pyqtSignal()

    def __init__(
        self,
        title_ar: str,
        subtitle_ar: str,
        accent_hex: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SubtleCard")
        self.setAcceptDrops(True)
        self._accent = accent_hex
        self.source_path: Optional[str] = None
        self.total_pages: int = 1
        self.current_page: int = 0
        self.current_image: Optional[Image.Image] = None
        self.zoom_pct: float = 100.0
        self.rotate_deg: int = 0

        lay = QVBoxLayout(self)
        lay.setContentsMargins(9, 8, 9, 8)
        lay.setSpacing(5)

        hdr = QHBoxLayout()
        hdr.setSpacing(5)
        dot = QLabel("●")
        dot.setStyleSheet(f"color: {accent_hex}; font-size: 9pt;")
        hdr.addWidget(dot)
        lbl_t = QLabel(title_ar)
        lbl_t.setObjectName("SectionHeader")
        hdr.addWidget(lbl_t)
        hdr.addStretch()

        self.btn_load = QPushButton(" اختيار ملف")
        self.btn_load.setIcon(svg_icon("upload_cloud", accent_hex, 13))
        self.btn_load.setStyleSheet("padding: 2px 7px; font-size: 7.8pt;")
        self.btn_load.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_load.clicked.connect(self._browse_file)
        hdr.addWidget(self.btn_load)
        lay.addLayout(hdr)

        self.thumb_lbl = QLabel(subtitle_ar)
        self.thumb_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb_lbl.setMinimumHeight(86)
        self.thumb_lbl.setMaximumHeight(112)
        self.thumb_lbl.setWordWrap(True)
        self.thumb_lbl.setObjectName("PageSubtitle")
        self.thumb_lbl.setStyleSheet(
            f"border: 1px dashed {accent_hex}; border-radius: 7px; "
            f"background: rgba(15, 23, 42, 0.22); padding: 4px; font-size: 7.6pt;"
        )
        lay.addWidget(self.thumb_lbl)

        self.file_lbl = QLabel("لم يتم اختيار ملف بعد")
        self.file_lbl.setObjectName("FieldLabel")
        self.file_lbl.setStyleSheet("font-size: 7.4pt;")
        lay.addWidget(self.file_lbl)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(4)

        self.page_lbl = QLabel("صفحة:")
        self.page_lbl.setStyleSheet("font-size: 7.4pt;")
        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, 1)
        self.page_spin.setFixedWidth(48)
        self.page_spin.valueChanged.connect(self._on_page_changed)
        self.page_lbl.setVisible(False)
        self.page_spin.setVisible(False)
        ctrl.addWidget(self.page_lbl)
        ctrl.addWidget(self.page_spin)

        z_lbl = QLabel("تكبير:")
        z_lbl.setStyleSheet("font-size: 7.4pt;")
        self.zoom_spin = QSpinBox()
        self.zoom_spin.setRange(50, 200)
        self.zoom_spin.setValue(100)
        self.zoom_spin.setSuffix("%")
        self.zoom_spin.setFixedWidth(58)
        self.zoom_spin.valueChanged.connect(self._on_zoom_changed)
        ctrl.addWidget(z_lbl)
        ctrl.addWidget(self.zoom_spin)
        ctrl.addStretch()

        self.btn_rot = QPushButton()
        self.btn_rot.setObjectName("GhostToolBtn")
        self.btn_rot.setIcon(svg_icon("rotate_cw", "#94A3B8", 13))
        self.btn_rot.setToolTip("تدوير 90 درجة")
        self.btn_rot.clicked.connect(self._rotate_90)
        ctrl.addWidget(self.btn_rot)

        self.btn_clear = QPushButton()
        self.btn_clear.setObjectName("GhostToolBtn")
        self.btn_clear.setIcon(svg_icon("trash", "#EF4444", 13))
        self.btn_clear.setToolTip("مسح الصورة")
        self.btn_clear.clicked.connect(self.clear)
        ctrl.addWidget(self.btn_clear)
        lay.addLayout(ctrl)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            if url.isLocalFile():
                p = url.toLocalFile()
                if Path(p).suffix.lower() in COVER_EXTENSIONS:
                    self.load_from_path(p)
                    event.acceptProposedAction()
                    return

    def _browse_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "اختر صورة الغلاف أو ملف PDF",
            "",
            "صور وملفات PDF (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff *.pdf);;"
            "ملفات PDF (*.pdf);;الصور (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff)",
        )
        if path:
            self.load_from_path(path)

    def load_from_path(self, path: str, page_index: int = 0) -> None:
        try:
            img, total = load_cover_source(path, page_index=page_index, dpi=220)
            self.source_path = path
            self.total_pages = max(1, total)
            self.current_page = max(0, min(page_index, self.total_pages - 1))
            self.current_image = img
            self.rotate_deg = 0
            self.page_spin.blockSignals(True)
            self.page_spin.setRange(1, self.total_pages)
            self.page_spin.setValue(self.current_page + 1)
            self.page_spin.blockSignals(False)
            show_pg = self.total_pages > 1
            self.page_lbl.setVisible(show_pg)
            self.page_spin.setVisible(show_pg)
            name = Path(path).name
            self.file_lbl.setText(name if len(name) <= 30 else name[:27] + "...")
            self.file_lbl.setToolTip(path)
            self._update_thumb()
            self.changed.emit()
        except Exception as exc:
            QMessageBox.warning(self, "تعذر تحميل الغلاف", str(exc))

    def _on_page_changed(self, val: int) -> None:
        if not self.source_path:
            return
        idx = max(0, val - 1)
        if idx != self.current_page:
            self.load_from_path(self.source_path, page_index=idx)

    def _on_zoom_changed(self, val: int) -> None:
        self.zoom_pct = float(val)
        self.changed.emit()

    def _rotate_90(self) -> None:
        if self.current_image is None:
            return
        self.rotate_deg = (self.rotate_deg + 90) % 360
        self._update_thumb()
        self.changed.emit()

    def _update_thumb(self) -> None:
        if self.current_image is None:
            self.thumb_lbl.setPixmap(QPixmap())
            self.thumb_lbl.setText("اسحب صورة أو PDF هنا")
            return
        im = self.current_image
        if self.rotate_deg == 90:
            im = im.rotate(-90, expand=True)
        elif self.rotate_deg == 180:
            im = im.rotate(180, expand=True)
        elif self.rotate_deg == 270:
            im = im.rotate(90, expand=True)
        pix = QPixmap.fromImage(pil_to_qimage(im))
        self.thumb_lbl.setText("")
        self.thumb_lbl.setPixmap(
            pix.scaled(
                max(100, self.thumb_lbl.width() - 12),
                96,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def set_state_direct(
        self,
        source_path: Optional[str],
        img: Optional[Image.Image],
        total_pages: int,
        current_page: int,
        zoom_pct: float,
        rotate_deg: int,
    ) -> None:
        self.source_path = source_path
        self.current_image = img
        self.total_pages = max(1, total_pages)
        self.current_page = current_page
        self.zoom_pct = zoom_pct
        self.rotate_deg = rotate_deg
        self.zoom_spin.blockSignals(True)
        self.zoom_spin.setValue(int(round(zoom_pct)))
        self.zoom_spin.blockSignals(False)
        self.page_spin.blockSignals(True)
        self.page_spin.setRange(1, self.total_pages)
        self.page_spin.setValue(self.current_page + 1)
        self.page_spin.blockSignals(False)
        show_pg = self.total_pages > 1 and source_path is not None
        self.page_lbl.setVisible(show_pg)
        self.page_spin.setVisible(show_pg)
        if source_path:
            name = Path(source_path).name
            self.file_lbl.setText(name if len(name) <= 30 else name[:27] + "...")
            self.file_lbl.setToolTip(source_path)
        else:
            self.file_lbl.setText("لم يتم اختيار ملف بعد")
            self.file_lbl.setToolTip("")
        self._update_thumb()

    def clear(self) -> None:
        self.source_path = None
        self.current_image = None
        self.total_pages = 1
        self.current_page = 0
        self.rotate_deg = 0
        self.zoom_pct = 100.0
        self.zoom_spin.blockSignals(True)
        self.zoom_spin.setValue(100)
        self.zoom_spin.blockSignals(False)
        self.page_lbl.setVisible(False)
        self.page_spin.setVisible(False)
        self.file_lbl.setText("لم يتم اختيار ملف بعد")
        self.file_lbl.setToolTip("")
        self._update_thumb()
        self.changed.emit()


class CoverA3StudioPage(QWidget):
    """
    Professional A3 Cover Printing & Adjustment Studio:
      - Book Wrap (Front + Spine + Back) with Arabic RTL/LTR orientation
      - Auto Spine Width Calculator + Vertical Arabic Spine Title
      - Single Full A3 Cover or 2×A4 Covers on one A3 sheet
      - Tray X/Y Offset, Margins, Brightness/Contrast/Saturation/Sharpness
      - Fold & Crop Marks, Live Preview, Direct Multi-Printer Print, Queue & PDF Export
    """

    addCoverPdfToQueue = pyqtSignal(str, str)  # pdf_path, display_name
    printCoverPdfNow = pyqtSignal(str, int, str, str, list)  # pdf_path, copies, paper_preset, color_mode, printers

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.config = CoverA3Config()
        self._dark_mode: bool = True
        self._all_printers: List[str] = []
        self._full_preview_pix: Optional[QPixmap] = None
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(65)
        self._preview_timer.timeout.connect(self._render_preview_now)

        self._build_ui()
        self._on_config_changed(immediate=True)

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # ---- Controls Column (Scrollable) ----
        controls_card = QFrame()
        controls_card.setObjectName("Card")
        c_wrap = QVBoxLayout(controls_card)
        c_wrap.setContentsMargins(2, 2, 2, 2)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("ScrollBody")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(10, 9, 10, 9)
        lay.setSpacing(7)

        # Mode & Paper Presets
        lay.addWidget(self._caption("وضع تخطيط الغلاف"))
        self.mode_seg = SegmentedControl(
            [
                ("غلاف كتاب (وش+كعب+ضهر)", "book_wrap"),
                ("A3 قطعة واحدة", "single_a3"),
                ("غلافين A4 على A3", "double_a4"),
            ],
            initial_value="book_wrap",
        )
        self.mode_seg.valueChanged.connect(lambda _v: self._on_config_changed(immediate=True))
        lay.addWidget(self.mode_seg)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        p_col = QVBoxLayout()
        p_col.setSpacing(2)
        p_col.addWidget(self._caption("مقاس الورقة (أفقي)"))
        self.paper_seg = SegmentedControl(
            [("A3", "A3"), ("SRA3", "SRA3"), ("A3+", "A3+")],
            initial_value="A3",
        )
        self.paper_seg.valueChanged.connect(lambda _v: self._on_config_changed(immediate=True))
        p_col.addWidget(self.paper_seg)
        top_row.addLayout(p_col, 1)

        d_col = QVBoxLayout()
        d_col.setSpacing(2)
        d_col.addWidget(self._caption("اتجاه الكتاب"))
        self.dir_seg = SegmentedControl(
            [("عربي (الوجه يسار)", True), ("إنجليزي (الوجه يمين)", False)],
            initial_value=True,
        )
        self.dir_seg.valueChanged.connect(lambda _v: self._on_config_changed(immediate=True))
        d_col.addWidget(self.dir_seg)
        top_row.addLayout(d_col, 1)
        lay.addLayout(top_row)

        # Front & Back Cover Drop Cards
        cards_row = QHBoxLayout()
        cards_row.setSpacing(7)
        self.front_card = _CoverDropCard(
            "الوجه الأمامي (Front)", "اسحب صورة أو PDF للوجه الأمامي", "#6366F1", self
        )
        self.back_card = _CoverDropCard(
            "الوجه الخلفي (Back)", "اسحب صورة أو PDF للوجه الخلفي", "#10B981", self
        )
        self.front_card.changed.connect(lambda: self._on_config_changed(immediate=True))
        self.back_card.changed.connect(lambda: self._on_config_changed(immediate=True))
        cards_row.addWidget(self.front_card, 1)
        cards_row.addWidget(self.back_card, 1)
        lay.addLayout(cards_row)

        swap_row = QHBoxLayout()
        swap_row.setSpacing(6)
        btn_pair = QPushButton(" اختيار ملفين معاً")
        btn_pair.setIcon(svg_icon("folder_plus", "#818CF8", 13))
        btn_pair.clicked.connect(self._pick_pair)
        swap_row.addWidget(btn_pair)

        btn_swap = QPushButton(" تبديل الوجه والظهر")
        btn_swap.setIcon(svg_icon("swap", "#F59E0B", 13))
        btn_swap.clicked.connect(self._swap_covers)
        swap_row.addWidget(btn_swap)

        btn_clear_both = QPushButton(" مسح الكل")
        btn_clear_both.setIcon(svg_icon("trash", "#EF4444", 13))
        btn_clear_both.clicked.connect(self._clear_both)
        swap_row.addWidget(btn_clear_both)
        swap_row.addStretch()
        lay.addLayout(swap_row)

        # Spine Settings & Auto Calculator Card
        self.spine_card = QFrame()
        self.spine_card.setObjectName("SubtleCard")
        sp_lay = QVBoxLayout(self.spine_card)
        sp_lay.setContentsMargins(9, 8, 9, 8)
        sp_lay.setSpacing(5)

        sp_hdr = QHBoxLayout()
        st = QLabel("إعدادات كعب الكتاب (Spine)")
        st.setObjectName("SectionHeader")
        sp_hdr.addWidget(st)
        sp_hdr.addStretch()
        sp_hdr.addWidget(QLabel("عرض الكعب:"))
        self.spine_mm_spin = QDoubleSpinBox()
        self.spine_mm_spin.setRange(0.0, 60.0)
        self.spine_mm_spin.setDecimals(1)
        self.spine_mm_spin.setSingleStep(0.5)
        self.spine_mm_spin.setSuffix(" مم")
        self.spine_mm_spin.setValue(0.0)
        self.spine_mm_spin.valueChanged.connect(lambda _v: self._on_config_changed())
        sp_hdr.addWidget(self.spine_mm_spin)
        sp_lay.addLayout(sp_hdr)

        # Auto calculator row
        calc_row = QHBoxLayout()
        calc_row.setSpacing(5)
        calc_row.addWidget(QLabel("عدد الصفحات:"))
        self.calc_pages_spin = QSpinBox()
        self.calc_pages_spin.setRange(4, 1500)
        self.calc_pages_spin.setValue(120)
        self.calc_pages_spin.setFixedWidth(62)
        calc_row.addWidget(self.calc_pages_spin)

        self.calc_gsm_combo = QComboBox()
        for g in (70, 80, 100, 120):
            self.calc_gsm_combo.addItem(f"{g} جم", g)
        self.calc_gsm_combo.setCurrentIndex(1)
        calc_row.addWidget(self.calc_gsm_combo)

        self.calc_duplex_chk = QCheckBox("وجهين")
        self.calc_duplex_chk.setChecked(True)
        calc_row.addWidget(self.calc_duplex_chk)

        btn_calc = QPushButton("احسب الكعب")
        btn_calc.setObjectName("AccentBtn")
        btn_calc.setStyleSheet("padding: 2px 9px; font-size: 7.9pt;")
        btn_calc.clicked.connect(self._on_calc_spine)
        calc_row.addWidget(btn_calc)
        calc_row.addStretch()
        sp_lay.addLayout(calc_row)

        # Spine color & title
        sp_col_row = QHBoxLayout()
        sp_col_row.setSpacing(6)
        self.spine_color_seg = SegmentedControl(
            [("لون تلقائي", "auto"), ("أبيض", "white"), ("مخصص", "custom")],
            initial_value="auto",
        )
        self.spine_color_seg.valueChanged.connect(lambda _v: self._on_config_changed(immediate=True))
        sp_col_row.addWidget(self.spine_color_seg, 1)

        self.btn_spine_color = QPushButton("لون الكعب")
        self.btn_spine_color.clicked.connect(self._pick_spine_color)
        sp_col_row.addWidget(self.btn_spine_color)
        sp_lay.addLayout(sp_col_row)

        sp_txt_row = QHBoxLayout()
        sp_txt_row.setSpacing(5)
        self.spine_text_input = QLineEdit()
        self.spine_text_input.setPlaceholderText("عنوان الكعب (يظهر عمودياً عند عرض ≥ 3 مم)")
        self.spine_text_input.textChanged.connect(lambda _t: self._on_config_changed())
        sp_txt_row.addWidget(self.spine_text_input, 1)

        self.spine_font_spin = QSpinBox()
        self.spine_font_spin.setRange(8, 36)
        self.spine_font_spin.setValue(14)
        self.spine_font_spin.setSuffix(" pt")
        self.spine_font_spin.setFixedWidth(62)
        self.spine_font_spin.valueChanged.connect(lambda _v: self._on_config_changed())
        sp_txt_row.addWidget(self.spine_font_spin)

        self.btn_spine_txt_color = QPushButton("لون النص")
        self.btn_spine_txt_color.clicked.connect(self._pick_spine_text_color)
        sp_txt_row.addWidget(self.btn_spine_txt_color)
        sp_lay.addLayout(sp_txt_row)

        lay.addWidget(self.spine_card)

        # Fit, Margins & Tray Alignment Offset
        geo_card = QFrame()
        geo_card.setObjectName("SubtleCard")
        g_lay = QVBoxLayout(geo_card)
        g_lay.setContentsMargins(9, 8, 9, 8)
        g_lay.setSpacing(5)

        g_lay.addWidget(self._caption("ملاءمة الغلاف داخل المقاس"))
        self.scale_seg = SegmentedControl(
            [
                ("ملء بدون حواف", "fill"),
                ("ملاءمة كاملة", "fit"),
                ("تمديد دقيق", "stretch"),
            ],
            initial_value="fill",
        )
        self.scale_seg.valueChanged.connect(lambda _v: self._on_config_changed(immediate=True))
        g_lay.addWidget(self.scale_seg)

        m_grid = QGridLayout()
        m_grid.setHorizontalSpacing(6)
        m_grid.setVerticalSpacing(4)
        self.m_top_spin = self._make_mm_spin("أعلى ", 0, 30, 0.0)
        self.m_bot_spin = self._make_mm_spin("أسفل ", 0, 30, 0.0)
        self.m_right_spin = self._make_mm_spin("يمين ", 0, 30, 0.0)
        self.m_left_spin = self._make_mm_spin("يسار ", 0, 30, 0.0)
        self.off_x_spin = self._make_mm_spin("إزاحة X ", -15, 15, 0.0)
        self.off_y_spin = self._make_mm_spin("إزاحة Y ", -15, 15, 0.0)
        m_grid.addWidget(self.m_top_spin, 0, 0)
        m_grid.addWidget(self.m_bot_spin, 0, 1)
        m_grid.addWidget(self.m_right_spin, 0, 2)
        m_grid.addWidget(self.m_left_spin, 1, 0)
        m_grid.addWidget(self.off_x_spin, 1, 1)
        m_grid.addWidget(self.off_y_spin, 1, 2)
        g_lay.addLayout(m_grid)
        lay.addWidget(geo_card)

        # Quality Adjustments Card
        q_card = QFrame()
        q_card.setObjectName("SubtleCard")
        q_lay = QVBoxLayout(q_card)
        q_lay.setContentsMargins(9, 8, 9, 8)
        q_lay.setSpacing(4)

        q_hdr = QHBoxLayout()
        q_hdr.addWidget(self._caption("تظبيط الألوان والوضوح"))
        q_hdr.addStretch()
        btn_reset_q = QPushButton("إعادة ضبط")
        btn_reset_q.setStyleSheet("padding: 1px 8px; font-size: 7.5pt;")
        btn_reset_q.clicked.connect(self._reset_enhancements)
        q_hdr.addWidget(btn_reset_q)
        q_lay.addLayout(q_hdr)

        s_grid = QGridLayout()
        s_grid.setHorizontalSpacing(8)
        s_grid.setVerticalSpacing(3)
        self.bright_sl, self.bright_val = self._make_slider_row(s_grid, 0, "السطوع", 50, 150, 100)
        self.cont_sl, self.cont_val = self._make_slider_row(s_grid, 1, "التباين", 50, 160, 100)
        self.sat_sl, self.sat_val = self._make_slider_row(s_grid, 2, "الألوان", 0, 180, 100)
        self.sharp_sl, self.sharp_val = self._make_slider_row(s_grid, 3, "الحدة", 50, 200, 100)
        q_lay.addLayout(s_grid)

        toggles_row = QHBoxLayout()
        self.fold_toggle = ToggleSwitch("علامات ثني الكعب")
        self.fold_toggle.setChecked(True)
        self.fold_toggle.stateChanged.connect(lambda: self._on_config_changed(immediate=True))
        self.crop_toggle = ToggleSwitch("علامات القص")
        self.crop_toggle.stateChanged.connect(lambda: self._on_config_changed(immediate=True))
        self.guides_toggle = ToggleSwitch("خطوط توضيح بالمعاينة")
        self.guides_toggle.setChecked(True)
        self.guides_toggle.stateChanged.connect(lambda: self._on_config_changed(immediate=True))
        toggles_row.addWidget(self.fold_toggle)
        toggles_row.addWidget(self.crop_toggle)
        toggles_row.addWidget(self.guides_toggle)
        q_lay.addLayout(toggles_row)

        lay.addWidget(q_card)
        lay.addStretch()

        scroll.setWidget(inner)
        c_wrap.addWidget(scroll)

        # ---- Live A3 Preview & Actions Column ----
        preview_card = QFrame()
        preview_card.setObjectName("Card")
        p_lay = QVBoxLayout(preview_card)
        p_lay.setContentsMargins(10, 9, 10, 9)
        p_lay.setSpacing(6)

        p_hdr = QHBoxLayout()
        p_title = QLabel("معاينة الغلاف A3 الحية")
        p_title.setObjectName("SectionHeader")
        p_hdr.addWidget(p_title)
        p_hdr.addStretch()
        self.dim_badge = QLabel("420 × 297 مم")
        self.dim_badge.setStyleSheet(
            "background-color: rgba(99, 102, 241, 0.16); color: #818CF8; "
            "border: 1px solid rgba(99, 102, 241, 0.35); border-radius: 7px; "
            "padding: 1px 8px; font-size: 7.7pt; font-weight: 700;"
        )
        p_hdr.addWidget(self.dim_badge)
        p_lay.addLayout(p_hdr)

        self.preview_lbl = QLabel("اسحب صورة أو ملف PDF للوجه الأمامي والخلفي للمعاينة")
        self.preview_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_lbl.setMinimumHeight(210)
        self.preview_lbl.setWordWrap(True)
        self.preview_lbl.setStyleSheet(
            "background-color: rgba(15, 23, 42, 0.30); "
            "border: 1px solid rgba(148, 163, 184, 0.28); border-radius: 9px; padding: 6px;"
        )
        p_lay.addWidget(self.preview_lbl, 1)

        # Color & Copies
        cc_row = QHBoxLayout()
        cc_row.setSpacing(8)
        self.color_seg = SegmentedControl(
            [("ألوان كاملة", "color"), ("أبيض وأسود", "grayscale")],
            initial_value="color",
        )
        self.color_seg.valueChanged.connect(lambda _v: self._on_config_changed(immediate=True))
        cc_row.addWidget(self.color_seg, 1)
        cc_row.addWidget(QLabel("النسخ:"))
        self.copies_spin = QSpinBox()
        self.copies_spin.setRange(1, 500)
        self.copies_spin.setValue(1)
        self.copies_spin.setFixedWidth(64)
        cc_row.addWidget(self.copies_spin)
        p_lay.addLayout(cc_row)

        # Multi-printer selector for A3 Cover printing
        p_lay.addWidget(self._caption("الطابعات المستهدفة لطباعة الغلاف"))
        self.printers_list = QListWidget()
        self.printers_list.setObjectName("PrintersList")
        self.printers_list.setMaximumHeight(86)
        self.printers_list.setMinimumHeight(56)
        self.printers_list.itemChanged.connect(self._restyle_printers_list)
        p_lay.addWidget(self.printers_list)

        self.btn_print_now = QPushButton("   طباعة الغلاف A3 فوراً")
        self.btn_print_now.setObjectName("PrintCtaBtn")
        self.btn_print_now.setIcon(svg_icon("printer", "#FFFFFF", 17))
        self.btn_print_now.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_print_now.clicked.connect(self._on_print_now)
        p_lay.addWidget(self.btn_print_now)

        sub_row = QHBoxLayout()
        sub_row.setSpacing(6)
        self.btn_to_queue = QPushButton("  إضافة لطابور الطباعة")
        self.btn_to_queue.setObjectName("AccentBtn")
        self.btn_to_queue.setIcon(svg_icon("plus", "#FFFFFF", 15))
        self.btn_to_queue.clicked.connect(self._on_add_to_queue)
        sub_row.addWidget(self.btn_to_queue, 1)

        self.btn_save = QPushButton("  حفظ PDF / صورة")
        self.btn_save.setIcon(svg_icon("save", "#818CF8", 15))
        self.btn_save.clicked.connect(self._on_save_as)
        sub_row.addWidget(self.btn_save, 1)
        p_lay.addLayout(sub_row)

        root.addWidget(controls_card, 7)
        root.addWidget(preview_card, 5)

    @staticmethod
    def _caption(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("FieldLabel")
        return lbl

    def _make_mm_spin(self, prefix: str, lo: float, hi: float, val: float) -> QDoubleSpinBox:
        sp = QDoubleSpinBox()
        sp.setRange(lo, hi)
        sp.setDecimals(1)
        sp.setSingleStep(0.5)
        sp.setPrefix(prefix)
        sp.setSuffix(" مم")
        sp.setValue(val)
        sp.valueChanged.connect(lambda _v: self._on_config_changed())
        return sp

    def _make_slider_row(
        self, grid: QGridLayout, row: int, label: str, lo: int, hi: int, val: int
    ):
        lbl = QLabel(label)
        lbl.setStyleSheet("font-size: 7.7pt;")
        sl = QSlider(Qt.Orientation.Horizontal)
        sl.setRange(lo, hi)
        sl.setValue(val)
        vl = QLabel(f"{val}%")
        vl.setFixedWidth(36)
        vl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        vl.setStyleSheet("font-size: 7.6pt;")
        sl.valueChanged.connect(lambda v, out=vl: (out.setText(f"{v}%"), self._on_config_changed()))
        grid.addWidget(lbl, row, 0)
        grid.addWidget(sl, row, 1)
        grid.addWidget(vl, row, 2)
        return sl, vl

    def set_dark_mode(self, dark: bool) -> None:
        self._dark_mode = bool(dark)
        self._restyle_printers_list()

    def _restyle_printers_list(self, _item=None) -> None:
        self.printers_list.blockSignals(True)
        for i in range(self.printers_list.count()):
            style_printer_list_item(
                self.printers_list.item(i),
                index=i,
                dark=self._dark_mode,
            )
        self.printers_list.blockSignals(False)

    def sync_printers(self, all_printers: List[str], selected_printers: List[str]) -> None:
        self._all_printers = list(all_printers)
        prev_checked = {
            self.printers_list.item(i).text()
            for i in range(self.printers_list.count())
            if self.printers_list.item(i).checkState() == Qt.CheckState.Checked
        }
        desired = prev_checked if prev_checked else set(selected_printers)
        self.printers_list.blockSignals(True)
        self.printers_list.clear()
        for name in all_printers:
            it = QListWidgetItem(name)
            it.setFlags(
                Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
            )
            it.setCheckState(
                Qt.CheckState.Checked if name in desired else Qt.CheckState.Unchecked
            )
            self.printers_list.addItem(it)
        if not desired and self.printers_list.count() > 0:
            self.printers_list.item(0).setCheckState(Qt.CheckState.Checked)
        self.printers_list.blockSignals(False)
        self._restyle_printers_list()

    def _checked_printers(self) -> List[str]:
        return [
            self.printers_list.item(i).text()
            for i in range(self.printers_list.count())
            if self.printers_list.item(i).checkState() == Qt.CheckState.Checked
        ]

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        files = [
            u.toLocalFile()
            for u in event.mimeData().urls()
            if u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in COVER_EXTENSIONS
        ]
        if not files:
            return
        self.load_paths(files)
        event.acceptProposedAction()

    def load_paths(self, paths: List[str]) -> None:
        if len(paths) >= 2:
            self.front_card.load_from_path(paths[0])
            self.back_card.load_from_path(paths[1])
        elif len(paths) == 1:
            if self.front_card.current_image is None:
                self.front_card.load_from_path(paths[0])
            else:
                self.back_card.load_from_path(paths[0])

    def _pick_pair(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "اختر صورتي أو ملفي PDF للوجه الأمامي والخلفي",
            "",
            "صور وملفات PDF (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff *.pdf)",
        )
        if files:
            self.load_paths(files)

    def _swap_covers(self) -> None:
        f = (
            self.front_card.source_path,
            self.front_card.current_image,
            self.front_card.total_pages,
            self.front_card.current_page,
            self.front_card.zoom_pct,
            self.front_card.rotate_deg,
        )
        b = (
            self.back_card.source_path,
            self.back_card.current_image,
            self.back_card.total_pages,
            self.back_card.current_page,
            self.back_card.zoom_pct,
            self.back_card.rotate_deg,
        )
        self.front_card.set_state_direct(*b)
        self.back_card.set_state_direct(*f)
        self._on_config_changed(immediate=True)

    def _clear_both(self) -> None:
        self.front_card.clear()
        self.back_card.clear()
        self._on_config_changed(immediate=True)

    def _on_calc_spine(self) -> None:
        pages = self.calc_pages_spin.value()
        gsm = int(self.calc_gsm_combo.currentData())
        duplex = self.calc_duplex_chk.isChecked()
        est = estimate_spine_width_mm(pages, paper_gsm=gsm, duplex=duplex)
        self.spine_mm_spin.setValue(est)

    def _pick_spine_color(self) -> None:
        col = QColorDialog.getColor(QColor(self.config.spine_custom_color), self, "اختر لون الكعب")
        if col.isValid():
            self.config.spine_custom_color = col.name()
            self.spine_color_seg.setValue("custom", emit=False)
            self._on_config_changed(immediate=True)

    def _pick_spine_text_color(self) -> None:
        col = QColorDialog.getColor(QColor(self.config.spine_text_color), self, "اختر لون نص الكعب")
        if col.isValid():
            self.config.spine_text_color = col.name()
            self._on_config_changed(immediate=True)

    def _reset_enhancements(self) -> None:
        for sl in (self.bright_sl, self.cont_sl, self.sat_sl, self.sharp_sl):
            sl.setValue(100)
        self._on_config_changed(immediate=True)

    def _sync_config_from_ui(self) -> None:
        self.config.cover_mode = str(self.mode_seg.value())
        self.config.paper_preset = str(self.paper_seg.value())
        self.config.rtl_book = bool(self.dir_seg.value())
        self.config.spine_width_mm = float(self.spine_mm_spin.value())
        self.config.spine_color_mode = str(self.spine_color_seg.value())
        self.config.spine_text = self.spine_text_input.text()
        self.config.spine_font_pt = int(self.spine_font_spin.value())
        self.config.scale_mode = str(self.scale_seg.value())
        self.config.margin_top_mm = float(self.m_top_spin.value())
        self.config.margin_bottom_mm = float(self.m_bot_spin.value())
        self.config.margin_right_mm = float(self.m_right_spin.value())
        self.config.margin_left_mm = float(self.m_left_spin.value())
        self.config.offset_x_mm = float(self.off_x_spin.value())
        self.config.offset_y_mm = float(self.off_y_spin.value())
        self.config.front_zoom = float(self.front_card.zoom_pct)
        self.config.back_zoom = float(self.back_card.zoom_pct)
        self.config.front_rotate = int(self.front_card.rotate_deg)
        self.config.back_rotate = int(self.back_card.rotate_deg)
        self.config.brightness = self.bright_sl.value() / 100.0
        self.config.contrast = self.cont_sl.value() / 100.0
        self.config.saturation = self.sat_sl.value() / 100.0
        self.config.sharpness = self.sharp_sl.value() / 100.0
        self.config.color_mode = str(self.color_seg.value())
        self.config.draw_fold_marks = self.fold_toggle.isChecked()
        self.config.draw_crop_marks = self.crop_toggle.isChecked()

    def _on_config_changed(self, immediate: bool = False) -> None:
        self._sync_config_from_ui()
        is_wrap = self.config.cover_mode == "book_wrap"
        self.spine_card.setVisible(is_wrap)
        self.dir_seg.setEnabled(is_wrap)

        w_mm, h_mm = get_cover_sheet_mm(self.config.paper_preset)
        spine_note = f"  |  الكعب {self.config.spine_width_mm:.1f} مم" if is_wrap and self.config.spine_width_mm > 0 else ""
        self.dim_badge.setText(f"{self.config.paper_preset}: {int(w_mm)} × {int(h_mm)} مم{spine_note}")

        has_any = self.front_card.current_image is not None or self.back_card.current_image is not None
        self.btn_print_now.setEnabled(has_any)
        self.btn_to_queue.setEnabled(has_any)
        self.btn_save.setEnabled(has_any)

        if immediate:
            self._preview_timer.stop()
            self._render_preview_now()
        else:
            self._preview_timer.start()

    def _render_preview_now(self) -> None:
        self._sync_config_from_ui()
        sheet = compose_a3_cover_sheet(
            self.front_card.current_image,
            self.back_card.current_image,
            self.config,
            preview_dpi=55,
            show_overlay_guides=self.guides_toggle.isChecked(),
        )
        self._full_preview_pix = QPixmap.fromImage(pil_to_qimage(sheet))
        self._apply_preview_scale()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._apply_preview_scale()

    def _apply_preview_scale(self) -> None:
        if self._full_preview_pix is None or self._full_preview_pix.isNull():
            return
        mw = max(180, self.preview_lbl.width() - 14)
        mh = max(140, self.preview_lbl.height() - 14)
        self.preview_lbl.setText("")
        self.preview_lbl.setPixmap(
            self._full_preview_pix.scaled(
                mw,
                mh,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _generate_highres_pdf(self) -> Optional[Path]:
        if self.front_card.current_image is None and self.back_card.current_image is None:
            return None
        self._sync_config_from_ui()
        # Reload full 300-DPI pages if sources are PDFs
        front_hi = self.front_card.current_image
        back_hi = self.back_card.current_image
        if self.front_card.source_path and Path(self.front_card.source_path).suffix.lower() == ".pdf":
            front_hi, _ = load_cover_source(self.front_card.source_path, self.front_card.current_page, dpi=self.config.dpi)
        if self.back_card.source_path and Path(self.back_card.source_path).suffix.lower() == ".pdf":
            back_hi, _ = load_cover_source(self.back_card.source_path, self.back_card.current_page, dpi=self.config.dpi)
        out_pdf = SESSION_TEMP.new_cached_pdf_path(f"غلاف_{self.config.paper_preset}")
        return export_a3_cover_to_pdf(front_hi, back_hi, self.config, out_pdf)

    def _on_add_to_queue(self) -> None:
        pdf = self._generate_highres_pdf()
        if pdf and pdf.exists():
            label = f"غلاف_{self.config.paper_preset}_{self.config.cover_mode}.pdf"
            self.addCoverPdfToQueue.emit(str(pdf), label)

    def _on_print_now(self) -> None:
        printers = self._checked_printers()
        if not printers:
            QMessageBox.warning(self, "لا توجد طابعة", "يرجى تحديد طابعة واحدة على الأقل لطباعة الغلاف.")
            return
        pdf = self._generate_highres_pdf()
        if pdf and pdf.exists():
            self.printCoverPdfNow.emit(
                str(pdf),
                self.copies_spin.value(),
                self.config.paper_preset,
                self.config.color_mode,
                printers,
            )

    def _on_save_as(self) -> None:
        if self.front_card.current_image is None and self.back_card.current_image is None:
            return
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            f"حفظ الغلاف ({self.config.paper_preset})",
            str(Path.home() / "Desktop" / f"غلاف_{self.config.paper_preset}.pdf"),
            "ملف PDF جاهز للطباعة (*.pdf);;صورة PNG عالية الدقة (*.png);;صورة JPG (*.jpg)",
        )
        if not out_path:
            return
        p = Path(out_path)
        ext = p.suffix.lower()
        try:
            self._sync_config_from_ui()
            if ext in (".png", ".jpg", ".jpeg"):
                sheet = compose_a3_cover_sheet(
                    self.front_card.current_image,
                    self.back_card.current_image,
                    self.config,
                    preview_dpi=self.config.dpi,
                    show_overlay_guides=False,
                )
                sheet.save(str(p), quality=95)
            else:
                if ext != ".pdf":
                    p = p.with_suffix(".pdf")
                front_hi = self.front_card.current_image
                back_hi = self.back_card.current_image
                if self.front_card.source_path and Path(self.front_card.source_path).suffix.lower() == ".pdf":
                    front_hi, _ = load_cover_source(self.front_card.source_path, self.front_card.current_page, dpi=self.config.dpi)
                if self.back_card.source_path and Path(self.back_card.source_path).suffix.lower() == ".pdf":
                    back_hi, _ = load_cover_source(self.back_card.source_path, self.back_card.current_page, dpi=self.config.dpi)
                export_a3_cover_to_pdf(front_hi, back_hi, self.config, p)
            QMessageBox.information(self, "تم الحفظ", f"تم حفظ الغلاف بنجاح:\n{p.name}")
        except Exception as exc:
            QMessageBox.warning(self, "خطأ في الحفظ", str(exc))
