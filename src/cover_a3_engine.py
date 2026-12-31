from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageOps

from .converter import pil_to_qimage, render_pdf_page_pil
from .qt_compat import (
    QtCore,
    QtGui,
    pil_resampling_lanczos,
    qimage_to_pil_rgb,
)

QMarginsF = QtCore.QMarginsF
QRectF = QtCore.QRectF
QSizeF = QtCore.QSizeF
Qt = QtCore.Qt
QColor = QtGui.QColor
QFont = QtGui.QFont
QImage = QtGui.QImage
QPageLayout = QtGui.QPageLayout
QPageSize = QtGui.QPageSize
QPainter = QtGui.QPainter
QPdfWriter = QtGui.QPdfWriter
QPen = QtGui.QPen

# Landscape physical sheet dimensions in millimeters (width_mm, height_mm)
COVER_PAPER_PRESETS_MM = {
    "A3": (420.0, 297.0),
    "SRA3": (450.0, 320.0),
    "A3+": (483.0, 329.0),
}

# Standard paper caliper (thickness per physical sheet in mm)
PAPER_GSM_CALIPER_MM = {
    70: 0.09,
    80: 0.10,
    100: 0.12,
    120: 0.14,
}


@dataclass
class CoverA3Config:
    cover_mode: str = "book_wrap"  # book_wrap | single_a3 | double_a4
    paper_preset: str = "A3"  # A3 | SRA3 | A3+
    rtl_book: bool = True  # Arabic book: Front on Left, Spine Center, Back on Right
    spine_width_mm: float = 0.0  # 0..60 mm
    spine_color_mode: str = "auto"  # auto | white | custom
    spine_custom_color: str = "#1E293B"
    spine_text: str = ""
    spine_text_color: str = "#FFFFFF"
    spine_font_pt: int = 14
    scale_mode: str = "fill"  # fill | fit | stretch
    margin_top_mm: float = 0.0
    margin_bottom_mm: float = 0.0
    margin_right_mm: float = 0.0
    margin_left_mm: float = 0.0
    offset_x_mm: float = 0.0  # tray alignment shift -15..+15 mm
    offset_y_mm: float = 0.0
    front_zoom: float = 100.0  # 50..200%
    back_zoom: float = 100.0
    front_rotate: int = 0  # 0 | 90 | 180 | 270
    back_rotate: int = 0
    brightness: float = 1.0  # 0.5..1.5
    contrast: float = 1.0  # 0.5..1.6
    saturation: float = 1.0  # 0.0..1.8
    sharpness: float = 1.0  # 0.5..2.0
    color_mode: str = "color"  # color | grayscale
    draw_fold_marks: bool = True
    draw_crop_marks: bool = False
    dpi: int = 300


def get_cover_sheet_mm(paper_preset: str) -> Tuple[float, float]:
    """Return landscape (width_mm, height_mm) for the chosen A3-family paper preset."""
    return COVER_PAPER_PRESETS_MM.get(paper_preset, (420.0, 297.0))


def estimate_spine_width_mm(
    total_pages: int,
    paper_gsm: int = 80,
    duplex: bool = True,
    cover_extra_mm: float = 0.5,
) -> float:
    """
    Estimate book spine thickness in mm from page count, paper weight (gsm),
    and simplex/duplex printing, rounded to the nearest 0.5 mm.
    """
    pages = max(1, int(total_pages))
    sheets = math.ceil(pages / 2.0) if duplex else pages
    caliper = PAPER_GSM_CALIPER_MM.get(int(paper_gsm), 0.10)
    raw = sheets * caliper + max(0.0, float(cover_extra_mm))
    rounded = round(raw * 2.0) / 2.0
    return max(0.0, min(60.0, rounded))


def load_cover_source(
    path: str | Path, page_index: int = 0, dpi: int = 300
) -> Tuple[Image.Image, int]:
    """
    Load an image file (EXIF-aware RGB over white) OR a specific PDF page.
    Returns (PIL.Image RGB, total_pages).
    """
    p = Path(path)
    if p.suffix.lower() == ".pdf":
        return render_pdf_page_pil(p, page_index=page_index, dpi=dpi, grayscale=False)

    with Image.open(p) as raw:
        n_frames = max(1, int(getattr(raw, "n_frames", 1)))
        idx = max(0, min(page_index, n_frames - 1))
        if n_frames > 1:
            raw.seek(idx)
        transposed = ImageOps.exif_transpose(raw)
        if transposed.mode in ("RGBA", "LA") or (
            transposed.mode == "P" and "transparency" in transposed.info
        ):
            rgba = transposed.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[3])
            return bg, n_frames
        return transposed.convert("RGB"), n_frames


