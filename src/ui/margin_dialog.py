from __future__ import annotations

from dataclasses import replace
from typing import List, Optional

from PIL import Image, ImageDraw
from ..qt_compat import QtCore, QtGui, QtWidgets, event_pos

QPointF = QtCore.QPointF
QRectF = QtCore.QRectF
Qt = QtCore.Qt
pyqtSignal = QtCore.pyqtSignal
QColor = QtGui.QColor
QFont = QtGui.QFont
QGuiApplication = QtGui.QGuiApplication
QImage = QtGui.QImage
QMouseEvent = QtGui.QMouseEvent
QPainter = QtGui.QPainter
QPaintEvent = QtGui.QPaintEvent
QPen = QtGui.QPen
QComboBox = QtWidgets.QComboBox
QDialog = QtWidgets.QDialog
QDoubleSpinBox = QtWidgets.QDoubleSpinBox
QFrame = QtWidgets.QFrame
QGridLayout = QtWidgets.QGridLayout
QHBoxLayout = QtWidgets.QHBoxLayout
QLabel = QtWidgets.QLabel
QPushButton = QtWidgets.QPushButton
QSlider = QtWidgets.QSlider
QVBoxLayout = QtWidgets.QVBoxLayout
QWidget = QtWidgets.QWidget

from ..models import FileCategory, ItemStatus, PrintItem, PrintSettings
from ..print_engine import get_paper_dimensions_mm, render_live_sheet_preview_qimage
from .components import ToggleSwitch
from .icons import svg_icon


