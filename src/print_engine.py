from __future__ import annotations

import math
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Optional, Tuple

from PIL import Image
from .qt_compat import QtCore, QtGui, QtPrintSupport

QMarginsF = QtCore.QMarginsF
QObject = QtCore.QObject
QRectF = QtCore.QRectF
QSizeF = QtCore.QSizeF
Qt = QtCore.Qt
QThread = QtCore.QThread
pyqtSignal = QtCore.pyqtSignal
QBrush = QtGui.QBrush
QColor = QtGui.QColor
QFont = QtGui.QFont
QImage = QtGui.QImage
QPageLayout = QtGui.QPageLayout
QPageSize = QtGui.QPageSize
QPainter = QtGui.QPainter
QPdfWriter = QtGui.QPdfWriter
QPen = QtGui.QPen
QPrinter = QtPrintSupport.QPrinter
QPrinterInfo = QtPrintSupport.QPrinterInfo

from .converter import OfficeComSession, ensure_item_prepared, pil_to_qimage, render_item_page_pil
from .models import ItemStatus, PrintItem, PrintSettings

_QPRINTER_INIT_LOCK = threading.Lock()

PAPER_SIZE_MAP = {
    "A4": QPageSize.PageSizeId.A4,
    "A3": QPageSize.PageSizeId.A3,
    "A5": QPageSize.PageSizeId.A5,
    "Letter": QPageSize.PageSizeId.Letter,
    "Legal": QPageSize.PageSizeId.Legal,
}

PAPER_DIMENSIONS_MM = {
    "A4": (210.0, 297.0),
    "A3": (297.0, 420.0),
    "SRA3": (320.0, 450.0),
    "A3+": (329.0, 483.0),
    "A5": (148.0, 210.0),
    "Letter": (215.9, 279.4),
    "Legal": (215.9, 355.6),
}


def make_qpage_size(paper_size: str) -> QPageSize:
    """Create a QPageSize supporting both standard ISO IDs and custom SRA3 / A3+ dimensions."""
    if paper_size in PAPER_SIZE_MAP:
        return QPageSize(PAPER_SIZE_MAP[paper_size])
    w_mm, h_mm = PAPER_DIMENSIONS_MM.get(paper_size, (210.0, 297.0))
    return QPageSize(QSizeF(w_mm, h_mm), QPageSize.Unit.Millimeter, paper_size)


def get_paper_dimensions_mm(
    paper_size: str, is_landscape: bool
) -> Tuple[float, float]:
    w_mm, h_mm = PAPER_DIMENSIONS_MM.get(paper_size, (210.0, 297.0))
    return (h_mm, w_mm) if is_landscape else (w_mm, h_mm)