def sample_edge_color(img: Image.Image, edge: str = "right") -> Tuple[int, int, int]:
    """Sample median RGB along a thin strip on the chosen edge for seamless auto spine color."""
    rgb = np.array(img.convert("RGB"))
    h, w = rgb.shape[:2]
    strip_w = max(2, min(14, w // 20))
    if edge == "left":
        strip = rgb[:, :strip_w, :]
    elif edge == "right":
        strip = rgb[:, max(0, w - strip_w) :, :]
    else:
        strip = rgb
    med = np.median(strip.reshape(-1, 3), axis=0)
    return int(med[0]), int(med[1]), int(med[2])


def _hex_to_rgb(hex_color: str, fallback: Tuple[int, int, int] = (30, 41, 59)) -> Tuple[int, int, int]:
    s = (hex_color or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
        except ValueError:
            pass
    return fallback


def apply_cover_enhancements(img: Image.Image, config: CoverA3Config) -> Image.Image:
    """Apply brightness, contrast, color saturation, sharpness, and optional grayscale."""
    out = img.convert("RGB")
    if abs(config.brightness - 1.0) > 0.01:
        out = ImageEnhance.Brightness(out).enhance(max(0.2, min(2.0, config.brightness)))
    if abs(config.contrast - 1.0) > 0.01:
        out = ImageEnhance.Contrast(out).enhance(max(0.2, min(2.2, config.contrast)))
    if config.color_mode == "grayscale":
        out = ImageOps.grayscale(out).convert("RGB")
    elif abs(config.saturation - 1.0) > 0.01:
        out = ImageEnhance.Color(out).enhance(max(0.0, min(2.5, config.saturation)))
    if abs(config.sharpness - 1.0) > 0.01:
        out = ImageEnhance.Sharpness(out).enhance(max(0.2, min(2.5, config.sharpness)))
    return out


def _rotate_image_deg(img: Image.Image, deg: int) -> Image.Image:
    norm = int(deg) % 360
    if norm == 90:
        return img.rotate(-90, expand=True)
    if norm == 180:
        return img.rotate(180, expand=True)
    if norm == 270:
        return img.rotate(90, expand=True)
    return img


def _paste_image_in_panel(
    canvas: Image.Image,
    src_img: Image.Image,
    rect: Tuple[int, int, int, int],
    scale_mode: str,
    zoom_pct: float,
    rotate_deg: int,
    config: CoverA3Config,
) -> None:
    """Render src_img clipped cleanly inside rect=(x, y, w, h) with zoom, rotation, & enhancements."""
    rx, ry, rw, rh = rect
    if rw <= 2 or rh <= 2:
        return

    processed = apply_cover_enhancements(_rotate_image_deg(src_img, rotate_deg), config)
    iw, ih = processed.size
    if iw <= 0 or ih <= 0:
        return

    zoom = max(0.3, min(3.0, float(zoom_pct) / 100.0))
    lanczos = pil_resampling_lanczos()
    panel_bg = Image.new("RGB", (rw, rh), (255, 255, 255))

    if scale_mode == "stretch":
        tw = max(1, int(round(rw * zoom)))
        th = max(1, int(round(rh * zoom)))
    elif scale_mode == "fit":
        s = min(rw / float(iw), rh / float(ih)) * zoom
        tw = max(1, int(round(iw * s)))
        th = max(1, int(round(ih * s)))
    else:
        # 'fill': cover full panel neatly without white bars
        s = max(rw / float(iw), rh / float(ih)) * zoom
        tw = max(1, int(round(iw * s)))
        th = max(1, int(round(ih * s)))

    resized = processed.resize((tw, th), resample=lanczos)
    px = (rw - tw) // 2
    py = (rh - th) // 2
    panel_bg.paste(resized, (px, py))
    canvas.paste(panel_bg, (rx, ry))


def _draw_tick_marks_vertical(
    draw: ImageDraw.ImageDraw,
    x: int,
    sheet_h: int,
    inner_top: int,
    inner_bottom: int,
    mm_to_px: float,
) -> None:
    tick_len = max(6, int(round(4.5 * mm_to_px)))
    gap = max(2, int(round(1.0 * mm_to_px)))
    color = (30, 41, 59)
    # Top tick
    y_top_end = max(1, inner_top - gap)
    y_top_start = max(0, y_top_end - tick_len)
    if y_top_end > y_top_start:
        draw.line([(x, y_top_start), (x, y_top_end)], fill=color, width=max(1, int(mm_to_px * 0.25)))
    elif inner_top == 0:
        draw.line([(x, 0), (x, min(sheet_h - 1, tick_len))], fill=color, width=max(1, int(mm_to_px * 0.25)))
    # Bottom tick
    y_bot_start = min(sheet_h - 2, inner_bottom + gap)
    y_bot_end = min(sheet_h - 1, y_bot_start + tick_len)
    if y_bot_end > y_bot_start:
        draw.line([(x, y_bot_start), (x, y_bot_end)], fill=color, width=max(1, int(mm_to_px * 0.25)))
    elif inner_bottom >= sheet_h - 1:
        draw.line([(x, max(0, sheet_h - 1 - tick_len)), (x, sheet_h - 1)], fill=color, width=max(1, int(mm_to_px * 0.25)))


def _draw_crop_marks(
    draw: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    sheet_w: int,
    sheet_h: int,
    mm_to_px: float,
) -> None:
    tick = max(8, int(round(5.0 * mm_to_px)))
    lw = max(1, int(mm_to_px * 0.25))
    col = (15, 23, 42)
    corners = [(x0, y0, -1, -1), (x1, y0, 1, -1), (x0, y1, -1, 1), (x1, y1, 1, 1)]
    for cx, cy, dx, dy in corners:
        hx0, hx1 = (cx, min(sheet_w - 1, cx + tick)) if dx > 0 else (max(0, cx - tick), cx)
        vy0, vy1 = (cy, min(sheet_h - 1, cy + tick)) if dy > 0 else (max(0, cy - tick), cy)
        draw.line([(hx0, cy), (hx1, cy)], fill=col, width=lw)
        draw.line([(cx, vy0), (cx, vy1)], fill=col, width=lw)


def compose_a3_cover_sheet(
    front_img: Optional[Image.Image],
    back_img: Optional[Image.Image],
    config: CoverA3Config,
    preview_dpi: Optional[int] = None,
    show_overlay_guides: bool = False,
) -> Image.Image:
    """
    Compose a landscape A3 / SRA3 / A3+ cover sheet ready for direct printing or PDF export.
    Modes:
      - 'book_wrap': Front + Spine + Back (RTL Arabic default: Front on Left, Spine Center, Back on Right)
      - 'single_a3': Single full A3 poster/cover spread
      - 'double_a4': 2×A4 panels side-by-side (uses back_img for second slot, or duplicates front_img)
    """
    dpi = preview_dpi or config.dpi
    mm_to_px = dpi / 25.4
    sheet_w_mm, sheet_h_mm = get_cover_sheet_mm(config.paper_preset)
    sheet_w = max(200, int(round(sheet_w_mm * mm_to_px)))
    sheet_h = max(150, int(round(sheet_h_mm * mm_to_px)))
    sheet = Image.new("RGB", (sheet_w, sheet_h), (255, 255, 255))

    m_left = max(0.0, float(config.margin_left_mm)) * mm_to_px
    m_top = max(0.0, float(config.margin_top_mm)) * mm_to_px
    m_right = max(0.0, float(config.margin_right_mm)) * mm_to_px
    m_bottom = max(0.0, float(config.margin_bottom_mm)) * mm_to_px
    off_x = float(config.offset_x_mm) * mm_to_px
    off_y = float(config.offset_y_mm) * mm_to_px

    inner_x = int(round(m_left + off_x))
    inner_y = int(round(m_top + off_y))
    inner_w = max(20, int(round(sheet_w - m_left - m_right)))
    inner_h = max(20, int(round(sheet_h - m_top - m_bottom)))
    inner_x1 = min(sheet_w, inner_x + inner_w)
    inner_y1 = min(sheet_h, inner_y + inner_h)

    draw = ImageDraw.Draw(sheet)
    guide_labels = []  # (rect, label_text) for preview-only overlay
    fold_xs = []

    if config.cover_mode == "single_a3":
        src = front_img or back_img
        if src is not None:
            _paste_image_in_panel(
                sheet,
                src,
                (inner_x, inner_y, inner_w, inner_h),
                config.scale_mode,
                config.front_zoom,
                config.front_rotate,
                config,
            )
        mid_x = inner_x + inner_w // 2
        fold_xs.append(mid_x)
        guide_labels.append(((inner_x, inner_y, inner_w, inner_h), "غلاف A3 كامل"))
    elif config.cover_mode == "double_a4":
        half_w = inner_w // 2
        left_rect = (inner_x, inner_y, half_w, inner_h)
        right_rect = (inner_x + half_w, inner_y, inner_w - half_w, inner_h)
        src_left = front_img or back_img
        src_right = back_img or front_img
        if src_left is not None:
            _paste_image_in_panel(
                sheet,
                src_left,
                left_rect,
                config.scale_mode,
                config.front_zoom,
                config.front_rotate,
                config,
            )
        if src_right is not None:
            _paste_image_in_panel(
                sheet,
                src_right,
                right_rect,
                config.scale_mode,
                config.back_zoom if back_img is not None else config.front_zoom,
                config.back_rotate if back_img is not None else config.front_rotate,
                config,
            )
        fold_xs.append(inner_x + half_w)
        guide_labels.append((left_rect, "نسخة A4 (1)"))
        guide_labels.append((right_rect, "نسخة A4 (2)" if back_img else "نسخة A4 (مكررة)"))
    else:
        # book_wrap: Front + Spine + Back
        spine_px = max(0, int(round(max(0.0, float(config.spine_width_mm)) * mm_to_px)))
        spine_px = min(spine_px, inner_w // 2)
        panel_w = max(10, (inner_w - spine_px) // 2)
        right_w = max(10, inner_w - spine_px - panel_w)

        left_rect = (inner_x, inner_y, panel_w, inner_h)
        spine_rect = (inner_x + panel_w, inner_y, spine_px, inner_h)
        right_rect = (inner_x + panel_w + spine_px, inner_y, right_w, inner_h)

        # Arabic RTL book laid flat outside-up: Front is on the LEFT, Back is on the RIGHT!
        if config.rtl_book:
            front_rect, back_rect = left_rect, right_rect
            front_lbl, back_lbl = "الوجه الأمامي (Front)", "الوجه الخلفي (Back)"
        else:
            back_rect, front_rect = left_rect, right_rect
            front_lbl, back_lbl = "الوجه الأمامي (Front)", "الوجه الخلفي (Back)"

        if front_img is not None:
            _paste_image_in_panel(
                sheet,
                front_img,
                front_rect,
                config.scale_mode,
                config.front_zoom,
                config.front_rotate,
                config,
            )
        if back_img is not None:
            _paste_image_in_panel(
                sheet,
                back_img,
                back_rect,
                config.scale_mode,
                config.back_zoom,
                config.back_rotate,
                config,
            )

        # Spine fill
        if spine_px > 0:
            if config.spine_color_mode == "white":
                sp_rgb = (255, 255, 255)
            elif config.spine_color_mode == "custom":
                sp_rgb = _hex_to_rgb(config.spine_custom_color)
            else:
                # Auto sample from inner edge of front cover (or back cover)
                if front_img is not None:
                    sample_side = "right" if config.rtl_book else "left"
                    sp_rgb = sample_edge_color(
                        apply_cover_enhancements(_rotate_image_deg(front_img, config.front_rotate), config),
                        edge=sample_side,
                    )
                elif back_img is not None:
                    sample_side = "left" if config.rtl_book else "right"
                    sp_rgb = sample_edge_color(
                        apply_cover_enhancements(_rotate_image_deg(back_img, config.back_rotate), config),
                        edge=sample_side,
                    )
                else:
                    sp_rgb = (226, 232, 240)
            sx, sy, sw, sh = spine_rect
            draw.rectangle([sx, sy, sx + sw, sy + sh], fill=sp_rgb)
            fold_xs.extend([sx, sx + sw])
        else:
            fold_xs.append(inner_x + panel_w)

        guide_labels.append((front_rect, front_lbl))
        guide_labels.append((back_rect, back_lbl))
        if spine_px > 0:
            guide_labels.append((spine_rect, f"الكعب ({config.spine_width_mm:.1f} مم)"))

    # Draw vertical Arabic/English spine text using Qt HarfBuzz shaping
    if (
        config.cover_mode == "book_wrap"
        and config.spine_text.strip()
        and config.spine_width_mm >= 3.0
    ):
        sx = inner_x + max(10, (inner_w - int(round(config.spine_width_mm * mm_to_px))) // 2)
        sp_px = max(8, int(round(config.spine_width_mm * mm_to_px)))
        cx = sx + sp_px / 2.0
        cy = inner_y + inner_h / 2.0
        qimg = pil_to_qimage(sheet).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        qp = QPainter(qimg)
        qp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        qp.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        font_px = max(9, int(round((config.spine_font_pt * 25.4 / 72.0) * mm_to_px)))
        # Ensure text fits comfortably inside spine width
        font_px = min(font_px, max(8, int(sp_px * 0.72)))
        qfont = QFont("Cairo", 1)
        qfont.setPixelSize(font_px)
        qfont.setBold(True)
        qp.setFont(qfont)
        qp.setPen(QColor(config.spine_text_color or "#FFFFFF"))
        qp.save()
        qp.translate(cx, cy)
        qp.rotate(90.0 if config.rtl_book else -90.0)
        qp.drawText(
            QRectF(-inner_h * 0.46, -sp_px / 2.0, inner_h * 0.92, float(sp_px)),
            int(Qt.AlignmentFlag.AlignCenter),
            config.spine_text.strip(),
        )
        qp.restore()
        qp.end()
        sheet = qimage_to_pil_rgb(qimg)
        draw = ImageDraw.Draw(sheet)

    # Physical fold & crop marks (printed cleanly!)
    if config.draw_fold_marks:
        for fx in fold_xs:
            if 0 <= fx < sheet_w:
                _draw_tick_marks_vertical(draw, fx, sheet_h, inner_y, inner_y1, mm_to_px)
    if config.draw_crop_marks:
        _draw_crop_marks(
            draw,
            max(0, inner_x),
            max(0, inner_y),
            min(sheet_w - 1, inner_x1),
            min(sheet_h - 1, inner_y1),
            sheet_w,
            sheet_h,
            mm_to_px,
        )

    # Non-destructive preview-only guide lines and Arabic panel labels
    if show_overlay_guides:
        qimg = pil_to_qimage(sheet).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        qp = QPainter(qimg)
        qp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        qp.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        pen = QPen(QColor("#6366F1"))
        pen.setStyle(Qt.PenStyle.DashLine)
        pen.setWidthF(max(1.2, dpi * 0.014))
        qp.setPen(pen)
        for fx in fold_xs:
            qp.drawLine(int(fx), 0, int(fx), sheet_h)

        border_pen = QPen(QColor(16, 185, 129, 175))
        border_pen.setStyle(Qt.PenStyle.DotLine)
        border_pen.setWidthF(max(1.0, dpi * 0.012))
        qp.setPen(border_pen)
        qp.drawRect(QRectF(inner_x, inner_y, inner_w, inner_h))

        lbl_font = QFont("Cairo", 1)
        lbl_font.setPixelSize(max(10, int(sheet_h * 0.032)))
        lbl_font.setBold(True)
        qp.setFont(lbl_font)

        for (gx, gy, gw, gh), label_txt in guide_labels:
            if gw < 36:
                continue
            pill_w = min(gw - 10, max(90, len(label_txt) * int(lbl_font.pixelSize() * 0.65)))
            pill_h = max(20, int(lbl_font.pixelSize() * 1.55))
            bx = gx + (gw - pill_w) / 2.0
            by = gy + 10.0
            qp.setPen(Qt.PenStyle.NoPen)
            qp.setBrush(QColor(15, 23, 42, 185))
            qp.drawRoundedRect(QRectF(bx, by, pill_w, pill_h), 6.0, 6.0)
            qp.setPen(QColor("#F8FAFC"))
            qp.drawText(QRectF(bx, by, pill_w, pill_h), int(Qt.AlignmentFlag.AlignCenter), label_txt)

        qp.end()
        sheet = qimage_to_pil_rgb(qimg)

    return sheet


def export_a3_cover_to_pdf(
    front_img: Optional[Image.Image],
    back_img: Optional[Image.Image],
    config: CoverA3Config,
    out_pdf_path: str | Path,
) -> Path:
    """Export the composed A3 / SRA3 / A3+ landscape cover sheet to a 300-DPI PDF file."""
    out_p = Path(out_pdf_path)
    sheet_pil = compose_a3_cover_sheet(
        front_img,
        back_img,
        config,
        preview_dpi=None,
        show_overlay_guides=False,
    )
    w_mm, h_mm = get_cover_sheet_mm(config.paper_preset)

    writer = QPdfWriter(str(out_p))
    if config.paper_preset == "A3":
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A3))
    else:
        writer.setPageSize(QPageSize(QSizeF(min(w_mm, h_mm), max(w_mm, h_mm)), QPageSize.Unit.Millimeter, config.paper_preset))
    writer.setPageOrientation(QPageLayout.Orientation.Landscape)
    writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
    writer.setResolution(config.dpi)

    painter = QPainter(writer)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    rect = writer.pageLayout().fullRectPixels(writer.resolution())
    qimg = pil_to_qimage(sheet_pil)
    painter.drawImage(QRectF(0, 0, float(rect.width()), float(rect.height())), qimg)
    painter.end()
    return out_p