def _create_demo_preview_image() -> Image.Image:
    """Generate a clean sample document graphic when the user adjusts margins with an empty queue."""
    img = Image.new("RGB", (794, 1123), (248, 250, 252))
    dr = ImageDraw.Draw(img)
    dr.rectangle([0, 0, 793, 1122], outline=(148, 163, 184), width=3)
    # Header block
    dr.rounded_rectangle([48, 48, 746, 145], radius=12, fill=(30, 58, 138))
    dr.rounded_rectangle([420, 76, 716, 115], radius=6, fill=(255, 255, 255))
    # Two-column content lines + chart box simulating a real printed document
    dr.rounded_rectangle([48, 180, 360, 410], radius=10, fill=(224, 231, 255), outline=(99, 102, 241), width=2)
    for y in range(185, 410, 34):
        dr.rounded_rectangle([390, y, 746, y + 18], radius=4, fill=(71, 85, 105))
    for y in range(450, 1030, 38):
        w_left = 110 if (y // 38) % 4 == 3 else 48
        dr.rounded_rectangle([w_left, y, 746, y + 18], radius=4, fill=(100, 116, 139))
    dr.rounded_rectangle([320, 1058, 474, 1082], radius=5, fill=(148, 163, 184))
    return img


class _DraggableMarginSheetCanvas(QWidget):
    """
    Interactive Paper Sheet Canvas:
      - Renders live document page(s) inside exact physical millimeter margins.
      - Displays draggable Top, Bottom, Right, and Left margin guide lines with live mm badges!
      - Dragging any guide line updates margins in real time at 60 FPS!
    """

    marginsDragged = pyqtSignal(float, float, float, float)  # top, bottom, right, left (mm)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(330, 390)
        self.setMouseTracking(True)

        self._sheet_qimg: Optional[QImage] = None
        self._sheet_w_mm: float = 210.0
        self._sheet_h_mm: float = 297.0
        self._top_mm: float = 6.0
        self._bottom_mm: float = 6.0
        self._right_mm: float = 6.0
        self._left_mm: float = 6.0
        self._linked: bool = True
        self._show_guides: bool = True
        self._active_edge: Optional[str] = None  # 'top' | 'bottom' | 'right' | 'left'
        self._hover_edge: Optional[str] = None

    def update_preview_state(
        self,
        sheet_qimg: QImage,
        sheet_w_mm: float,
        sheet_h_mm: float,
        settings: PrintSettings,
    ) -> None:
        self._sheet_qimg = sheet_qimg
        self._sheet_w_mm = max(50.0, sheet_w_mm)
        self._sheet_h_mm = max(50.0, sheet_h_mm)
        self._top_mm = settings.margin_top_mm
        self._bottom_mm = settings.margin_bottom_mm
        self._right_mm = settings.margin_right_mm
        self._left_mm = settings.margin_left_mm
        self._linked = settings.margins_linked
        self._show_guides = True
        self.update()

    def _paper_screen_rect(self) -> QRectF:
        pad = 24.0
        avail_w = max(80.0, self.width() - 2 * pad)
        avail_h = max(80.0, self.height() - 2 * pad)
        scale = min(avail_w / self._sheet_w_mm, avail_h / self._sheet_h_mm)
        pw = self._sheet_w_mm * scale
        ph = self._sheet_h_mm * scale
        px = (self.width() - pw) / 2.0
        py = (self.height() - ph) / 2.0
        return QRectF(px, py, pw, ph)

    def _guide_positions(self, r: QRectF) -> dict[str, float]:
        px_per_mm_x = r.width() / self._sheet_w_mm
        px_per_mm_y = r.height() / self._sheet_h_mm
        return {
            "left": r.left() + self._left_mm * px_per_mm_x,
            "right": r.right() - self._right_mm * px_per_mm_x,
            "top": r.top() + self._top_mm * px_per_mm_y,
            "bottom": r.bottom() - self._bottom_mm * px_per_mm_y,
        }

    def _hit_test_edge(self, pos: QPointF) -> Optional[str]:
        r = self._paper_screen_rect()
        if not r.adjusted(-16, -16, 16, 16).contains(pos):
            return None
        g = self._guide_positions(r)
        tol = 10.0
        candidates = []
        if r.left() - 8 <= pos.x() <= r.right() + 8:
            if abs(pos.y() - g["top"]) <= tol:
                candidates.append((abs(pos.y() - g["top"]), "top"))
            if abs(pos.y() - g["bottom"]) <= tol:
                candidates.append((abs(pos.y() - g["bottom"]), "bottom"))
        if r.top() - 8 <= pos.y() <= r.bottom() + 8:
            if abs(pos.x() - g["right"]) <= tol:
                candidates.append((abs(pos.x() - g["right"]), "right"))
            if abs(pos.x() - g["left"]) <= tol:
                candidates.append((abs(pos.x() - g["left"]), "left"))
        if not candidates:
            return None
        candidates.sort(key=lambda t: t[0])
        return candidates[0][1]

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        # Dark studio backdrop
        painter.fillRect(self.rect(), QColor(11, 17, 32, 160))

        r = self._paper_screen_rect()
        # Subtle drop shadow behind white sheet
        painter.fillRect(r.translated(4, 5), QColor(0, 0, 0, 95))

        if self._sheet_qimg is not None and not self._sheet_qimg.isNull():
            painter.drawImage(r, self._sheet_qimg)
        else:
            painter.fillRect(r, QColor("#FFFFFF"))

        # Interactive Margin Guide Lines + Draggable Grips + Live Millimeter Pills
        g = self._guide_positions(r)
        edges = [
            ("top", QPointF(r.left(), g["top"]), QPointF(r.right(), g["top"]), f"أعلى {self._top_mm:.1f} مم"),
            ("bottom", QPointF(r.left(), g["bottom"]), QPointF(r.right(), g["bottom"]), f"أسفل {self._bottom_mm:.1f} مم"),
            ("right", QPointF(g["right"], r.top()), QPointF(g["right"], r.bottom()), f"يمين {self._right_mm:.1f} مم"),
            ("left", QPointF(g["left"], r.top()), QPointF(g["left"], r.bottom()), f"يسار {self._left_mm:.1f} مم"),
        ]

        font = QFont("Cairo", 8)
        font.setBold(True)
        painter.setFont(font)

        for name, p1, p2, badge_txt in edges:
            is_hot = name in (self._active_edge, self._hover_edge)
            col = QColor("#10B981") if is_hot else QColor("#6366F1")
            pen = QPen(col)
            pen.setWidthF(2.2 if is_hot else 1.4)
            pen.setStyle(Qt.PenStyle.SolidLine if is_hot else Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawLine(p1, p2)

            # Midpoint grip handle + live mm label when hovered/dragged or spacious
            mid = QPointF((p1.x() + p2.x()) / 2.0, (p1.y() + p2.y()) / 2.0)
            painter.setPen(QPen(QColor("#FFFFFF"), 1.5))
            painter.setBrush(col)
            painter.drawEllipse(mid, 5.5 if is_hot else 4.2, 5.5 if is_hot else 4.2)

            if is_hot or self.width() >= 380:
                pill_w, pill_h = 74.0, 18.0
                if name == "top":
                    bx, by = mid.x() - pill_w / 2.0, max(r.top() - 20.0, p1.y() - 21.0)
                elif name == "bottom":
                    bx, by = mid.x() - pill_w / 2.0, min(r.bottom() + 3.0, p1.y() + 4.0)
                elif name == "right":
                    bx, by = min(self.width() - pill_w - 3.0, p1.x() + 6.0), mid.y() - pill_h / 2.0
                else:
                    bx, by = max(3.0, p1.x() - pill_w - 6.0), mid.y() - pill_h / 2.0

                pill_rect = QRectF(bx, by, pill_w, pill_h)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(15, 23, 42, 220) if not is_hot else QColor(5, 150, 105, 235))
                painter.drawRoundedRect(pill_rect, 5.0, 5.0)
                painter.setPen(QColor("#FFFFFF"))
                painter.drawText(pill_rect, int(Qt.AlignmentFlag.AlignCenter), badge_txt)

        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._active_edge = self._hit_test_edge(event_pos(event))
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event_pos(event)
        if self._active_edge is not None:
            r = self._paper_screen_rect()
            max_m_x = min(65.0, self._sheet_w_mm * 0.40)
            max_m_y = min(65.0, self._sheet_h_mm * 0.40)

            top, bottom, right, left = (
                self._top_mm,
                self._bottom_mm,
                self._right_mm,
                self._left_mm,
            )
            if self._active_edge == "top":
                val = ((pos.y() - r.top()) / max(1.0, r.height())) * self._sheet_h_mm
                top = round(max(0.0, min(max_m_y, val)), 1)
                if self._linked:
                    bottom = right = left = top
            elif self._active_edge == "bottom":
                val = ((r.bottom() - pos.y()) / max(1.0, r.height())) * self._sheet_h_mm
                bottom = round(max(0.0, min(max_m_y, val)), 1)
                if self._linked:
                    top = right = left = bottom
            elif self._active_edge == "right":
                val = ((r.right() - pos.x()) / max(1.0, r.width())) * self._sheet_w_mm
                right = round(max(0.0, min(max_m_x, val)), 1)
                if self._linked:
                    top = bottom = left = right
            elif self._active_edge == "left":
                val = ((pos.x() - r.left()) / max(1.0, r.width())) * self._sheet_w_mm
                left = round(max(0.0, min(max_m_x, val)), 1)
                if self._linked:
                    top = bottom = right = left

            self.marginsDragged.emit(top, bottom, right, left)
            return

        hovered = self._hit_test_edge(pos)
        if hovered != self._hover_edge:
            self._hover_edge = hovered
            if hovered in ("top", "bottom"):
                self.setCursor(Qt.CursorShape.SizeVerCursor)
            elif hovered in ("right", "left"):
                self.setCursor(Qt.CursorShape.SizeHorCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:
        self._active_edge = None
        self.update()


class InteractiveMarginStudioDialog(QDialog):
    """
    Full Interactive Margin Adjustment & Live Sheet Preview Studio.
    Allows dragging margins directly on the A4 sheet OR adjusting sliders/presets with instant visual feedback.
    """

    def __init__(
        self,
        settings: PrintSettings,
        queue_items: List[PrintItem],
        initial_item: Optional[PrintItem] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setWindowTitle("ضبط الهوامش والمعاينة التفاعلية الحية قبل الطباعة")

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            av = screen.availableGeometry()
            self.resize(min(880, int(av.width() * 0.86)), min(610, int(av.height() * 0.86)))
        else:
            self.resize(850, 580)

        self._target_settings = settings
        self.working = replace(settings)
        self._ready_items = [
            it for it in queue_items if it.status != ItemStatus.ERROR and it.page_count > 0
        ]
        self._demo_item: Optional[PrintItem] = None
        self._current_item: Optional[PrintItem] = initial_item if (initial_item and initial_item.page_count > 0) else (self._ready_items[0] if self._ready_items else None)
        self._page_idx: int = 0
        self._syncing = False

        self._build_ui()
        self._sync_controls_from_working()
        self._rerender_sheet()

    def _get_or_build_preview_item(self) -> PrintItem:
        if self._current_item is not None and self._current_item.page_count > 0:
            return self._current_item
        if self._demo_item is None:
            from ..archive_helper import SESSION_TEMP

            demo_png = SESSION_TEMP.base_dir / "margin_demo_doc.png"
            if not demo_png.exists():
                _create_demo_preview_image().save(demo_png)
            self._demo_item = PrintItem(
                original_path=str(demo_png),
                working_path=str(demo_png),
                display_name="نموذج مستند تجريبي لمعاينة الهوامش",
                category=FileCategory.IMAGE,
                page_count=1,
                status=ItemStatus.READY,
            )
        return self._demo_item

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        # 1. Right Panel: Margin Sliders, Presets, Link Toggle & Scale Mode
        ctrl_card = QFrame()
        ctrl_card.setObjectName("Card")
        ctrl_card.setFixedWidth(360)
        c_lay = QVBoxLayout(ctrl_card)
        c_lay.setContentsMargins(14, 12, 14, 12)
        c_lay.setSpacing(8)

        title = QLabel("📐 تظبيط الهوامش (بالمليمتر)")
        title.setObjectName("SectionHeader")
        c_lay.addWidget(title)

        hint = QLabel(
            "حرّك المؤشرات أدناه أو اسحب خطوط الهوامش بالماوس مباشرة على الورقة اليسرى لمعاينة النتيجة لحظياً."
        )
        hint.setObjectName("PageSubtitle")
        hint.setWordWrap(True)
        c_lay.addWidget(hint)

        # Quick Presets Grid
        c_lay.addWidget(self._cap("قوالب هوامش سريعة جاهزة"))
        p_grid = QGridLayout()
        p_grid.setSpacing(5)
        presets = [
            ("بدون حواف (0 مم)", (0.0, 0.0, 0.0, 0.0, True)),
            ("ضيق قياسي (6 مم)", (6.0, 6.0, 6.0, 6.0, True)),
            ("عادي متوازن (12 مم)", (12.0, 12.0, 12.0, 12.0, True)),
            ("تكعيب عربي (يمين 22)", (8.0, 8.0, 22.0, 8.0, False)),
            ("تكعيب إنجليزي (يسار 22)", (8.0, 8.0, 8.0, 22.0, False)),
            ("عريض للملاحظات (22 مم)", (22.0, 22.0, 22.0, 22.0, True)),
        ]
        for idx, (lbl_txt, vals) in enumerate(presets):
            btn = QPushButton(lbl_txt)
            btn.clicked.connect(lambda _c=False, v=vals: self._apply_preset(*v))
            p_grid.addWidget(btn, idx // 2, idx % 2)
        c_lay.addLayout(p_grid)

        self.link_toggle = ToggleSwitch("ربط الهوامش الأربعة معاً بنفس المقاس")
        self.link_toggle.stateChanged.connect(self._on_link_toggled)
        c_lay.addWidget(self.link_toggle)

        # 4 Directional Sliders + Spinboxes
        self.top_spin, self.top_slider = self._add_margin_row(c_lay, "الهامش العلوي (أعلى):", "top")
        self.bottom_spin, self.bottom_slider = self._add_margin_row(c_lay, "الهامش السفلي (أسفل):", "bottom")
        self.right_spin, self.right_slider = self._add_margin_row(c_lay, "الهامش الأيمن (يمين):", "right")
        self.left_spin, self.left_slider = self._add_margin_row(c_lay, "الهامش الأيسر (يسار):", "left")

        # Content Scale Mode inside Margins
        c_lay.addWidget(self._cap("تفاعل المحتوى مع الهوامش"))
        self.scale_combo = QComboBox()
        self.scale_combo.addItem("ملاءمة المحتوى داخل الهوامش (Fit)", "fit")
        self.scale_combo.addItem("تصغير الكبير فقط داخل الهوامش", "shrink_only")
        self.scale_combo.addItem("ملء المساحة داخل الهوامش بالكامل (Fill)", "fill")
        self.scale_combo.addItem("الحجم الأصلي 100%", "actual")
        self.scale_combo.currentIndexChanged.connect(self._on_scale_changed)
        c_lay.addWidget(self.scale_combo)

        self.guides_toggle = ToggleSwitch("إظهار خطوط الهوامش في المعاينة المصغرة")
        self.guides_toggle.stateChanged.connect(self._on_guides_toggled)
        c_lay.addWidget(self.guides_toggle)

        c_lay.addStretch()

        # Action Buttons
        act_row = QHBoxLayout()
        cancel_btn = QPushButton("إلغاء")
        cancel_btn.clicked.connect(self.reject)

        apply_btn = QPushButton("  تطبيق الهوامش وحفظ")
        apply_btn.setObjectName("PrintCtaBtn")
        apply_btn.setIcon(svg_icon("check_circle", "#FFFFFF", 15))
        apply_btn.clicked.connect(self._save_and_accept)

        act_row.addWidget(cancel_btn)
        act_row.addWidget(apply_btn, 1)
        c_lay.addLayout(act_row)

        # 2. Left Panel: Interactive Live Paper Sheet Canvas + File/Page Switcher
        prev_card = QFrame()
        prev_card.setObjectName("Card")
        p_lay = QVBoxLayout(prev_card)
        p_lay.setContentsMargins(12, 10, 12, 10)
        p_lay.setSpacing(7)

        nav_bar = QHBoxLayout()
        nav_bar.setSpacing(6)

        self.file_combo = QComboBox()
        if self._ready_items:
            for it in self._ready_items:
                self.file_combo.addItem(it.display_name, it.id)
            if self._current_item:
                idx = self.file_combo.findData(self._current_item.id)
                if idx >= 0:
                    self.file_combo.setCurrentIndex(idx)
        else:
            self.file_combo.addItem("نموذج مستند تجريبي لمعاينة الهوامش", "demo")
        self.file_combo.currentIndexChanged.connect(self._on_file_switched)
        nav_bar.addWidget(self.file_combo, 1)

        self.prev_btn = QPushButton()
        self.prev_btn.setIcon(svg_icon("chevron_right", "#94A3B8", 14))
        self.prev_btn.setFixedWidth(28)
        self.prev_btn.clicked.connect(self._prev_page)

        self.page_lbl = QLabel("صفحة 1")
        self.page_lbl.setObjectName("FieldLabel")

        self.next_btn = QPushButton()
        self.next_btn.setIcon(svg_icon("chevron_left", "#94A3B8", 14))
        self.next_btn.setFixedWidth(28)
        self.next_btn.clicked.connect(self._next_page)

        nav_bar.addWidget(self.prev_btn)
        nav_bar.addWidget(self.page_lbl)
        nav_bar.addWidget(self.next_btn)
        p_lay.addLayout(nav_bar)

        self.canvas = _DraggableMarginSheetCanvas(self)
        self.canvas.marginsDragged.connect(self._on_canvas_dragged)
        p_lay.addWidget(self.canvas, 1)

        self.printable_dim_lbl = QLabel()
        self.printable_dim_lbl.setObjectName("PageSubtitle")
        self.printable_dim_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        p_lay.addWidget(self.printable_dim_lbl)

        root.addWidget(ctrl_card)
        root.addWidget(prev_card, 1)

    @staticmethod
    def _cap(text: str) -> QLabel:
        l = QLabel(text)
        l.setObjectName("FieldLabel")
        return l

    def _add_margin_row(
        self, parent_lay: QVBoxLayout, label_txt: str, side: str
    ):
        row = QHBoxLayout()
        row.setSpacing(6)
        lbl = QLabel(label_txt)
        lbl.setFixedWidth(120)

        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, 650)  # tenths of mm (0.0 .. 65.0 mm)

        spin = QDoubleSpinBox()
        spin.setRange(0.0, 65.0)
        spin.setDecimals(1)
        spin.setSingleStep(1.0)
        spin.setSuffix(" مم")
        spin.setFixedWidth(82)

        slider.valueChanged.connect(
            lambda v, s=side: self._on_margin_edited(s, v / 10.0)
        )
        spin.valueChanged.connect(
            lambda v, s=side: self._on_margin_edited(s, v)
        )

        row.addWidget(lbl)
        row.addWidget(slider, 1)
        row.addWidget(spin)
        parent_lay.addLayout(row)
        return spin, slider

    def _sync_controls_from_working(self) -> None:
        self._syncing = True
        try:
            self.link_toggle.setChecked(self.working.margins_linked)
            self.guides_toggle.setChecked(self.working.show_margin_guides)

            pairs = [
                (self.top_spin, self.top_slider, self.working.margin_top_mm),
                (self.bottom_spin, self.bottom_slider, self.working.margin_bottom_mm),
                (self.right_spin, self.right_slider, self.working.margin_right_mm),
                (self.left_spin, self.left_slider, self.working.margin_left_mm),
            ]
            for sp, sl, val in pairs:
                sp.setValue(val)
                sl.setValue(int(round(val * 10)))

            idx = self.scale_combo.findData(self.working.scale_mode)
            if idx >= 0:
                self.scale_combo.setCurrentIndex(idx)
        finally:
            self._syncing = False

    def _apply_preset(
        self, top: float, bottom: float, right: float, left: float, linked: bool
    ) -> None:
        self.working.margins_linked = linked
        self.working.margin_top_mm = top
        self.working.margin_bottom_mm = bottom
        self.working.margin_right_mm = right
        self.working.margin_left_mm = left
        self._sync_controls_from_working()
        self._rerender_sheet()

    def _on_link_toggled(self) -> None:
        if self._syncing:
            return
        self.working.margins_linked = self.link_toggle.isChecked()
        if self.working.margins_linked:
            v = self.working.margin_top_mm
            self.working.margin_bottom_mm = v
            self.working.margin_right_mm = v
            self.working.margin_left_mm = v
            self._sync_controls_from_working()
        self._rerender_sheet()

    def _on_margin_edited(self, side: str, val_mm: float) -> None:
        if self._syncing:
            return
        v = round(max(0.0, min(65.0, val_mm)), 1)
        if self.working.margins_linked:
            self.working.margin_top_mm = v
            self.working.margin_bottom_mm = v
            self.working.margin_right_mm = v
            self.working.margin_left_mm = v
        else:
            setattr(self.working, f"margin_{side}_mm", v)
        self._sync_controls_from_working()
        self._rerender_sheet()

    def _on_canvas_dragged(
        self, top: float, bottom: float, right: float, left: float
    ) -> None:
        self.working.margin_top_mm = top
        self.working.margin_bottom_mm = bottom
        self.working.margin_right_mm = right
        self.working.margin_left_mm = left
        self._sync_controls_from_working()
        self._rerender_sheet()

    def _on_scale_changed(self) -> None:
        if self._syncing:
            return
        self.working.scale_mode = str(self.scale_combo.currentData())
        self._rerender_sheet()

    def _on_guides_toggled(self) -> None:
        if self._syncing:
            return
        self.working.show_margin_guides = self.guides_toggle.isChecked()

    def _on_file_switched(self, idx: int) -> None:
        if 0 <= idx < len(self._ready_items):
            self._current_item = self._ready_items[idx]
            self._page_idx = 0
            self._rerender_sheet()

    def _prev_page(self) -> None:
        step = max(1, self.working.pages_per_sheet)
        if self._page_idx - step >= 0:
            self._page_idx -= step
            self._rerender_sheet()

    def _next_page(self) -> None:
        item = self._get_or_build_preview_item()
        step = max(1, self.working.pages_per_sheet)
        if self._page_idx + step < item.page_count:
            self._page_idx += step
            self._rerender_sheet()

    def _rerender_sheet(self) -> None:
        item = self._get_or_build_preview_item()
        step = max(1, self.working.pages_per_sheet)
        self.prev_btn.setEnabled(self._page_idx >= step)
        self.next_btn.setEnabled(self._page_idx + step < item.page_count)
        self.page_lbl.setText(f"صفحة {self._page_idx + 1} / {item.page_count}")

        # Canvas draws its own crisp vector interactive handles & shaded guides!
        qimg, sw_mm, sh_mm, is_land = render_live_sheet_preview_qimage(
            item=item,
            start_page_idx=self._page_idx,
            settings=self.working,
            preview_dpi=115,
            draw_guides=True,
        )
        self.canvas.update_preview_state(qimg, sw_mm, sh_mm, self.working)

        net_w = max(0.0, sw_mm - self.working.margin_left_mm - self.working.margin_right_mm)
        net_h = max(0.0, sh_mm - self.working.margin_top_mm - self.working.margin_bottom_mm)
        orient_ar = "أفقي" if is_land else "عمودي"
        self.printable_dim_lbl.setText(
            f"الورقة: {self.working.paper_size} ({orient_ar} {sw_mm:.0f}×{sh_mm:.0f} مم)   |   "
            f"صافي مساحة الطباعة بعد الهوامش: {net_w:.1f} × {net_h:.1f} مم"
        )

    def _save_and_accept(self) -> None:
        self._target_settings.margin_top_mm = self.working.margin_top_mm
        self._target_settings.margin_bottom_mm = self.working.margin_bottom_mm
        self._target_settings.margin_right_mm = self.working.margin_right_mm
        self._target_settings.margin_left_mm = self.working.margin_left_mm
        self._target_settings.margins_linked = self.working.margins_linked
        self._target_settings.scale_mode = self.working.scale_mode
        self._target_settings.show_margin_guides = self.working.show_margin_guides
        self.accept()
