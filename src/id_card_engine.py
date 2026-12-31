from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps
from .qt_compat import (
    QtCore,
    QtGui,
    pil_resampling_lanczos,
    qimage_to_pil_rgb,
)

QMarginsF = QtCore.QMarginsF
QRectF = QtCore.QRectF
Qt = QtCore.Qt
QColor = QtGui.QColor
QFont = QtGui.QFont
QImage = QtGui.QImage
QPageLayout = QtGui.QPageLayout
QPageSize = QtGui.QPageSize
QPainter = QtGui.QPainter
QPdfWriter = QtGui.QPdfWriter

from .converter import pil_to_qimage

# Standard ISO/IEC 7810 ID-1 (Egyptian National ID, Driver's License, Bank Card)
ID_CARD_WIDTH_MM = 85.60
ID_CARD_HEIGHT_MM = 53.98
A4_WIDTH_MM = 210.0
A4_HEIGHT_MM = 297.0


@dataclass
class IdCardLayoutConfig:
    layout_mode: str = "vertical"  # vertical (وش فوق وضهر تحت) | horizontal (جنب بعض)
    copies_on_sheet: int = 1  # 1 | 2 | 3 | 4 | 8
    scale_percent: int = 100  # 100 = exact 85.6 x 54 mm real physical card size
    filter_mode: str = "scanner_color"  # original | scanner_color | scanner_bw | crisp_gray
    rounded_corners: bool = True
    draw_card_border: bool = True
    draw_cut_guides: bool = False
    vertical_position: str = "top_center"  # top_center | center
    gap_mm: float = 10.0
    dpi: int = 300
    watermark_text: str = ""


def load_card_image(path: str | Path) -> Image.Image:
    """Load an image file respecting EXIF phone orientation into clean RGB."""
    with Image.open(path) as raw:
        transposed = ImageOps.exif_transpose(raw)
        if transposed.mode in ("RGBA", "LA") or (
            transposed.mode == "P" and "transparency" in transposed.info
        ):
            rgba = transposed.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[3])
            return bg
        return transposed.convert("RGB")


def _order_quad_points(pts: np.ndarray) -> np.ndarray:
    """Order 4 corner points as: top-left, top-right, bottom-right, bottom-left."""
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def _compute_perspective_coeffs(dst_pts: np.ndarray, src_pts: np.ndarray):
    """
    Solve the 8-parameter perspective homography mapping destination pixels (x, y)
    back to source pixels (X, Y) for Pillow's Image.PERSPECTIVE transform.
    """
    matrix = []
    for (x, y), (X, Y) in zip(dst_pts, src_pts):
        matrix.append([x, y, 1.0, 0.0, 0.0, 0.0, -X * x, -X * y])
        matrix.append([0.0, 0.0, 0.0, x, y, 1.0, -Y * x, -Y * y])
    A = np.array(matrix, dtype=np.float64)
    B = np.array(src_pts, dtype=np.float64).reshape(8)
    res = np.linalg.solve(A, B)
    return tuple(float(v) for v in res)


def warp_perspective_pil(pil_img: Image.Image, corners_xy) -> Image.Image:
    """
    Pure NumPy + Pillow 4-corner perspective warp (zero OpenCV / mfplat.dll dependency!).
    Orders corners as TL, TR, BR, BL and warps into an upright flat RGB rectangle.
    """
    pts = _order_quad_points(np.array(corners_xy, dtype="float32"))
    tl, tr, br, bl = pts
    w_a = float(np.linalg.norm(br - bl))
    w_b = float(np.linalg.norm(tr - tl))
    max_w = max(80, int(round(max(w_a, w_b))))

    h_a = float(np.linalg.norm(tr - br))
    h_b = float(np.linalg.norm(tl - bl))
    max_h = max(60, int(round(max(h_a, h_b))))

    dst = np.array(
        [[0.0, 0.0], [max_w - 1.0, 0.0], [max_w - 1.0, max_h - 1.0], [0.0, max_h - 1.0]],
        dtype="float64",
    )
    coeffs = _compute_perspective_coeffs(dst, pts.astype("float64"))
    transform_mode = getattr(getattr(Image, "Transform", Image), "PERSPECTIVE", Image.PERSPECTIVE)
    bicubic = getattr(getattr(Image, "Resampling", Image), "BICUBIC", Image.BICUBIC)
    return pil_img.convert("RGB").transform(
        (max_w, max_h),
        transform_mode,
        coeffs,
        resample=bicubic,
    )


