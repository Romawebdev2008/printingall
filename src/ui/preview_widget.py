from __future__ import annotations

from typing import Optional

from ..qt_compat import QtCore, QtGui, QtWidgets

Qt = QtCore.Qt
pyqtSignal = QtCore.pyqtSignal
QGuiApplication = QtGui.QGuiApplication
QPixmap = QtGui.QPixmap
QResizeEvent = QtGui.QResizeEvent
QDialog = QtWidgets.QDialog
QFrame = QtWidgets.QFrame
QHBoxLayout = QtWidgets.QHBoxLayout
QLabel = QtWidgets.QLabel
QPushButton = QtWidgets.QPushButton
QScrollArea = QtWidgets.QScrollArea
QSpinBox = QtWidgets.QSpinBox
QVBoxLayout = QtWidgets.QVBoxLayout
QWidget = QtWidgets.QWidget

from ..converter import pil_to_qimage, render_item_page_pil
from ..models import ItemStatus, PrintItem, PrintSettings
from ..print_engine import render_live_sheet_preview_qimage
from .icons import svg_icon


class MiniPreviewCard(QFrame):
    """
    Compact responsive live sheet & margin preview card inside the studio inspector.
    Re-renders instantaneously whenever margins, N-up, orientation, scale, or grayscale change!
    """

    openMarginStudioRequested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._item: Optional[PrintItem] = None
        self._settings: Optional[PrintSettings] = None
        self._page_idx: int = 0
        self._grayscale: bool = False
        self._cached_full_pix: Optional[QPixmap] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 7, 9, 7)
        layout.setSpacing(4)

        hdr = QHBoxLayout()
        hdr.setSpacing(4)
        title = QLabel("معاينة الورقة")
        title.setObjectName("SectionHeader")
        hdr.addWidget(title)
        hdr.addStretch()

        self.margin_btn = QPushButton(" الهوامش")
        self.margin_btn.setObjectName("GhostToolBtn")
        self.margin_btn.setIcon(svg_icon("margins", "#10B981", 13))
        self.margin_btn.setToolTip("فتح نافذة ضبط الهوامش التفاعلية بالسحب والمعاينة المكبّرة")
        self.margin_btn.clicked.connect(self.openMarginStudioRequested.emit)
        hdr.addWidget(self.margin_btn)

        self.zoom_btn = QPushButton(" تكبير")
        self.zoom_btn.setObjectName("GhostToolBtn")
        self.zoom_btn.setIcon(svg_icon("zoom_in", "#818CF8", 13))
        self.zoom_btn.setEnabled(False)
        self.zoom_btn.clicked.connect(self._open_full_preview)
        hdr.addWidget(self.zoom_btn)
        layout.addLayout(hdr)

        self.image_label = QLabel("اختر ملفاً لمعاينة الورقة والهوامش")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setMinimumHeight(105)
        self.image_label.setMaximumHeight(160)
        self.image_label.setWordWrap(True)
        self.image_label.setObjectName("PageSubtitle")
        self.image_label.setStyleSheet(
            "border: 1px dashed rgba(148, 163, 184, 0.45); "
            "border-radius: 8px; padding: 4px; background: rgba(15, 23, 42, 0.22);"
        )
        layout.addWidget(self.image_label)

        nav = QHBoxLayout()
        nav.setSpacing(4)
        self.prev_btn = QPushButton()
        self.prev_btn.setIcon(svg_icon("chevron_right", "#94A3B8", 14))
        self.prev_btn.setFixedSize(26, 22)
        self.prev_btn.setToolTip("الصفحة السابقة")
        self.prev_btn.setEnabled(False)
        self.prev_btn.clicked.connect(self._prev_page)

        self.page_lbl = QLabel("—")
        self.page_lbl.setObjectName("FieldLabel")
        self.page_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.next_btn = QPushButton()
        self.next_btn.setIcon(svg_icon("chevron_left", "#94A3B8", 14))
        self.next_btn.setFixedSize(26, 22)
        self.next_btn.setToolTip("الصفحة التالية")
        self.next_btn.setEnabled(False)
        self.next_btn.clicked.connect(self._next_page)

        nav.addWidget(self.prev_btn)
        nav.addWidget(self.page_lbl, 1)
        nav.addWidget(self.next_btn)
        layout.addLayout(nav)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._apply_scaled_pixmap()

    def set_settings(self, settings: PrintSettings) -> None:
        self._settings = settings
        self._grayscale = settings.color_mode == "grayscale"
        self._refresh_render()

    def set_grayscale(self, grayscale: bool) -> None:
        if self._grayscale != grayscale:
            self._grayscale = grayscale
            self._refresh_render()

    def set_item(self, item: Optional[PrintItem]) -> None:
        self._item = item
        self._page_idx = 0
        self._refresh_render()

    def _prev_page(self) -> None:
        step = max(1, self._settings.pages_per_sheet) if self._settings else 1
        if self._item and self._page_idx - step >= 0:
            self._page_idx -= step
            self._refresh_render()

    def _next_page(self) -> None:
        step = max(1, self._settings.pages_per_sheet) if self._settings else 1
        if self._item and self._page_idx + step < self._item.page_count:
            self._page_idx += step
            self._refresh_render()

    def _apply_scaled_pixmap(self) -> None:
        if self._cached_full_pix is None or self._cached_full_pix.isNull():
            return
        w = max(140, self.image_label.width() - 10)
        h = max(92, self.image_label.height() - 10)
        self.image_label.setPixmap(
            self._cached_full_pix.scaled(
                w,
                h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _refresh_render(self) -> None:
        item = self._item
        self._cached_full_pix = None
        if item is None:
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("اختر ملفاً لمعاينة الورقة والهوامش")
            self.page_lbl.setText("—")
            self.prev_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
            self.zoom_btn.setEnabled(False)
            return

        if item.status in (ItemStatus.SCANNING, ItemStatus.CONVERTING):
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("جاري التحضير...")
            self.page_lbl.setText("...")
            self.prev_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
            self.zoom_btn.setEnabled(False)
            return

        if item.status == ItemStatus.ERROR or item.page_count <= 0:
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText(item.error_message or "تعذرت المعاينة")
            self.page_lbl.setText("—")
            self.prev_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
            self.zoom_btn.setEnabled(False)
            return

        try:
            if self._settings is not None:
                qimg, _sw, _sh, _land = render_live_sheet_preview_qimage(
                    item=item,
                    start_page_idx=self._page_idx,
                    settings=self._settings,
                    preview_dpi=88,
                    draw_guides=self._settings.show_margin_guides,
                )
            else:
                pil_img = render_item_page_pil(
                    item, self._page_idx, dpi=95, grayscale=self._grayscale
                )
                qimg = pil_to_qimage(pil_img)

            self._cached_full_pix = QPixmap.fromImage(qimg)
            self.image_label.setText("")
            self._apply_scaled_pixmap()

            step = max(1, self._settings.pages_per_sheet) if self._settings else 1
            self.page_lbl.setText(
                f"صفحة {self._page_idx + 1} من {item.page_count}"
            )
            self.prev_btn.setEnabled(self._page_idx >= step)
            self.next_btn.setEnabled(self._page_idx + step < item.page_count)
            self.zoom_btn.setEnabled(True)
        except Exception as exc:
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText(f"تعذر العرض:\n{exc}")
            self.zoom_btn.setEnabled(False)

    def _open_full_preview(self) -> None:
        if self._item and self._item.page_count > 0:
            dlg = FullPreviewDialog(
                self._item,
                initial_page=self._page_idx,
                grayscale=self._grayscale,
                settings=self._settings,
                parent=self.window(),
            )
            dlg.exec()


class FullPreviewDialog(QDialog):
    """Screen-adaptive high-resolution zoomable document & sheet margin preview modal."""

    def __init__(
        self,
        item: PrintItem,
        initial_page: int = 0,
        grayscale: bool = False,
        settings: Optional[PrintSettings] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setWindowTitle(f"معاينة الورقة والهوامش — {item.display_name}")

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.resize(
                min(840, int(avail.width() * 0.85)),
                min(640, int(avail.height() * 0.85)),
            )
        else:
            self.resize(780, 600)

        self.item = item
        self.settings = settings
        self.page_idx = max(0, min(initial_page, max(0, item.page_count - 1)))
        self.grayscale = grayscale
        self.zoom_factor = 1.0

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(7)

        bar_card = QFrame()
        bar_card.setObjectName("Card")
        bar = QHBoxLayout(bar_card)
        bar.setContentsMargins(10, 6, 10, 6)

        self.prev_btn = QPushButton(" السابقة")
        self.prev_btn.setIcon(svg_icon("chevron_right", "#94A3B8", 14))
        self.prev_btn.clicked.connect(self._prev)

        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, max(1, item.page_count))
        self.page_spin.setValue(self.page_idx + 1)
        self.page_spin.setPrefix("صفحة ")
        self.page_spin.setSuffix(f" من {item.page_count}")
        self.page_spin.valueChanged.connect(self._on_spin_changed)

        self.next_btn = QPushButton(" التالية")
        self.next_btn.setIcon(svg_icon("chevron_left", "#94A3B8", 14))
        self.next_btn.clicked.connect(self._next)

        zoom_in_btn = QPushButton(" تكبير")
        zoom_in_btn.setIcon(svg_icon("zoom_in", "#818CF8", 14))
        zoom_in_btn.clicked.connect(lambda: self._change_zoom(1.25))

        zoom_out_btn = QPushButton(" تصغير")
        zoom_out_btn.setIcon(svg_icon("zoom_out", "#818CF8", 14))
        zoom_out_btn.clicked.connect(lambda: self._change_zoom(0.8))

        zoom_reset_btn = QPushButton("100%")
        zoom_reset_btn.clicked.connect(self._reset_zoom)

        bar.addWidget(self.prev_btn)
        bar.addWidget(self.page_spin)
        bar.addWidget(self.next_btn)
        bar.addStretch()
        bar.addWidget(zoom_in_btn)
        bar.addWidget(zoom_out_btn)
        bar.addWidget(zoom_reset_btn)
        root.addWidget(bar_card)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.canvas_lbl = QLabel()
        self.canvas_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.setWidget(self.canvas_lbl)
        root.addWidget(self.scroll, 1)

        self._render()

    def _prev(self) -> None:
        if self.page_idx > 0:
            self.page_spin.setValue(self.page_idx)

    def _next(self) -> None:
        if self.page_idx + 1 < self.item.page_count:
            self.page_spin.setValue(self.page_idx + 2)

    def _on_spin_changed(self, val: int) -> None:
        self.page_idx = val - 1
        self._render()

    def _change_zoom(self, mult: float) -> None:
        self.zoom_factor = max(0.35, min(3.5, self.zoom_factor * mult))
        self._render()

    def _reset_zoom(self) -> None:
        self.zoom_factor = 1.0
        self._render()

    def _render(self) -> None:
        self.prev_btn.setEnabled(self.page_idx > 0)
        self.next_btn.setEnabled(self.page_idx + 1 < self.item.page_count)
        try:
            dpi = int(125 * self.zoom_factor)
            if self.settings is not None:
                qimg, _, _, _ = render_live_sheet_preview_qimage(
                    item=self.item,
                    start_page_idx=self.page_idx,
                    settings=self.settings,
                    preview_dpi=dpi,
                    draw_guides=self.settings.show_margin_guides,
                )
            else:
                pil_img = render_item_page_pil(
                    self.item, self.page_idx, dpi=dpi, grayscale=self.grayscale
                )
                qimg = pil_to_qimage(pil_img)
            self.canvas_lbl.setPixmap(QPixmap.fromImage(qimg))
        except Exception as exc:
            self.canvas_lbl.setText(f"تعذر عرض الصفحة: {exc}")
