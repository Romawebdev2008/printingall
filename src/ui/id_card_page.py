from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional, Tuple

import numpy as np
from PIL import Image
from ..qt_compat import QtCore, QtGui, QtWidgets, event_pos

QPointF = QtCore.QPointF
QRectF = QtCore.QRectF
Qt = QtCore.Qt
pyqtSignal = QtCore.pyqtSignal
QColor = QtGui.QColor
QDragEnterEvent = QtGui.QDragEnterEvent
QDropEvent = QtGui.QDropEvent
QGuiApplication = QtGui.QGuiApplication
QMouseEvent = QtGui.QMouseEvent
QPainter = QtGui.QPainter
QPaintEvent = QtGui.QPaintEvent
QPen = QtGui.QPen
QPixmap = QtGui.QPixmap
QPolygonF = QtGui.QPolygonF
QResizeEvent = QtGui.QResizeEvent
QDialog = QtWidgets.QDialog
QFileDialog = QtWidgets.QFileDialog
QFrame = QtWidgets.QFrame
QGridLayout = QtWidgets.QGridLayout
QHBoxLayout = QtWidgets.QHBoxLayout
QLabel = QtWidgets.QLabel
QLineEdit = QtWidgets.QLineEdit
QMessageBox = QtWidgets.QMessageBox
QPushButton = QtWidgets.QPushButton
QScrollArea = QtWidgets.QScrollArea
QSlider = QtWidgets.QSlider
QSpinBox = QtWidgets.QSpinBox
QVBoxLayout = QtWidgets.QVBoxLayout
QWidget = QtWidgets.QWidget

from ..archive_helper import SESSION_TEMP
from ..converter import pil_to_qimage
from ..id_card_engine import (
    IdCardLayoutConfig,
    _order_quad_points,
    auto_crop_and_straighten_card,
    compose_id_card_a4_sheet,
    export_id_card_sheet_to_pdf,
    load_card_image,
    warp_perspective_pil,
)
from .components import SegmentedControl, ToggleSwitch
from .icons import svg_icon, svg_pixmap

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}


def warp_perspective_from_corners(
    pil_img: Image.Image, corners_xy: List[Tuple[float, float]]
) -> Image.Image:
    """Warp an arbitrary 4-corner polygon on `pil_img` into a flat rectangular ID card."""
    return warp_perspective_pil(pil_img, corners_xy)