def _otsu_threshold(values_u8: np.ndarray) -> int:
    """Pure-NumPy Otsu threshold for a 2D uint8 array."""
    hist = np.bincount(values_u8.ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    if total <= 0:
        return 128
    bins = np.arange(256, dtype=np.float64)
    sum_total = np.dot(hist, bins)
    sum_bg = 0.0
    w_bg = 0.0
    best_var = -1.0
    best_t = 35
    for t in range(256):
        w_bg += hist[t]
        if w_bg == 0.0:
            continue
        w_fg = total - w_bg
        if w_fg == 0.0:
            break
        sum_bg += t * hist[t]
        m_bg = sum_bg / w_bg
        m_fg = (sum_total - sum_bg) / w_fg
        var_between = w_bg * w_fg * (m_bg - m_fg) ** 2
        if var_between > best_var:
            best_var = var_between
            best_t = t
    return best_t


def auto_crop_and_straighten_card(pil_img: Image.Image) -> Tuple[Image.Image, bool]:
    """
    Pure NumPy + Pillow ID card detector & perspective straightener (zero OpenCV / mfplat.dll!):
      - Downscales for fast border-color distance segmentation (desk background estimation)
      - Thresholds with Otsu + Median noise cleanup
      - Extracts extreme quadrilateral corners of the card region and perspective-warps it
      - Normalizes orientation to horizontal ISO ID-1 aspect ratio
    Returns (processed_image, detected_successfully).
    """
    src_rgb = pil_img.convert("RGB")
    orig_w, orig_h = src_rgb.size
    if orig_w < 80 or orig_h < 80:
        return pil_img, False

    max_dim = 600.0
    scale = min(1.0, max_dim / max(orig_w, orig_h))
    sw = max(40, int(round(orig_w * scale)))
    sh = max(40, int(round(orig_h * scale)))
    small_pil = src_rgb.resize((sw, sh), resample=pil_resampling_lanczos())
    small = np.array(small_pil, dtype=np.float32)

    # Estimate desk background color from 6px outer border
    b = max(3, min(8, min(sw, sh) // 20))
    border_pixels = np.concatenate(
        [
            small[:b, :, :].reshape(-1, 3),
            small[-b:, :, :].reshape(-1, 3),
            small[:, :b, :].reshape(-1, 3),
            small[:, -b:, :].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_median = np.median(border_pixels, axis=0)
    dist = np.linalg.norm(small - bg_median, axis=2)
    dist_u8 = np.clip(dist * (255.0 / max(1.0, float(np.percentile(dist, 99.5)))), 0, 255).astype(np.uint8)

    thr = max(28, _otsu_threshold(dist_u8))
    mask_u8 = (dist_u8 >= thr).astype(np.uint8) * 255
    mask_clean = np.array(Image.fromarray(mask_u8, mode="L").filter(ImageFilter.MedianFilter(5)))

    ys, xs = np.where(mask_clean > 127)
    img_area = float(sw * sh)
    fg_area = float(len(xs))
    if fg_area < img_area * 0.12 or fg_area > img_area * 0.94:
        return pil_img, False

    # Use bounding-box area sanity check + 4 extreme convex quad corners
    pts_xy = np.stack([xs, ys], axis=1).astype(np.float32)
    sums = pts_xy.sum(axis=1)
    diffs = np.diff(pts_xy, axis=1).ravel()
    quad_small = np.array(
        [
            pts_xy[int(np.argmin(sums))],   # TL
            pts_xy[int(np.argmin(diffs))],  # TR
            pts_xy[int(np.argmax(sums))],   # BR
            pts_xy[int(np.argmax(diffs))],  # BL
        ],
        dtype="float32",
    )

    ordered = _order_quad_points(quad_small)
    w1 = float(np.linalg.norm(ordered[1] - ordered[0]))
    w2 = float(np.linalg.norm(ordered[2] - ordered[3]))
    h1 = float(np.linalg.norm(ordered[3] - ordered[0]))
    h2 = float(np.linalg.norm(ordered[2] - ordered[1]))
    avg_w = (w1 + w2) / 2.0
    avg_h = (h1 + h2) / 2.0
    if min(avg_w, avg_h) < 25.0:
        return pil_img, False

    ratio = max(avg_w, avg_h) / min(avg_w, avg_h)
    if not (1.20 <= ratio <= 1.95):
        # Fallback: try pure foreground bounding box if tilted corners skewed ratio
        x0, x1 = float(xs.min()), float(xs.max())
        y0, y1 = float(ys.min()), float(ys.max())
        bw, bh = x1 - x0, y1 - y0
        if min(bw, bh) < 25.0:
            return pil_img, False
        bratio = max(bw, bh) / min(bw, bh)
        if not (1.20 <= bratio <= 1.95):
            return pil_img, False
        ordered = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], dtype="float32")

    full_quad = ordered / scale
    warped = warp_perspective_pil(src_rgb, full_quad)
    if warped.height > warped.width * 1.15:
        warped = warped.rotate(-90, expand=True)
    return warped, True


def apply_scanner_filter(pil_img: Image.Image, mode: str) -> Image.Image:
    """
    Pure NumPy + Pillow scanner enhancement (zero OpenCV / mfplat.dll dependency!):
      - 'original': untouched colors
      - 'scanner_color': gently brightens background shadows in YCbCr luminance, boosts clarity & sharpness
      - 'crisp_gray': clean high-clarity grayscale ideal for laser B&W printers (preserves face photo!)
      - 'scanner_bw': strong document photocopy look with bright white background & sharp dark text
    """
    if mode == "original":
        return pil_img.convert("RGB")

    if mode == "scanner_color":
        ycbcr = pil_img.convert("YCbCr")
        y_ch, cb_ch, cr_ch = ycbcr.split()
        y_arr = np.array(y_ch, dtype=np.float32)
        bg_pil = y_ch.filter(ImageFilter.GaussianBlur(radius=30))
        bg_arr = np.maximum(np.array(bg_pil, dtype=np.float32), 1.0)
        norm_y = np.clip((y_arr / bg_arr) * 228.0, 0.0, 255.0)
        blended_y = np.clip(norm_y * 0.55 + y_arr * 0.45 + 4.0, 0.0, 255.0).astype(np.uint8)
        merged = Image.merge("YCbCr", (Image.fromarray(blended_y, mode="L"), cb_ch, cr_ch))
        out_pil = merged.convert("RGB")
        out_pil = ImageEnhance.Contrast(out_pil).enhance(1.14)
        out_pil = ImageEnhance.Sharpness(out_pil).enhance(1.35)
        return out_pil

    if mode == "crisp_gray":
        gray_pil = pil_img.convert("L")
        gray_arr = np.array(gray_pil, dtype=np.float32)
        bg_pil = gray_pil.filter(ImageFilter.GaussianBlur(radius=30))
        bg_arr = np.maximum(np.array(bg_pil, dtype=np.float32), 1.0)
        norm = np.clip((gray_arr / bg_arr) * 235.0, 0.0, 255.0)
        blended = np.clip(norm * 0.60 + gray_arr * 0.40 + 5.0, 0.0, 255.0).astype(np.uint8)
        out_pil = Image.fromarray(blended, mode="L").convert("RGB")
        out_pil = ImageEnhance.Contrast(out_pil).enhance(1.20)
        out_pil = ImageEnhance.Sharpness(out_pil).enhance(1.40)
        return out_pil

    if mode == "scanner_bw":
        gray_pil = pil_img.convert("L")
        gray_arr = np.array(gray_pil, dtype=np.float32)
        bg_pil = gray_pil.filter(ImageFilter.GaussianBlur(radius=24))
        bg_arr = np.maximum(np.array(bg_pil, dtype=np.float32), 1.0)
        divided = np.clip((gray_arr / bg_arr) * 248.0, 0.0, 255.0)
        stretched = np.clip((divided - 28.0) * (255.0 / 218.0), 0.0, 255.0).astype(np.uint8)
        out_pil = Image.fromarray(stretched, mode="L").convert("RGB")
        out_pil = out_pil.filter(ImageFilter.UnsharpMask(radius=1.2, percent=130, threshold=3))
        return out_pil

    return pil_img.convert("RGB")


def _prepare_single_card_graphic(
    img: Image.Image,
    target_w_px: int,
    target_h_px: int,
    config: IdCardLayoutConfig,
) -> Image.Image:
    """Resize card cleanly onto exact card canvas with optional rounded corners & crisp border."""
    filtered = apply_scanner_filter(img, config.filter_mode)
    # Fit inside target card box preserving aspect ratio (or gently filling standard ID ratio)
    fitted = ImageOps.fit(
        filtered,
        (target_w_px, target_h_px),
        method=pil_resampling_lanczos(),
    )

    card_rgba = fitted.convert("RGBA")
    radius = int(min(target_w_px, target_h_px) * 0.055) if config.rounded_corners else 0

    if radius > 0:
        mask = Image.new("L", (target_w_px, target_h_px), 0)
        m_draw = ImageDraw.Draw(mask)
        m_draw.rounded_rectangle(
            [0, 0, target_w_px - 1, target_h_px - 1], radius=radius, fill=255
        )
        out = Image.new("RGBA", (target_w_px, target_h_px), (255, 255, 255, 0))
        out.paste(card_rgba, (0, 0), mask=mask)
    else:
        out = card_rgba

    if config.draw_card_border:
        b_draw = ImageDraw.Draw(out)
        bw = max(1, int(target_w_px * 0.0035))
        b_draw.rounded_rectangle(
            [bw // 2, bw // 2, target_w_px - 1 - bw // 2, target_h_px - 1 - bw // 2],
            radius=radius,
            outline=(148, 163, 184, 255),
            width=bw,
        )
    return out


def compose_id_card_a4_sheet(
    front_img: Optional[Image.Image],
    back_img: Optional[Image.Image],
    config: IdCardLayoutConfig,
    preview_dpi: Optional[int] = None,
) -> Image.Image:
    """
    Compose Front & Back ID card images onto a crisp A4 white sheet (`210 x 297 mm`)
    at exact physical millimeter proportions!
    Supports:
      - Vertical pair (Front above Back) or Horizontal pair (Front right, Back left)
      - 1, 2, 3, 4, or 8 complete Front+Back copies on the same A4 sheet!
      - Optional dashed cut guides & optional diagonal security watermark.
    """
    dpi = preview_dpi or config.dpi
    mm_to_px = dpi / 25.4

    sheet_w = int(round(A4_WIDTH_MM * mm_to_px))
    sheet_h = int(round(A4_HEIGHT_MM * mm_to_px))
    sheet = Image.new("RGB", (sheet_w, sheet_h), (255, 255, 255))

    if front_img is None and back_img is None:
        return sheet

    scale = max(0.5, min(2.2, config.scale_percent / 100.0))
    copies = max(1, config.copies_on_sheet)

    # Determine grid of complete ID pairs on the A4 page
    if copies == 1:
        pair_cols, pair_rows = 1, 1
        pair_orient = config.layout_mode  # 'vertical' or 'horizontal'
    elif copies == 2:
        # 2 complete copies: best arranged as 2 rows of horizontal pairs (Front | Back)
        # OR 2 columns of vertical pairs! Horizontal pairs stacked 2 rows fits 100% real size effortlessly!
        if config.layout_mode == "horizontal":
            pair_cols, pair_rows = 1, 2
            pair_orient = "horizontal"
        else:
            pair_cols, pair_rows = 2, 1
            pair_orient = "vertical"
    elif copies == 3:
        pair_cols, pair_rows = 1, 3
        pair_orient = "horizontal"
    elif copies == 4:
        pair_cols, pair_rows = 1, 4
        pair_orient = "horizontal"
    else:
        # 8 copies: 2 columns x 4 rows (auto-scales slightly so 16 card faces fit cleanly inside A4!)
        pair_cols, pair_rows = 2, 4
        pair_orient = "horizontal"

    margin_px = int(round(10.0 * mm_to_px))
    inner_gap_px = int(round(config.gap_mm * mm_to_px))
    pair_gap_x = int(round(10.0 * mm_to_px))
    pair_gap_y = int(round(10.0 * mm_to_px))

    card_w = int(round(ID_CARD_WIDTH_MM * scale * mm_to_px))
    card_h = int(round(ID_CARD_HEIGHT_MM * scale * mm_to_px))

    # Build dimensions of one Front+Back pair
    active_sides = [im for im in (front_img, back_img) if im is not None]
    num_sides = len(active_sides)

    if num_sides == 1:
        pair_w, pair_h = card_w, card_h
    elif pair_orient == "horizontal":
        pair_w = card_w * 2 + inner_gap_px
        pair_h = card_h
    else:
        pair_w = card_w
        pair_h = card_h * 2 + inner_gap_px

    # Ensure total grid never overflows safe printable A4 area
    avail_w = sheet_w - 2 * margin_px - (pair_cols - 1) * pair_gap_x
    avail_h = sheet_h - 2 * margin_px - (pair_rows - 1) * pair_gap_y
    fit_ratio = min(
        1.0,
        avail_w / max(1, pair_w * pair_cols),
        avail_h / max(1, pair_h * pair_rows),
    )
    if fit_ratio < 1.0:
        card_w = max(40, int(card_w * fit_ratio))
        card_h = max(25, int(card_h * fit_ratio))
        inner_gap_px = max(6, int(inner_gap_px * fit_ratio))
        if num_sides == 1:
            pair_w, pair_h = card_w, card_h
        elif pair_orient == "horizontal":
            pair_w = card_w * 2 + inner_gap_px
            pair_h = card_h
        else:
            pair_w = card_w
            pair_h = card_h * 2 + inner_gap_px

    front_graphic = (
        _prepare_single_card_graphic(front_img, card_w, card_h, config)
        if front_img is not None
        else None
    )
    back_graphic = (
        _prepare_single_card_graphic(back_img, card_w, card_h, config)
        if back_img is not None
        else None
    )

    total_grid_w = pair_cols * pair_w + (pair_cols - 1) * pair_gap_x
    total_grid_h = pair_rows * pair_h + (pair_rows - 1) * pair_gap_y

    start_x = (sheet_w - total_grid_w) // 2
    if copies == 1 and config.vertical_position == "top_center":
        start_y = int(round(24.0 * mm_to_px))
    else:
        start_y = max(margin_px, (sheet_h - total_grid_h) // 2)

    draw = ImageDraw.Draw(sheet)

    for r in range(pair_rows):
        for c in range(pair_cols):
            px = start_x + c * (pair_w + pair_gap_x)
            py = start_y + r * (pair_h + pair_gap_y)

            if front_graphic is not None and back_graphic is not None:
                if pair_orient == "horizontal":
                    # RTL friendly: Front on right, Back on left!
                    front_pos = (px + card_w + inner_gap_px, py)
                    back_pos = (px, py)
                else:
                    # Vertical: Front on top, Back below!
                    front_pos = (px, py)
                    back_pos = (px, py + card_h + inner_gap_px)
                sheet.paste(front_graphic, front_pos, mask=front_graphic)
                sheet.paste(back_graphic, back_pos, mask=back_graphic)
            else:
                single = front_graphic or back_graphic
                if single is not None:
                    sheet.paste(single, (px, py), mask=single)

            # Optional dashed scissor cut lines around each copy block
            if config.draw_cut_guides and copies > 1:
                pad = max(4, pair_gap_x // 2)
                bx0 = max(4, px - pad)
                by0 = max(4, py - pad)
                bx1 = min(sheet_w - 5, px + pair_w + pad)
                by1 = min(sheet_h - 5, py + pair_h + pad)
                dash = max(6, int(2.5 * mm_to_px))
                col_guide = (180, 190, 205)
                for x_seg in range(bx0, bx1, dash * 2):
                    draw.line([(x_seg, by0), (min(bx1, x_seg + dash), by0)], fill=col_guide, width=1)
                    draw.line([(x_seg, by1), (min(bx1, x_seg + dash), by1)], fill=col_guide, width=1)
                for y_seg in range(by0, by1, dash * 2):
                    draw.line([(bx0, y_seg), (bx0, min(by1, y_seg + dash))], fill=col_guide, width=1)
                    draw.line([(bx1, y_seg), (bx1, min(by1, y_seg + dash))], fill=col_guide, width=1)

    # Optional security watermark across the cards (rendered via Qt HarfBuzz for flawless Arabic shaping!)
    wm_text = config.watermark_text.strip()
    if wm_text:
        qimg = pil_to_qimage(sheet).convertToFormat(
            QImage.Format.Format_ARGB32_Premultiplied
        )
        qp = QPainter(qimg)
        qp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        qp.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        font_pt = max(11, int(round(4.2 * mm_to_px)))
        qfont = QFont("Cairo", 1)
        qfont.setPixelSize(font_pt)
        qfont.setBold(True)
        qp.setFont(qfont)
        qp.setPen(QColor(220, 38, 38, 95))

        for r in range(pair_rows):
            for c in range(pair_cols):
                px = start_x + c * (pair_w + pair_gap_x)
                py = start_y + r * (pair_h + pair_gap_y)
                cx = px + pair_w / 2.0
                cy = py + pair_h / 2.0
                qp.save()
                qp.translate(cx, cy)
                qp.rotate(-18.0)
                qp.drawText(
                    QRectF(-pair_w / 2.0, -pair_h / 2.0, float(pair_w), float(pair_h)),
                    int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                    wm_text,
                )
                qp.restore()
        qp.end()

        sheet = qimage_to_pil_rgb(qimg)

    return sheet


def export_id_card_sheet_to_pdf(
    front_img: Optional[Image.Image],
    back_img: Optional[Image.Image],
    config: IdCardLayoutConfig,
    out_pdf_path: str | Path,
) -> Path:
    """Render the composed 300-DPI A4 ID card sheet into a standalone A4 PDF file."""
    out_p = Path(out_pdf_path)
    sheet_pil = compose_id_card_a4_sheet(front_img, back_img, config)

    writer = QPdfWriter(str(out_p))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageOrientation(QPageLayout.Orientation.Portrait)
    writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
    writer.setResolution(config.dpi)

    painter = QPainter(writer)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    rect = writer.pageLayout().paintRectPixels(writer.resolution())
    qimg = pil_to_qimage(sheet_pil)
    painter.drawImage(
        QRectF(0, 0, float(rect.width()), float(rect.height())), qimg
    )
    painter.end()
    return out_p