def render_live_sheet_preview_qimage(
    item: PrintItem,
    start_page_idx: int,
    settings: PrintSettings,
    preview_dpi: int = 96,
    draw_guides: bool = True,
):
    """
    Render an exact physical paper sheet mockup (A4/A3/A5/Letter/Legal) showing:
      - Real document page(s) (1-up, 2-up, or 4-up) positioned inside the exact millimeter margins!
      - Scale mode ('fit', 'shrink_only', 'actual', 'fill') & Color/Grayscale!
      - Optional dashed Margin Guide Lines & subtle shaded margin bands for live visual tuning!
    Returns (QImage, sheet_width_mm, sheet_height_mm, is_landscape).
    """
    is_gray = settings.color_mode == "grayscale"
    nup = max(1, settings.pages_per_sheet)
    total = max(1, item.page_count)
    base_idx = max(0, min(start_page_idx, total - 1))

    # Gather up to `nup` consecutive pages starting from current preview page group
    group_start = (base_idx // nup) * nup
    page_indices = list(range(group_start, min(total, group_start + nup)))
    rendered_imgs = [
        render_item_page_pil(item, p_i, dpi=preview_dpi, grayscale=is_gray)
        for p_i in page_indices
    ]

    orient = _choose_sheet_orientation(rendered_imgs[0], settings)
    is_landscape = orient == QPageLayout.Orientation.Landscape
    sheet_w_mm, sheet_h_mm = get_paper_dimensions_mm(
        settings.paper_size, is_landscape
    )

    mm_to_px = preview_dpi / 25.4
    canvas_w = max(120, int(round(sheet_w_mm * mm_to_px)))
    canvas_h = max(120, int(round(sheet_h_mm * mm_to_px)))

    qimg = QImage(canvas_w, canvas_h, QImage.Format.Format_RGB32)
    qimg.fill(QColor("#FFFFFF"))

    m_left = max(0.0, settings.margin_left_mm) * mm_to_px
    m_top = max(0.0, settings.margin_top_mm) * mm_to_px
    m_right = max(0.0, settings.margin_right_mm) * mm_to_px
    m_bottom = max(0.0, settings.margin_bottom_mm) * mm_to_px

    inner_w = max(20.0, canvas_w - m_left - m_right)
    inner_h = max(20.0, canvas_h - m_top - m_bottom)
    content_rect = QRectF(m_left, m_top, inner_w, inner_h)

    painter = QPainter(qimg)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    # Subtle shaded margin area when draw_guides is enabled
    if draw_guides and (m_left > 0.5 or m_top > 0.5 or m_right > 0.5 or m_bottom > 0.5):
        shade = QColor(99, 102, 241, 18)
        if m_top > 0:
            painter.fillRect(QRectF(0, 0, canvas_w, m_top), shade)
        if m_bottom > 0:
            painter.fillRect(QRectF(0, canvas_h - m_bottom, canvas_w, m_bottom), shade)
        if m_left > 0:
            painter.fillRect(QRectF(0, m_top, m_left, inner_h), shade)
        if m_right > 0:
            painter.fillRect(QRectF(canvas_w - m_right, m_top, m_right, inner_h), shade)

    slots = _compute_nup_slots(content_rect, nup, is_landscape)
    for slot_idx, pil_img in enumerate(rendered_imgs):
        if slot_idx >= len(slots):
            break
        _draw_image_in_slot(
            painter=painter,
            pil_img=pil_img,
            slot=slots[slot_idx],
            scale_mode=settings.scale_mode,
            source_dpi=preview_dpi,
            device_dpi=preview_dpi,
            draw_border=(nup > 1 and settings.draw_nup_border),
        )

    if draw_guides:
        guide_pen = QPen(QColor("#6366F1"))
        guide_pen.setStyle(Qt.PenStyle.DashLine)
        guide_pen.setWidthF(max(1.2, preview_dpi * 0.014))
        painter.setPen(guide_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(content_rect)

    # Subtle outer paper border
    border_pen = QPen(QColor("#CBD5E1"))
    border_pen.setWidth(1)
    painter.setPen(border_pen)
    painter.drawRect(0, 0, canvas_w - 1, canvas_h - 1)
    painter.end()

    return qimg, sheet_w_mm, sheet_h_mm, is_landscape


def list_installed_printers() -> Tuple[List[str], str]:
    """Return (all_printer_names, default_printer_name)."""
    names = QPrinterInfo.availablePrinterNames()
    default_info = QPrinterInfo.defaultPrinter()
    default_name = default_info.printerName() if not default_info.isNull() else ""
    if not default_name and names:
        default_name = names[0]
    return names, default_name


def _choose_sheet_orientation(
    first_img: Image.Image,
    settings: PrintSettings,
) -> QPageLayout.Orientation:
    if settings.orientation == "portrait":
        return QPageLayout.Orientation.Portrait
    if settings.orientation == "landscape":
        return QPageLayout.Orientation.Landscape

    # Auto orientation:
    # For 2-up (2 portrait pages side-by-side), landscape sheet fits two portrait pages best!
    w, h = first_img.size
    is_page_landscape = w > h * 1.05
    if settings.pages_per_sheet == 2:
        return (
            QPageLayout.Orientation.Portrait
            if is_page_landscape
            else QPageLayout.Orientation.Landscape
        )
    return (
        QPageLayout.Orientation.Landscape
        if is_page_landscape
        else QPageLayout.Orientation.Portrait
    )


def _compute_nup_slots(
    page_rect: QRectF,
    nup: int,
    is_sheet_landscape: bool,
) -> List[QRectF]:
    """Divide `page_rect` into 1, 2, or 4 sub-rectangles with clean spacing."""
    if nup <= 1:
        return [page_rect]

    gap = min(page_rect.width(), page_rect.height()) * 0.015
    x = page_rect.x()
    y = page_rect.y()
    w = page_rect.width()
    h = page_rect.height()

    if nup == 2:
        if is_sheet_landscape:
            # 2 columns side-by-side (Right-to-Left or Left-to-Right: standard 1 left, 2 right)
            cw = (w - gap) / 2.0
            return [
                QRectF(x, y, cw, h),
                QRectF(x + cw + gap, y, cw, h),
            ]
        else:
            # 2 rows top-to-bottom
            ch = (h - gap) / 2.0
            return [
                QRectF(x, y, w, ch),
                QRectF(x, y + ch + gap, w, ch),
            ]

    # 4-up (2x2 grid)
    cw = (w - gap) / 2.0
    ch = (h - gap) / 2.0
    return [
        QRectF(x, y, cw, ch),
        QRectF(x + cw + gap, y, cw, ch),
        QRectF(x, y + ch + gap, cw, ch),
        QRectF(x + cw + gap, y + ch + gap, cw, ch),
    ]


def _draw_image_in_slot(
    painter: QPainter,
    pil_img: Image.Image,
    slot: QRectF,
    scale_mode: str,
    source_dpi: int,
    device_dpi: int,
    draw_border: bool = False,
) -> None:
    img_w, img_h = pil_img.size
    if img_w <= 0 or img_h <= 0:
        return

    # Auto-rotate single image if rotating 90 deg is a dramatically better fit?
    # Note: Sheet orientation already adapts in 'auto' mode; inside N-up slots keep upright!
    qimg = pil_to_qimage(pil_img)

    if scale_mode == "fill":
        # Cover entire slot (crop overflow)
        scale = max(slot.width() / img_w, slot.height() / img_h)
        target_w = img_w * scale
        target_h = img_h * scale
        tx = slot.x() + (slot.width() - target_w) / 2.0
        ty = slot.y() + (slot.height() - target_h) / 2.0
        painter.save()
        painter.setClipRect(slot)
        painter.drawImage(QRectF(tx, ty, target_w, target_h), qimg)
        painter.restore()
    elif scale_mode == "actual":
        # True 1:1 physical millimeter scale (centered on printable rect, clipping outer margin)
        ratio = device_dpi / max(72.0, float(source_dpi))
        target_w = img_w * ratio
        target_h = img_h * ratio
        tx = slot.x() + (slot.width() - target_w) / 2.0
        ty = slot.y() + (slot.height() - target_h) / 2.0
        painter.save()
        painter.setClipRect(slot)
        painter.drawImage(QRectF(tx, ty, target_w, target_h), qimg)
        painter.restore()
    elif scale_mode == "shrink_only":
        ratio = device_dpi / max(72.0, float(source_dpi))
        natural_w = img_w * ratio
        natural_h = img_h * ratio
        scale = min(1.0, slot.width() / natural_w, slot.height() / natural_h)
        target_w = natural_w * scale
        target_h = natural_h * scale
        tx = slot.x() + (slot.width() - target_w) / 2.0
        ty = slot.y() + (slot.height() - target_h) / 2.0
        painter.drawImage(QRectF(tx, ty, target_w, target_h), qimg)
    else:
        # 'fit': Best fit preserving aspect ratio
        scale = min(slot.width() / img_w, slot.height() / img_h)
        target_w = img_w * scale
        target_h = img_h * scale
        tx = slot.x() + (slot.width() - target_w) / 2.0
        ty = slot.y() + (slot.height() - target_h) / 2.0
        painter.drawImage(QRectF(tx, ty, target_w, target_h), qimg)

    if draw_border:
        pen = QPen(QColor(200, 205, 215))
        pen.setWidthF(max(1.0, device_dpi * 0.004))
        painter.save()
        painter.setPen(pen)
        painter.drawRect(slot)
        painter.restore()


def _apply_exact_margins_to_device(device, settings: PrintSettings) -> None:
    """Apply user's exact 4-side millimeter margins using full-page physical coordinates."""
    if hasattr(device, "setFullPage"):
        device.setFullPage(True)
    device.setPageMargins(
        QMarginsF(
            max(0.0, float(settings.margin_left_mm)),
            max(0.0, float(settings.margin_top_mm)),
            max(0.0, float(settings.margin_right_mm)),
            max(0.0, float(settings.margin_bottom_mm)),
        ),
        QPageLayout.Unit.Millimeter,
    )


def _configure_qprinter(
    printer: QPrinter,
    settings: PrintSettings,
    copies: int,
    job_name: str,
    printer_name_override: Optional[str] = None,
) -> None:
    target_name = printer_name_override or settings.printer_name
    printer.setPrinterName(target_name)
    printer.setDocName(job_name)
    printer.setResolution(settings.dpi)
    printer.setPageSize(make_qpage_size(settings.paper_size))
    _apply_exact_margins_to_device(printer, settings)

    if settings.duplex_mode == "long_edge":
        printer.setDuplex(QPrinter.DuplexMode.DuplexLongSide)
    elif settings.duplex_mode == "short_edge":
        printer.setDuplex(QPrinter.DuplexMode.DuplexShortSide)
    else:
        printer.setDuplex(QPrinter.DuplexMode.DuplexNone)

    if settings.color_mode == "grayscale":
        printer.setColorMode(QPrinter.ColorMode.GrayScale)
    else:
        printer.setColorMode(QPrinter.ColorMode.Color)

    printer.setCopyCount(max(1, copies))
    printer.setCollateCopies(bool(settings.collate))


def split_copies_across_printers(copies: int, printers: List[str]) -> List[Tuple[str, int]]:
    """Split `copies` evenly across `printers` (e.g. 10 across 3 -> [(P1,4), (P2,3), (P3,3)])."""
    n = len(printers)
    if n == 0 or copies <= 0:
        return []
    if n == 1 or copies == 1:
        return [(printers[0], copies)]
    base, rem = divmod(copies, n)
    out: List[Tuple[str, int]] = []
    for i, name in enumerate(printers):
        chunk = base + (1 if i < rem else 0)
        if chunk > 0:
            out.append((name, chunk))
    return out


class PrintBatchWorker(QThread):
    """
    Background thread that prints all enabled PrintItems across ONE or MULTIPLE
    Windows printers simultaneously (parallel load-balance/copy-split or broadcast),
    or exports them to a single combined PDF when `export_pdf_path` is provided.
    Supports pause, resume, cancel, N-up, grayscale, page ranges, odd/even,
    per-file printer routing, and merged jobs.
    """

    item_status_changed = pyqtSignal(str, str, str)  # item_id, status_value, error_msg
    overall_progress = pyqtSignal(int, int, str)  # current_step, total_steps, message
    printer_activity = pyqtSignal(str, str)  # printer_name, status_text
    batch_finished = pyqtSignal(int, int, str)  # printed_files, failed_files, summary_msg

    def __init__(
        self,
        items: List[PrintItem],
        settings: PrintSettings,
        export_pdf_path: Optional[str] = None,
        target_printers: Optional[List[str]] = None,
        job_label: str = "",
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self.items = [it for it in items if it.enabled]
        self.settings = settings
        self.export_pdf_path = export_pdf_path
        self.job_label = job_label
        if target_printers is not None:
            resolved = [str(p).strip() for p in target_printers if str(p).strip()]
        else:
            resolved = settings.active_printers()
        seen_p = set()
        self.target_printers: List[str] = []
        for p in resolved:
            if p not in seen_p:
                seen_p.add(p)
                self.target_printers.append(p)
        self.used_printers: List[str] = list(self.target_printers)
        self._paused = False
        self._cancelled = False
        self._state_lock = threading.Lock()
        self._active_printers: List[QPrinter] = []

    def set_paused(self, paused: bool) -> None:
        self._paused = paused

    def cancel(self) -> None:
        self._cancelled = True
        self._paused = False
        with self._state_lock:
            for pr in list(self._active_printers):
                try:
                    pr.abort()
                except Exception:
                    pass

    def _register_printer(self, pr: QPrinter) -> None:
        with self._state_lock:
            self._active_printers.append(pr)

    def _unregister_printer(self, pr: QPrinter) -> None:
        with self._state_lock:
            if pr in self._active_printers:
                self._active_printers.remove(pr)

    def _wait_if_paused(self) -> bool:
        while self._paused and not self._cancelled:
            time.sleep(0.15)
        return not self._cancelled

    def _build_sheets_for_item(
        self, item: PrintItem
    ) -> List[List[int]]:
        indices = item.selected_page_indices(
            page_filter=self.settings.page_filter,
            reverse_order=self.settings.reverse_order,
        )
        nup = max(1, self.settings.pages_per_sheet)
        return [indices[i : i + nup] for i in range(0, len(indices), nup)]

    def _render_sheets_onto_device(
        self,
        device,
        painter: QPainter,
        item: PrintItem,
        sheets: List[List[int]],
        need_new_page_before_first: bool,
        step_counter: List[int],
        total_steps: int,
        printer_label: str = "",
        sheet_cache: Optional[dict] = None,
        cache_lock: Optional[threading.Lock] = None,
    ) -> bool:
        is_gray = self.settings.color_mode == "grayscale"
        dpi = self.settings.dpi
        nup = max(1, self.settings.pages_per_sheet)

        for s_idx, page_group in enumerate(sheets):
            if not self._wait_if_paused():
                return False

            cache_key = (item.id, s_idx)
            rendered_imgs = None
            if sheet_cache is not None and cache_lock is not None:
                with cache_lock:
                    rendered_imgs = sheet_cache.get(cache_key)
            if rendered_imgs is None:
                rendered_imgs = [
                    render_item_page_pil(item, p_idx, dpi=dpi, grayscale=is_gray)
                    for p_idx in page_group
                ]
                if sheet_cache is not None and cache_lock is not None:
                    with cache_lock:
                        sheet_cache[cache_key] = rendered_imgs
            if not rendered_imgs:
                continue

            orient = _choose_sheet_orientation(rendered_imgs[0], self.settings)
            device.setPageOrientation(orient)

            if need_new_page_before_first or s_idx > 0:
                device.newPage()

            layout_rect = device.pageLayout().fullRectPixels(device.resolution())
            mm_to_px = device.resolution() / 25.4
            m_left = max(0.0, float(self.settings.margin_left_mm)) * mm_to_px
            m_top = max(0.0, float(self.settings.margin_top_mm)) * mm_to_px
            m_right = max(0.0, float(self.settings.margin_right_mm)) * mm_to_px
            m_bottom = max(0.0, float(self.settings.margin_bottom_mm)) * mm_to_px
            page_rect = QRectF(
                m_left,
                m_top,
                max(20.0, float(layout_rect.width()) - m_left - m_right),
                max(20.0, float(layout_rect.height()) - m_top - m_bottom),
            )
            is_landscape = orient == QPageLayout.Orientation.Landscape
            slots = _compute_nup_slots(page_rect, nup, is_landscape)

            for slot_idx, pil_img in enumerate(rendered_imgs):
                if slot_idx >= len(slots):
                    break
                _draw_image_in_slot(
                    painter=painter,
                    pil_img=pil_img,
                    slot=slots[slot_idx],
                    scale_mode=self.settings.scale_mode,
                    source_dpi=dpi,
                    device_dpi=device.resolution(),
                    draw_border=(nup > 1 and self.settings.draw_nup_border),
                )

            with self._state_lock:
                step_counter[0] += 1
                cur_step = step_counter[0]
            prefix = f"[{printer_label}] " if printer_label else ""
            self.overall_progress.emit(
                cur_step,
                max(1, total_steps),
                f"{prefix}جاري طباعة: {item.display_name} (ورقة {s_idx + 1} من {len(sheets)})",
            )
        return True

    def _print_single_item_job(
        self,
        printer_name: str,
        item: PrintItem,
        sheets: List[List[int]],
        copies: int,
        step_counter: List[int],
        total_steps: int,
        sheet_cache: Optional[dict] = None,
        cache_lock: Optional[threading.Lock] = None,
    ) -> bool:
        with _QPRINTER_INIT_LOCK:
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            _configure_qprinter(
                printer,
                self.settings,
                copies=copies,
                job_name=f"Printing All - {item.display_name}",
                printer_name_override=printer_name,
            )
            first_img = render_item_page_pil(
                item,
                sheets[0][0],
                dpi=72,
                grayscale=(self.settings.color_mode == "grayscale"),
            )
            printer.setPageOrientation(
                _choose_sheet_orientation(first_img, self.settings)
            )
            painter = QPainter()
            if not painter.begin(printer):
                raise RuntimeError(f"تعذر بدء الطباعة على الطابعة: {printer_name}")

        self._register_printer(printer)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        ok = False
        try:
            ok = self._render_sheets_onto_device(
                device=printer,
                painter=painter,
                item=item,
                sheets=sheets,
                need_new_page_before_first=False,
                step_counter=step_counter,
                total_steps=total_steps,
                printer_label=printer_name,
                sheet_cache=sheet_cache,
                cache_lock=cache_lock,
            )
        finally:
            painter.end()
            self._unregister_printer(printer)

        if not ok or self._cancelled:
            try:
                printer.abort()
            except Exception:
                pass
            return False
        return True

    def _print_merged_job_on_printer(
        self,
        printer_name: str,
        plan: List[Tuple[PrintItem, List[List[int]], int]],
        step_counter: List[int],
        total_steps: int,
        on_item_start,
        on_item_done,
        on_item_error,
        sheet_cache: Optional[dict] = None,
        cache_lock: Optional[threading.Lock] = None,
    ) -> None:
        if not plan:
            return
        with _QPRINTER_INIT_LOCK:
            device = QPrinter(QPrinter.PrinterMode.HighResolution)
            _configure_qprinter(
                device,
                self.settings,
                copies=1,
                job_name=f"Printing All - دفعة مجمعة ({len(plan)} ملفات)",
                printer_name_override=printer_name,
            )
            first_item, first_sheets, _ = plan[0]
            first_img = render_item_page_pil(
                first_item,
                first_sheets[0][0],
                dpi=72,
                grayscale=(self.settings.color_mode == "grayscale"),
            )
            device.setPageOrientation(
                _choose_sheet_orientation(first_img, self.settings)
            )
            painter = QPainter()
            if not painter.begin(device):
                for item, _s, _c in plan:
                    on_item_error(item, f"تعذر الاتصال بالطابعة: {printer_name}")
                return

        self._register_printer(device)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        has_drawn_any_page = False
        try:
            for item, sheets, copies in plan:
                if not self._wait_if_paused():
                    break
                on_item_start(item, printer_name)
                try:
                    for _copy_idx in range(copies):
                        ok = self._render_sheets_onto_device(
                            device=device,
                            painter=painter,
                            item=item,
                            sheets=sheets,
                            need_new_page_before_first=has_drawn_any_page,
                            step_counter=step_counter,
                            total_steps=total_steps,
                            printer_label=printer_name,
                            sheet_cache=sheet_cache,
                            cache_lock=cache_lock,
                        )
                        has_drawn_any_page = True
                        if not ok:
                            break
                    if self._cancelled:
                        break
                    on_item_done(item, printer_name)
                except Exception as exc:
                    on_item_error(item, f"[{printer_name}] {str(exc)[:140]}")
        finally:
            painter.end()
            self._unregister_printer(device)

        if self._cancelled:
            try:
                device.abort()
            except Exception:
                pass

    def run(self) -> None:
        if not self.items:
            self.batch_finished.emit(0, 0, "لا توجد ملفات محددة للطباعة.")
            return

        printed_ok = 0
        failed_count = 0

        # Step 1: Ensure every enabled item is prepared sequentially (Office COM is STA!)
        with OfficeComSession() as office_sess:
            for item in self.items:
                if not self._wait_if_paused():
                    self.batch_finished.emit(printed_ok, failed_count, "تم إلغاء الطباعة.")
                    return
                if item.page_count <= 0 or item.status in (
                    ItemStatus.SCANNING,
                    ItemStatus.ERROR,
                ):
                    self.item_status_changed.emit(
                        item.id, ItemStatus.CONVERTING.value, ""
                    )
                    ensure_item_prepared(item, office_session=office_sess)
                    self.item_status_changed.emit(
                        item.id, item.status.value, item.error_message
                    )

        valid_plan: List[Tuple[PrintItem, List[List[int]], int]] = []
        for item in self.items:
            if item.status == ItemStatus.ERROR or item.page_count <= 0:
                failed_count += 1
                continue
            sheets = self._build_sheets_for_item(item)
            if not sheets:
                self.item_status_changed.emit(
                    item.id, ItemStatus.SKIPPED.value, "لا توجد صفحات مطابقة للنطاق"
                )
                continue
            copies = (
                1
                if self.export_pdf_path
                else item.effective_copies(self.settings.copies)
            )
            valid_plan.append((item, sheets, copies))

        if not valid_plan:
            self.batch_finished.emit(
                0, failed_count, "لا توجد صفحات جاهزة للطباعة بعد الفحص."
            )
            return

        step_counter = [0]

        # Mode A: Export Combined PDF (always single-threaded PDF output)
        if self.export_pdf_path:
            total_steps = sum(len(s) * c for _it, s, c in valid_plan)
            device = QPdfWriter(self.export_pdf_path)
            device.setPageSize(make_qpage_size(self.settings.paper_size))
            device.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
            device.setResolution(self.settings.dpi)

            first_item, first_sheets, _ = valid_plan[0]
            first_img = render_item_page_pil(
                first_item,
                first_sheets[0][0],
                dpi=72,
                grayscale=(self.settings.color_mode == "grayscale"),
            )
            device.setPageOrientation(
                _choose_sheet_orientation(first_img, self.settings)
            )

            painter = QPainter()
            if not painter.begin(device):
                self.batch_finished.emit(
                    0,
                    len(valid_plan),
                    "تعذر فتح ملف التصدير PDF.",
                )
                return

            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            has_drawn_any_page = False
            try:
                for item, sheets, copies in valid_plan:
                    if not self._wait_if_paused():
                        break
                    self.item_status_changed.emit(item.id, ItemStatus.PRINTING.value, "")
                    try:
                        for _copy_idx in range(copies):
                            ok = self._render_sheets_onto_device(
                                device=device,
                                painter=painter,
                                item=item,
                                sheets=sheets,
                                need_new_page_before_first=has_drawn_any_page,
                                step_counter=step_counter,
                                total_steps=total_steps,
                            )
                            has_drawn_any_page = True
                            if not ok:
                                break
                        if self._cancelled:
                            break
                        printed_ok += 1
                        self.item_status_changed.emit(item.id, ItemStatus.DONE.value, "")
                    except Exception as exc:
                        failed_count += 1
                        self.item_status_changed.emit(
                            item.id, ItemStatus.ERROR.value, str(exc)[:160]
                        )
            finally:
                painter.end()

            self.batch_finished.emit(
                printed_ok,
                failed_count,
                f"تم تصدير ملف PDF الموحّد بنجاح ({printed_ok} ملف).",
            )
            return

        # Resolve target printers & per-item overrides
        default_targets = list(self.target_printers) or (
            [self.settings.printer_name] if self.settings.printer_name else []
        )
        if not default_targets:
            self.batch_finished.emit(0, len(valid_plan), "لا توجد طابعة محددة للطباعة.")
            return

        override_map: Dict[str, List[Tuple[PrintItem, List[List[int]], int]]] = {}
        auto_plan: List[Tuple[PrintItem, List[List[int]], int]] = []
        all_printers_ordered: List[str] = list(default_targets)

        for entry in valid_plan:
            item = entry[0]
            ov = (getattr(item, "printer_override", "") or "").strip()
            if ov:
                override_map.setdefault(ov, []).append(entry)
                if ov not in all_printers_ordered:
                    all_printers_ordered.append(ov)
            else:
                auto_plan.append(entry)

        self.used_printers = list(all_printers_ordered)
        is_broadcast = (
            self.settings.multi_printer_mode == "broadcast"
            and len(default_targets) > 1
        )
        is_multi_active = len(all_printers_ordered) > 1

        # Track per-item completion across potentially multiple printers/chunks
        item_remaining: Dict[str, int] = {}
        item_errors: Dict[str, List[str]] = {}
        item_started = set()
        item_finished = set()
        counts = {"ok": 0, "fail": failed_count}
        track_lock = threading.Lock()

        def _mark_start(item: PrintItem, p_name: str) -> None:
            with track_lock:
                item.active_printer = p_name
                if item.id not in item_started:
                    item_started.add(item.id)
                    self.item_status_changed.emit(item.id, ItemStatus.PRINTING.value, "")
            self.printer_activity.emit(p_name, f"يطبع: {item.display_name}")

        def _mark_done(item: PrintItem, p_name: str) -> None:
            with track_lock:
                item_remaining[item.id] = max(0, item_remaining.get(item.id, 1) - 1)
                if item_remaining[item.id] == 0 and item.id not in item_finished:
                    item_finished.add(item.id)
                    errs = item_errors.get(item.id, [])
                    if errs:
                        counts["fail"] += 1
                        self.item_status_changed.emit(
                            item.id, ItemStatus.ERROR.value, " | ".join(errs)[:160]
                        )
                    else:
                        counts["ok"] += 1
                        self.item_status_changed.emit(item.id, ItemStatus.DONE.value, "")

        def _mark_error(item: PrintItem, err_txt: str) -> None:
            with track_lock:
                item_errors.setdefault(item.id, []).append(err_txt)
                item_remaining[item.id] = max(0, item_remaining.get(item.id, 1) - 1)
                if item_remaining[item.id] == 0 and item.id not in item_finished:
                    item_finished.add(item.id)
                    counts["fail"] += 1
                    self.item_status_changed.emit(
                        item.id,
                        ItemStatus.ERROR.value,
                        " | ".join(item_errors[item.id])[:160],
                    )

        # Build execution plan for each mode
        if not is_multi_active:
            single_printer = all_printers_ordered[0]
            for item, _s, _c in valid_plan:
                item_remaining[item.id] = 1
            total_steps = sum(
                len(s) * (c if self.settings.merge_single_job else 1)
                for _it, s, c in valid_plan
            )
            self.printer_activity.emit(single_printer, "بدء الطباعة...")
            if self.settings.merge_single_job:
                self._print_merged_job_on_printer(
                    single_printer,
                    valid_plan,
                    step_counter,
                    total_steps,
                    _mark_start,
                    _mark_done,
                    _mark_error,
                )
            else:
                for item, sheets, copies in valid_plan:
                    if not self._wait_if_paused():
                        break
                    _mark_start(item, single_printer)
                    try:
                        ok = self._print_single_item_job(
                            single_printer,
                            item,
                            sheets,
                            copies,
                            step_counter,
                            total_steps,
                        )
                        if not ok:
                            break
                        _mark_done(item, single_printer)
                    except Exception as exc:
                        _mark_error(item, str(exc)[:160])
            self.printer_activity.emit(single_printer, "جاهز")
        elif is_broadcast:
            # Broadcast Mode: every target printer prints the entire auto_plan concurrently!
            sheet_cache: dict = {}
            cache_lock = threading.Lock()
            printer_plans: Dict[str, List[Tuple[PrintItem, List[List[int]], int]]] = {}
            for p_name in all_printers_ordered:
                lst = list(override_map.get(p_name, []))
                if p_name in default_targets:
                    lst.extend(auto_plan)
                if lst:
                    printer_plans[p_name] = lst
            for lst in printer_plans.values():
                for item, _s, _c in lst:
                    item_remaining[item.id] = item_remaining.get(item.id, 0) + 1
            total_steps = sum(
                len(s) * (c if self.settings.merge_single_job else 1)
                for lst in printer_plans.values()
                for _it, s, c in lst
            )

            def _run_broadcast_printer(p_name: str, lst: List[Tuple[PrintItem, List[List[int]], int]]) -> None:
                self.printer_activity.emit(p_name, "بدء الطباعة المتزامنة...")
                try:
                    if self.settings.merge_single_job:
                        self._print_merged_job_on_printer(
                            p_name,
                            lst,
                            step_counter,
                            total_steps,
                            _mark_start,
                            _mark_done,
                            _mark_error,
                            sheet_cache=sheet_cache,
                            cache_lock=cache_lock,
                        )
                    else:
                        for item, sheets, copies in lst:
                            if not self._wait_if_paused():
                                break
                            _mark_start(item, p_name)
                            try:
                                ok = self._print_single_item_job(
                                    p_name,
                                    item,
                                    sheets,
                                    copies,
                                    step_counter,
                                    total_steps,
                                    sheet_cache=sheet_cache,
                                    cache_lock=cache_lock,
                                )
                                if not ok:
                                    break
                                _mark_done(item, p_name)
                            except Exception as exc:
                                _mark_error(item, f"[{p_name}] {str(exc)[:140]}")
                finally:
                    self.printer_activity.emit(p_name, "مكتمل ✓")

            with ThreadPoolExecutor(max_workers=max(1, len(printer_plans))) as pool:
                futs = [
                    pool.submit(_run_broadcast_printer, p_name, lst)
                    for p_name, lst in printer_plans.items()
                ]
                for fut in as_completed(futs):
                    fut.result()
            sheet_cache.clear()
        else:
            # Distribute / Smart Load-Balance Mode (+ Copy Splitting when fewer files than printers)
            per_printer_fixed: Dict[str, List[Tuple[PrintItem, List[List[int]], int]]] = {
                p: list(override_map.get(p, [])) for p in all_printers_ordered
            }
            shared_q: "queue.Queue[Tuple[PrintItem, List[List[int]], int]]" = queue.Queue()

            if 0 < len(auto_plan) < len(default_targets):
                for item, sheets, copies in auto_plan:
                    if copies > 1:
                        chunks = split_copies_across_printers(copies, default_targets)
                        for p_name, c_count in chunks:
                            per_printer_fixed[p_name].append((item, sheets, c_count))
                    else:
                        shared_q.put((item, sheets, copies))
            else:
                for entry in auto_plan:
                    shared_q.put(entry)

            for lst in per_printer_fixed.values():
                for item, _s, _c in lst:
                    item_remaining[item.id] = item_remaining.get(item.id, 0) + 1
            for item, _s, _c in list(shared_q.queue):
                item_remaining[item.id] = item_remaining.get(item.id, 0) + 1

            total_steps = sum(
                len(s)
                for lst in per_printer_fixed.values()
                for _it, s, _c in lst
            ) + sum(len(s) for _it, s, _c in list(shared_q.queue))

            sheet_cache = {}
            cache_lock = threading.Lock()

            def _run_worker_printer(p_name: str) -> None:
                self.printer_activity.emit(p_name, "جاهز للعمل بالتوازي...")
                try:
                    for item, sheets, copies in per_printer_fixed.get(p_name, []):
                        if not self._wait_if_paused():
                            return
                        _mark_start(item, p_name)
                        try:
                            ok = self._print_single_item_job(
                                p_name,
                                item,
                                sheets,
                                copies,
                                step_counter,
                                total_steps,
                                sheet_cache=sheet_cache,
                                cache_lock=cache_lock,
                            )
                            if not ok:
                                return
                            _mark_done(item, p_name)
                        except Exception as exc:
                            _mark_error(item, f"[{p_name}] {str(exc)[:140]}")

                    if p_name in default_targets:
                        while not self._cancelled:
                            if not self._wait_if_paused():
                                return
                            try:
                                item, sheets, copies = shared_q.get_nowait()
                            except queue.Empty:
                                break
                            _mark_start(item, p_name)
                            try:
                                ok = self._print_single_item_job(
                                    p_name,
                                    item,
                                    sheets,
                                    copies,
                                    step_counter,
                                    total_steps,
                                    sheet_cache=sheet_cache,
                                    cache_lock=cache_lock,
                                )
                                if not ok:
                                    return
                                _mark_done(item, p_name)
                            except Exception as exc:
                                _mark_error(item, f"[{p_name}] {str(exc)[:140]}")
                finally:
                    self.printer_activity.emit(p_name, "مكتمل ✓")

            with ThreadPoolExecutor(max_workers=max(1, len(all_printers_ordered))) as pool:
                futs = [
                    pool.submit(_run_worker_printer, p_name)
                    for p_name in all_printers_ordered
                ]
                for fut in as_completed(futs):
                    fut.result()
            sheet_cache.clear()

        if self._cancelled:
            self.batch_finished.emit(
                counts["ok"], counts["fail"], "تم إلغاء عملية الطباعة."
            )
            return

        printers_note = (
            f" عبر {len(all_printers_ordered)} طابعات بالتوازي"
            if len(all_printers_ordered) > 1
            else ""
        )
        self.batch_finished.emit(
            counts["ok"],
            counts["fail"],
            f"اكتملت الطباعة{printers_note}: {counts['ok']} ملف بنجاح"
            + (f"، و{counts['fail']} خطأ." if counts["fail"] else "."),
        )