class _PerspectiveCropCanvas(QWidget):
    """Interactive 4-corner perspective canvas allowing free corner dragging."""

    def __init__(self, pil_img: Image.Image, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(400, 260)
        self.setMouseTracking(True)
        self._pil_img = pil_img
        self._qpix = QPixmap.fromImage(pil_to_qimage(pil_img))
        self._drag_idx: Optional[int] = None
        # Normalized [0..1] corners: TL, TR, BR, BL
        self._norm_pts: List[List[float]] = [
            [0.06, 0.06],
            [0.94, 0.06],
            [0.94, 0.94],
            [0.06, 0.94],
        ]

    def set_image(self, pil_img: Image.Image, reset_box: bool = True) -> None:
        self._pil_img = pil_img
        self._qpix = QPixmap.fromImage(pil_to_qimage(pil_img))
        if reset_box:
            self.reset_to_full(inset=0.05)
        self.update()

    def reset_to_full(self, inset: float = 0.0) -> None:
        self._norm_pts = [
            [inset, inset],
            [1.0 - inset, inset],
            [1.0 - inset, 1.0 - inset],
            [inset, 1.0 - inset],
        ]
        self.update()

    def get_image_corners(self) -> List[Tuple[float, float]]:
        w, h = self._pil_img.size
        return [(nx * w, ny * h) for nx, ny in self._norm_pts]

    def _image_draw_rect(self) -> QRectF:
        pad = 20.0
        avail_w = max(50.0, self.width() - 2 * pad)
        avail_h = max(50.0, self.height() - 2 * pad)
        iw, ih = max(1, self._qpix.width()), max(1, self._qpix.height())
        scale = min(avail_w / iw, avail_h / ih)
        dw, dh = iw * scale, ih * scale
        dx = (self.width() - dw) / 2.0
        dy = (self.height() - dh) / 2.0
        return QRectF(dx, dy, dw, dh)

    def _widget_pts(self) -> List[QPointF]:
        r = self._image_draw_rect()
        return [
            QPointF(r.x() + nx * r.width(), r.y() + ny * r.height())
            for nx, ny in self._norm_pts
        ]

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        r = self._image_draw_rect()
        painter.drawPixmap(r.toRect(), self._qpix)

        pts = self._widget_pts()
        poly = QPolygonF(pts)

        # Translucent indigo fill inside quad
        painter.setBrush(QColor(99, 102, 241, 48))
        pen = QPen(QColor("#818CF8"))
        pen.setWidthF(2.4)
        painter.setPen(pen)
        painter.drawPolygon(poly)

        # Draw 4 draggable corner handles
        for idx, pt in enumerate(pts):
            active = idx == self._drag_idx
            rad = 10.0 if active else 8.0
            painter.setBrush(QColor("#10B981" if active else "#6366F1"))
            painter.setPen(QPen(QColor("#FFFFFF"), 2.2))
            painter.drawEllipse(pt, rad, rad)

        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event_pos(event)
            pts = self._widget_pts()
            best_i = None
            best_d = 24.0
            for i, pt in enumerate(pts):
                dist = ((pos.x() - pt.x()) ** 2 + (pos.y() - pt.y()) ** 2) ** 0.5
                if dist <= best_d:
                    best_d = dist
                    best_i = i
            self._drag_idx = best_i
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event_pos(event)
        if self._drag_idx is not None:
            r = self._image_draw_rect()
            nx = min(1.0, max(0.0, (pos.x() - r.x()) / max(1.0, r.width())))
            ny = min(1.0, max(0.0, (pos.y() - r.y()) / max(1.0, r.height())))
            self._norm_pts[self._drag_idx] = [nx, ny]
            self.update()
        else:
            pts = self._widget_pts()
            near = any(
                ((pos.x() - pt.x()) ** 2 + (pos.y() - pt.y()) ** 2) ** 0.5 <= 20.0
                for pt in pts
            )
            self.setCursor(
                Qt.CursorShape.CrossCursor
                if near
                else Qt.CursorShape.ArrowCursor
            )

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:
        self._drag_idx = None
        self.update()


class InteractiveCardCropDialog(QDialog):
    """4-Corner Perspective Straightener & Manual Crop Dialog for crooked ID card photos."""

    def __init__(
        self,
        raw_pil_img: Image.Image,
        side_title: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setWindowTitle(f"قص واستعدال زوايا البطاقة — {side_title}")
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            av = screen.availableGeometry()
            self.resize(min(740, int(av.width() * 0.84)), min(530, int(av.height() * 0.84)))
        else:
            self.resize(700, 500)

        self._working_raw = raw_pil_img.copy()
        self.cropped_result: Optional[Image.Image] = None

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        hint = QLabel(
            "اسحب الدوائر الأربع وضعها على زوايا البطاقة الأربع، وسيقوم البرنامج بقص الخلفية واستعدال أي ميل تلقائياً!"
        )
        hint.setObjectName("PageSubtitle")
        root.addWidget(hint)

        self.canvas = _PerspectiveCropCanvas(self._working_raw, self)
        root.addWidget(self.canvas, 1)

        bar = QHBoxLayout()
        btn_rot = QPushButton("  تدوير الصورة 90°")
        btn_rot.setIcon(svg_icon("rotate_cw", "#818CF8", 16))
        btn_rot.clicked.connect(self._rotate_raw)

        btn_full = QPushButton("تحديد كامل الصورة")
        btn_full.clicked.connect(lambda: self.canvas.reset_to_full(0.0))

        btn_auto = QPushButton("  قص ذكي تلقائي")
        btn_auto.setIcon(svg_icon("wand", "#FBBF24", 16))
        btn_auto.clicked.connect(self._apply_auto)

        btn_cancel = QPushButton("إلغاء")
        btn_cancel.clicked.connect(self.reject)

        btn_apply = QPushButton("  قص واستعدال البطاقة")
        btn_apply.setObjectName("PrintCtaBtn")
        btn_apply.setStyleSheet("font-size: 10pt; padding: 8px 18px;")
        btn_apply.setIcon(svg_icon("crop", "#FFFFFF", 16))
        btn_apply.clicked.connect(self._apply_manual_warp)

        bar.addWidget(btn_rot)
        bar.addWidget(btn_full)
        bar.addWidget(btn_auto)
        bar.addStretch()
        bar.addWidget(btn_cancel)
        bar.addWidget(btn_apply)
        root.addLayout(bar)

    def _rotate_raw(self) -> None:
        self._working_raw = self._working_raw.rotate(-90, expand=True)
        self.canvas.set_image(self._working_raw, reset_box=True)

    def _apply_auto(self) -> None:
        cropped, found = auto_crop_and_straighten_card(self._working_raw)
        if found:
            self.cropped_result = cropped
            self.accept()
        else:
            QMessageBox.information(
                self,
                "قص تلقائي",
                "لم يتم العثور على حواف خارجية منفصلة بوضوح — يمكنك سحب الزوايا الأربع يدوياً بكل سهولة.",
            )

    def _apply_manual_warp(self) -> None:
        corners = self.canvas.get_image_corners()
        self.cropped_result = warp_perspective_from_corners(
            self._working_raw, corners
        )
        self.accept()


class CardSideSlotWidget(QFrame):
    """Interactive Front or Back ID Card slot with drag-drop, rotation, auto-crop & manual 4-corner crop."""

    imageChanged = pyqtSignal()
    pairDropped = pyqtSignal(str, str)  # when user drops 2 images onto one slot!

    def __init__(
        self,
        side_title: str,
        placeholder_hint: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SubtleCard")
        self.setAcceptDrops(True)
        self.side_title = side_title
        self.placeholder_hint = placeholder_hint

        self.raw_image: Optional[Image.Image] = None
        self.current_image: Optional[Image.Image] = None
        self.auto_crop_on_load: bool = True
        self._was_auto_cropped: bool = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(9, 7, 9, 7)
        lay.setSpacing(4)

        # Header
        top = QHBoxLayout()
        ico = QLabel()
        ico.setPixmap(svg_pixmap("id_card", "#818CF8", 15))
        top.addWidget(ico)

        title_lbl = QLabel(side_title)
        title_lbl.setStyleSheet("font-weight: 700; font-size: 8.8pt;")
        top.addWidget(title_lbl)

        self.badge_lbl = QLabel("")
        self.badge_lbl.setVisible(False)
        self.badge_lbl.setStyleSheet(
            "background-color: rgba(16, 185, 129, 0.16); color: #10B981; "
            "border-radius: 6px; padding: 0px 6px; font-size: 7.5pt; font-weight: 700;"
        )
        top.addWidget(self.badge_lbl)
        top.addStretch()

        pick_btn = QPushButton("اختيار")
        pick_btn.setObjectName("GhostToolBtn")
        pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        pick_btn.clicked.connect(self.browse_image)
        top.addWidget(pick_btn)
        lay.addLayout(top)

        # Preview Box
        self.preview_lbl = QLabel(placeholder_hint)
        self.preview_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_lbl.setFixedHeight(84)
        self.preview_lbl.setWordWrap(True)
        self.preview_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview_lbl.setObjectName("PageSubtitle")
        self.preview_lbl.setStyleSheet(
            "border: 1.5px dashed rgba(99, 102, 241, 0.45); "
            "border-radius: 10px; padding: 6px; background: rgba(99, 102, 241, 0.05);"
        )
        lay.addWidget(self.preview_lbl)

        # Mini Edit Tools Row
        tools = QHBoxLayout()
        tools.setSpacing(2)

        self.btn_crop = QPushButton(" قص")
        self.btn_crop.setObjectName("GhostToolBtn")
        self.btn_crop.setIcon(svg_icon("crop", "#818CF8", 13))
        self.btn_crop.setToolTip("قص الخلفية واستعدال ميل البطاقة يدوياً من الزوايا الأربع")
        self.btn_crop.clicked.connect(self._open_manual_crop)
        tools.addWidget(self.btn_crop)

        self.btn_auto = QPushButton(" تلقائي")
        self.btn_auto.setObjectName("GhostToolBtn")
        self.btn_auto.setIcon(svg_icon("wand", "#F59E0B", 13))
        self.btn_auto.setToolTip("اكتشاف حواف البطاقة وقصها تلقائياً")
        self.btn_auto.clicked.connect(self._run_auto_crop)
        tools.addWidget(self.btn_auto)

        self.btn_rot_l = QPushButton()
        self.btn_rot_l.setObjectName("GhostToolBtn")
        self.btn_rot_l.setIcon(svg_icon("rotate_ccw", "#94A3B8", 14))
        self.btn_rot_l.setToolTip("تدوير لليسار 90°")
        self.btn_rot_l.clicked.connect(lambda: self._rotate(90))
        tools.addWidget(self.btn_rot_l)

        self.btn_rot_r = QPushButton()
        self.btn_rot_r.setObjectName("GhostToolBtn")
        self.btn_rot_r.setIcon(svg_icon("rotate_cw", "#94A3B8", 14))
        self.btn_rot_r.setToolTip("تدوير لليمين 90°")
        self.btn_rot_r.clicked.connect(lambda: self._rotate(-90))
        tools.addWidget(self.btn_rot_r)

        tools.addStretch()

        self.btn_clear = QPushButton()
        self.btn_clear.setObjectName("GhostToolBtn")
        self.btn_clear.setIcon(svg_icon("x", "#EF4444", 14))
        self.btn_clear.setToolTip("إزالة الصورة")
        self.btn_clear.clicked.connect(self.clear_image)
        tools.addWidget(self.btn_clear)

        lay.addLayout(tools)
        self._sync_ui()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.current_image is None
            and self.preview_lbl.geometry().contains(event.pos())
        ):
            self.browse_image()
        super().mousePressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        files = [
            u.toLocalFile()
            for u in event.mimeData().urls()
            if u.isLocalFile()
            and Path(u.toLocalFile()).suffix.lower() in IMAGE_EXTENSIONS
        ]
        if len(files) >= 2:
            self.pairDropped.emit(files[0], files[1])
            event.acceptProposedAction()
        elif len(files) == 1:
            self.load_from_path(files[0])
            event.acceptProposedAction()

    def browse_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            f"اختر صورة — {self.side_title}",
            "",
            "الصور (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff)",
        )
        if path:
            self.load_from_path(path)

    def load_from_path(self, path: str | Path) -> None:
        try:
            img = load_card_image(path)
        except Exception as exc:
            QMessageBox.warning(self, "خطأ في الصورة", f"تعذر فتح الصورة:\n{exc}")
            return

        self.raw_image = img
        self._was_auto_cropped = False
        if self.auto_crop_on_load:
            cropped, detected = auto_crop_and_straighten_card(img)
            if detected:
                self.current_image = cropped
                self._was_auto_cropped = True
            else:
                self.current_image = img.copy()
        else:
            self.current_image = img.copy()

        self._sync_ui()
        self.imageChanged.emit()

    def set_direct_images(
        self,
        raw: Optional[Image.Image],
        current: Optional[Image.Image],
        auto_cropped: bool = False,
    ) -> None:
        self.raw_image = raw
        self.current_image = current
        self._was_auto_cropped = auto_cropped
        self._sync_ui()

    def clear_image(self) -> None:
        self.raw_image = None
        self.current_image = None
        self._was_auto_cropped = False
        self._sync_ui()
        self.imageChanged.emit()

    def _rotate(self, degrees_ccw: int) -> None:
        if self.current_image is None:
            return
        self.current_image = self.current_image.rotate(degrees_ccw, expand=True)
        self._sync_ui()
        self.imageChanged.emit()

    def _run_auto_crop(self) -> None:
        if self.raw_image is None:
            return
        cropped, detected = auto_crop_and_straighten_card(self.raw_image)
        if detected:
            self.current_image = cropped
            self._was_auto_cropped = True
            self._sync_ui()
            self.imageChanged.emit()
        else:
            self._open_manual_crop()

    def _open_manual_crop(self) -> None:
        source = self.raw_image or self.current_image
        if source is None:
            return
        dlg = InteractiveCardCropDialog(source, self.side_title, self.window())
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.cropped_result is not None:
            self.current_image = dlg.cropped_result
            self._was_auto_cropped = True
            self._sync_ui()
            self.imageChanged.emit()

    def _sync_ui(self) -> None:
        has_img = self.current_image is not None
        for b in (
            self.btn_crop,
            self.btn_auto,
            self.btn_rot_l,
            self.btn_rot_r,
            self.btn_clear,
        ):
            b.setEnabled(has_img)

        self.badge_lbl.setVisible(has_img and self._was_auto_cropped)
        if has_img and self._was_auto_cropped:
            self.badge_lbl.setText("مستعدلة ✓")

        if not has_img:
            self.preview_lbl.setPixmap(QPixmap())
            self.preview_lbl.setText(self.placeholder_hint)
            return

        qimg = pil_to_qimage(self.current_image)
        pix = QPixmap.fromImage(qimg).scaled(
            180,
            76,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.preview_lbl.setText("")
        self.preview_lbl.setPixmap(pix)


class IdCardStudioPage(QWidget):
    """
    Dedicated National ID & Card Merging Studio:
      - Front & Back card upload/drag-drop, 4-corner perspective cropper, OpenCV smart crop
      - Photocopier & Color Scanner background-whitening filters
      - Exact physical 85.6 x 54 mm sizing + 1, 2, 3, 4, or 8 copies on one A4 page
      - Instant Print, Add to Batch Queue, or Export PDF/PNG
    """

    addMergedPdfToQueue = pyqtSignal(str)  # emits generated PDF path
    printMergedPdfNow = pyqtSignal(str, int)  # emits (generated PDF path, sheet_copies)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.config = IdCardLayoutConfig()
        self._last_preview_pil: Optional[Image.Image] = None

        root = QHBoxLayout(self)
        root.setContentsMargins(2, 2, 2, 4)
        root.setSpacing(12)

        # 1. Right Panel: Card Slots & Layout Controls
        controls_card = QFrame()
        controls_card.setObjectName("Card")
        c_outer = QVBoxLayout(controls_card)
        c_outer.setContentsMargins(4, 4, 4, 4)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("ScrollBody")
        scroll.setWidget(body)
        c_outer.addWidget(scroll)

        c_lay = QVBoxLayout(body)
        c_lay.setContentsMargins(10, 8, 10, 8)
        c_lay.setSpacing(6)

        # Top Quick Bar
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)

        btn_pick_pair = QPushButton("  اختيار صورتي البطاقة معاً (وش وضهر)")
        btn_pick_pair.setObjectName("AccentBtn")
        btn_pick_pair.setIcon(svg_icon("id_card", "#FFFFFF", 17))
        btn_pick_pair.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_pick_pair.clicked.connect(self._pick_both_sides)
        top_bar.addWidget(btn_pick_pair, 1)

        btn_swap = QPushButton(" تبديل الوجهين")
        btn_swap.setIcon(svg_icon("swap", "#818CF8", 15))
        btn_swap.clicked.connect(self._swap_sides)
        top_bar.addWidget(btn_swap)

        btn_reset = QPushButton(" تفريغ")
        btn_reset.setObjectName("DangerBtn")
        btn_reset.setIcon(svg_icon("trash", "#EF4444", 14))
        btn_reset.clicked.connect(self._clear_both)
        top_bar.addWidget(btn_reset)
        c_lay.addLayout(top_bar)

        # Front & Back Slots side-by-side
        slots_row = QHBoxLayout()
        slots_row.setSpacing(10)

        self.front_slot = CardSideSlotWidget(
            "وجه البطاقة",
            "اسحب صورة وش البطاقة هنا\nأو اضغط للاختيار",
            self,
        )
        self.back_slot = CardSideSlotWidget(
            "ظهر البطاقة",
            "اسحب صورة ضهر البطاقة هنا\nأو اضغط للاختيار",
            self,
        )
        self.front_slot.imageChanged.connect(self._refresh_a4_preview)
        self.back_slot.imageChanged.connect(self._refresh_a4_preview)
        self.front_slot.pairDropped.connect(self.load_pair_from_paths)
        self.back_slot.pairDropped.connect(self.load_pair_from_paths)

        slots_row.addWidget(self.front_slot, 1)
        slots_row.addWidget(self.back_slot, 1)
        c_lay.addLayout(slots_row)

        # Layout & Enhancement Controls
        c_lay.addWidget(self._caption("فلتر تحسين وتصفية صورة البطاقة للطباعة"))
        self.filter_seg = SegmentedControl(
            [
                ("سكانر ملون", "scanner_color"),
                ("تصوير أبيض وأسود", "scanner_bw"),
                ("رمادي ناعم", "crisp_gray"),
                ("الأصل", "original"),
            ],
            initial_value=self.config.filter_mode,
        )
        self.filter_seg.valueChanged.connect(self._on_config_changed)
        c_lay.addWidget(self.filter_seg)

        row_segs = QGridLayout()
        row_segs.setHorizontalSpacing(10)
        row_segs.setVerticalSpacing(5)

        row_segs.addWidget(self._caption("ترتيب الوش والضهر"), 0, 0)
        row_segs.addWidget(self._caption("موضع البطاقة في الورقة"), 0, 1)

        self.layout_seg = SegmentedControl(
            [("رأسي (فوق وتحت)", "vertical"), ("أفقي (جنب بعض)", "horizontal")],
            initial_value=self.config.layout_mode,
        )
        self.layout_seg.valueChanged.connect(self._on_config_changed)
        row_segs.addWidget(self.layout_seg, 1, 0)

        self.pos_seg = SegmentedControl(
            [("أعلى الوسط", "top_center"), ("منتصف الورقة", "center")],
            initial_value=self.config.vertical_position,
        )
        self.pos_seg.valueChanged.connect(self._on_config_changed)
        row_segs.addWidget(self.pos_seg, 1, 1)
        c_lay.addLayout(row_segs)

        c_lay.addWidget(
            self._caption("تكرار نسخ البطاقة الكاملة في نفس الورقة الواحدة (A4)")
        )
        self.copies_seg = SegmentedControl(
            [
                ("1 نسخة", 1),
                ("2 نسخ", 2),
                ("3 نسخ", 3),
                ("4 نسخ", 4),
                ("8 نسخ", 8),
            ],
            initial_value=self.config.copies_on_sheet,
        )
        self.copies_seg.valueChanged.connect(self._on_config_changed)
        c_lay.addWidget(self.copies_seg)

        # Scale Slider + Real Physical Size Presets
        scale_hdr = QHBoxLayout()
        self.scale_lbl = QLabel("مقاس البطاقة: 100% (8.56 × 5.40 سم)")
        self.scale_lbl.setObjectName("FieldLabel")
        scale_hdr.addWidget(self.scale_lbl)
        scale_hdr.addStretch()

        for pct, lbl_txt in ((100, "100%"), (120, "120%"), (140, "140%")):
            p_btn = QPushButton(lbl_txt)
            p_btn.setObjectName("GhostToolBtn")
            p_btn.clicked.connect(lambda _c=False, v=pct: self.scale_slider.setValue(v))
            scale_hdr.addWidget(p_btn)
        c_lay.addLayout(scale_hdr)

        self.scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.scale_slider.setRange(75, 165)
        self.scale_slider.setValue(100)
        self.scale_slider.valueChanged.connect(self._on_config_changed)
        c_lay.addWidget(self.scale_slider)

        # Compact vertical toggles & optional watermark (fits narrow screens without overflow!)
        self.auto_crop_toggle = ToggleSwitch("قص واستعدال تلقائي عند الإضافة")
        self.auto_crop_toggle.setChecked(True)
        self.auto_crop_toggle.stateChanged.connect(self._on_auto_crop_toggled)
        c_lay.addWidget(self.auto_crop_toggle)

        t_row2 = QHBoxLayout()
        t_row2.setSpacing(10)
        self.rounded_toggle = ToggleSwitch("زوايا دائرية وإطار")
        self.rounded_toggle.setChecked(True)
        self.rounded_toggle.stateChanged.connect(self._on_config_changed)
        self.guides_toggle = ToggleSwitch("خطوط قص منقطة")
        self.guides_toggle.setChecked(True)
        self.guides_toggle.stateChanged.connect(self._on_config_changed)
        t_row2.addWidget(self.rounded_toggle)
        t_row2.addWidget(self.guides_toggle)
        c_lay.addLayout(t_row2)

        self.watermark_input = QLineEdit()
        self.watermark_input.setPlaceholderText(
            "علامة مائية اختيارية فوق البطاقة (مثال: صورة خاصة بتقديم أوراق...)"
        )
        self.watermark_input.textChanged.connect(self._on_config_changed)
        c_lay.addWidget(self.watermark_input)

        c_lay.addStretch()

        # 2. Left Panel: Live A4 Sheet Preview + Print / Queue / Save Actions
        preview_card = QFrame()
        preview_card.setObjectName("Card")
        preview_card.setMinimumWidth(250)
        preview_card.setMaximumWidth(295)
        p_lay = QVBoxLayout(preview_card)
        p_lay.setContentsMargins(10, 8, 10, 8)
        p_lay.setSpacing(6)

        p_hdr = QHBoxLayout()
        p_title = QLabel("معاينة ورقة A4")
        p_title.setObjectName("SectionHeader")
        p_hdr.addWidget(p_title)
        p_hdr.addStretch()

        self.dim_badge = QLabel("A4 • 300 DPI")
        self.dim_badge.setStyleSheet(
            "background-color: rgba(99, 102, 241, 0.15); color: #818CF8; "
            "border-radius: 6px; padding: 1px 7px; font-size: 7.6pt; font-weight: 700;"
        )
        p_hdr.addWidget(self.dim_badge)
        p_lay.addLayout(p_hdr)

        # Paper Canvas Box
        self.a4_canvas_lbl = QLabel()
        self.a4_canvas_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.a4_canvas_lbl.setMinimumHeight(190)
        self.a4_canvas_lbl.setStyleSheet(
            "background-color: rgba(15, 23, 42, 0.25); "
            "border: 1px solid rgba(148, 163, 184, 0.28); border-radius: 9px; padding: 6px;"
        )
        p_lay.addWidget(self.a4_canvas_lbl, 1)

        # Direct Print Copies Row + CTA Buttons
        sheets_row = QHBoxLayout()
        sheets_row.setSpacing(8)
        sheets_row.addWidget(QLabel("عدد الورق للطباعة الفورية:"))
        self.sheet_copies_spin = QSpinBox()
        self.sheet_copies_spin.setRange(1, 200)
        self.sheet_copies_spin.setValue(1)
        sheets_row.addWidget(self.sheet_copies_spin)
        sheets_row.addStretch()
        p_lay.addLayout(sheets_row)

        self.btn_print_now = QPushButton("   طباعة البطاقة فوراً")
        self.btn_print_now.setObjectName("PrintCtaBtn")
        self.btn_print_now.setIcon(svg_icon("printer", "#FFFFFF", 18))
        self.btn_print_now.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_print_now.clicked.connect(self._on_print_now)
        p_lay.addWidget(self.btn_print_now)

        sub_actions = QHBoxLayout()
        sub_actions.setSpacing(8)

        self.btn_to_queue = QPushButton("  إضافة لطابور الطباعة")
        self.btn_to_queue.setObjectName("AccentBtn")
        self.btn_to_queue.setIcon(svg_icon("plus", "#FFFFFF", 16))
        self.btn_to_queue.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_to_queue.clicked.connect(self._on_add_to_queue)
        sub_actions.addWidget(self.btn_to_queue, 1)

        self.btn_save_file = QPushButton("  حفظ PDF / صورة")
        self.btn_save_file.setIcon(svg_icon("save", "#818CF8", 16))
        self.btn_save_file.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save_file.clicked.connect(self._on_save_as)
        sub_actions.addWidget(self.btn_save_file, 1)

        p_lay.addLayout(sub_actions)

        root.addWidget(controls_card, 7)
        root.addWidget(preview_card, 4)

        self._on_config_changed()

    @staticmethod
    def _caption(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("FieldLabel")
        return lbl

    def _has_any_side(self) -> bool:
        return (
            self.front_slot.current_image is not None
            or self.back_slot.current_image is not None
        )

    def _pick_both_sides(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "اختر صورتي وش وضهر البطاقة (يمكنك تحديد صورتين معاً)",
            "",
            "الصور (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff)",
        )
        if not files:
            return
        if len(files) >= 2:
            self.load_pair_from_paths(files[0], files[1])
        else:
            if self.front_slot.current_image is None:
                self.front_slot.load_from_path(files[0])
            else:
                self.back_slot.load_from_path(files[0])

    def load_pair_from_paths(self, front_path: str, back_path: str) -> None:
        self.front_slot.load_from_path(front_path)
        self.back_slot.load_from_path(back_path)

    def _swap_sides(self) -> None:
        f_raw, f_cur, f_ac = (
            self.front_slot.raw_image,
            self.front_slot.current_image,
            self.front_slot._was_auto_cropped,
        )
        b_raw, b_cur, b_ac = (
            self.back_slot.raw_image,
            self.back_slot.current_image,
            self.back_slot._was_auto_cropped,
        )
        self.front_slot.set_direct_images(b_raw, b_cur, b_ac)
        self.back_slot.set_direct_images(f_raw, f_cur, f_ac)
        self._refresh_a4_preview()

    def _clear_both(self) -> None:
        self.front_slot.clear_image()
        self.back_slot.clear_image()
        self._refresh_a4_preview()

    def _on_auto_crop_toggled(self) -> None:
        enabled = self.auto_crop_toggle.isChecked()
        self.front_slot.auto_crop_on_load = enabled
        self.back_slot.auto_crop_on_load = enabled

    def _on_config_changed(self, *_args) -> None:
        pct = self.scale_slider.value()
        w_cm = (8.56 * pct) / 100.0
        h_cm = (5.40 * pct) / 100.0
        self.scale_lbl.setText(f"مقاس البطاقة: {pct}% ({w_cm:.2f} × {h_cm:.2f} سم)")

        self.config.filter_mode = str(self.filter_seg.value())
        self.config.layout_mode = str(self.layout_seg.value())
        self.config.vertical_position = str(self.pos_seg.value())
        self.config.copies_on_sheet = int(self.copies_seg.value())
        self.config.scale_percent = pct
        self.config.rounded_corners = self.rounded_toggle.isChecked()
        self.config.draw_card_border = self.rounded_toggle.isChecked()
        self.config.draw_cut_guides = self.guides_toggle.isChecked()
        self.config.watermark_text = self.watermark_input.text()

        self._refresh_a4_preview()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._apply_a4_pixmap_scale()

    def _apply_a4_pixmap_scale(self) -> None:
        pix = getattr(self, "_full_a4_pix", None)
        if pix is None or pix.isNull():
            return
        max_w = max(165, self.a4_canvas_lbl.width() - 16)
        max_h = max(180, self.a4_canvas_lbl.height() - 16)
        self.a4_canvas_lbl.setPixmap(
            pix.scaled(
                max_w,
                max_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _refresh_a4_preview(self) -> None:
        has_any = self._has_any_side()
        self.btn_print_now.setEnabled(has_any)
        self.btn_to_queue.setEnabled(has_any)
        self.btn_save_file.setEnabled(has_any)

        if not has_any:
            # Render clean empty A4 page placeholder graphic
            sheet = Image.new("RGB", (420, 594), (255, 255, 255))
            qimg = pil_to_qimage(sheet)
            pix = QPixmap.fromImage(qimg)
            qp = QPainter(pix)
            qp.setPen(QColor("#94A3B8"))
            qp.drawRect(35, 55, 350, 210)
            qp.drawRect(35, 295, 350, 210)
            qp.drawText(
                QRectF(35, 55, 350, 210),
                int(Qt.AlignmentFlag.AlignCenter),
                "موضع وجه البطاقة",
            )
            qp.drawText(
                QRectF(35, 295, 350, 210),
                int(Qt.AlignmentFlag.AlignCenter),
                "موضع ظهر البطاقة",
            )
            qp.end()
            self._full_a4_pix = pix
            self._apply_a4_pixmap_scale()
            return

        sheet_pil = compose_id_card_a4_sheet(
            self.front_slot.current_image,
            self.back_slot.current_image,
            self.config,
            preview_dpi=96,
        )
        self._last_preview_pil = sheet_pil
        qimg = pil_to_qimage(sheet_pil)
        self._full_a4_pix = QPixmap.fromImage(qimg)
        self._apply_a4_pixmap_scale()

    def _generate_session_pdf(self) -> Optional[Path]:
        if not self._has_any_side():
            return None
        out_pdf = SESSION_TEMP.new_cached_pdf_path("بطاقة_شخصية_مدمجة")
        return export_id_card_sheet_to_pdf(
            self.front_slot.current_image,
            self.back_slot.current_image,
            self.config,
            out_pdf,
        )

    def _on_add_to_queue(self) -> None:
        pdf_path = self._generate_session_pdf()
        if pdf_path and pdf_path.exists():
            self.addMergedPdfToQueue.emit(str(pdf_path))

    def _on_print_now(self) -> None:
        pdf_path = self._generate_session_pdf()
        if pdf_path and pdf_path.exists():
            self.printMergedPdfNow.emit(
                str(pdf_path), self.sheet_copies_spin.value()
            )

    def _on_save_as(self) -> None:
        if not self._has_any_side():
            return
        out_path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "حفظ البطاقة المدمجة (ورقة A4 جاهزة للطباعة)",
            str(Path.home() / "Desktop" / "بطاقة_شخصية_A4.pdf"),
            "ملف PDF جاهز للطباعة (*.pdf);;صورة عالية الدقة PNG (*.png);;صورة JPG (*.jpg)",
        )
        if not out_path:
            return
        p = Path(out_path)
        ext = p.suffix.lower()
        try:
            if ext in (".png", ".jpg", ".jpeg"):
                sheet = compose_id_card_a4_sheet(
                    self.front_slot.current_image,
                    self.back_slot.current_image,
                    self.config,
                )
                sheet.save(str(p), quality=95)
            else:
                if ext != ".pdf":
                    p = p.with_suffix(".pdf")
                export_id_card_sheet_to_pdf(
                    self.front_slot.current_image,
                    self.back_slot.current_image,
                    self.config,
                    p,
                )
            QMessageBox.information(
                self, "تم الحفظ", f"تم حفظ البطاقة المدمجة بنجاح:\n{p.name}"
            )
        except Exception as exc:
            QMessageBox.warning(self, "خطأ في الحفظ", str(exc))
