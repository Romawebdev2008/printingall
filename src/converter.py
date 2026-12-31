from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Optional, Tuple

import pypdfium2 as pdfium
from PIL import Image, ImageOps
from .qt_compat import QtCore, QtGui, qtextdoc_print

QMarginsF = QtCore.QMarginsF
QObject = QtCore.QObject
QThread = QtCore.QThread
pyqtSignal = QtCore.pyqtSignal
QFont = QtGui.QFont
QImage = QtGui.QImage
QPageLayout = QtGui.QPageLayout
QPageSize = QtGui.QPageSize
QPdfWriter = QtGui.QPdfWriter
QTextDocument = QtGui.QTextDocument

_PDFIUM_LOCK = threading.RLock()

from .archive_helper import SESSION_TEMP
from .models import FileCategory, ItemStatus, PrintItem


def _read_text_smart(path: str | Path) -> str:
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "utf-8", "utf-16", "cp1256", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _has_arabic(text: str) -> bool:
    return bool(re.search(r"[\u0600-\u06FF]", text))


def convert_text_to_pdf(text_path: str | Path, out_pdf_path: str | Path) -> int:
    """Render a .txt/.md/.log file cleanly to an A4 PDF with proper Arabic RTL direction."""
    content = _read_text_smart(text_path)
    writer = QPdfWriter(str(out_pdf_path))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
    writer.setResolution(300)

    lines_html = []
    for line in content.splitlines():
        escaped = html.escape(line) if line.strip() else "&nbsp;"
        direction = "rtl" if _has_arabic(line) else "ltr"
        align = "right" if direction == "rtl" else "left"
        lines_html.append(
            f'<p dir="{direction}" style="text-align:{align}; margin:0 0 4px 0; '
            f'white-space:pre-wrap; font-family:\'Segoe UI\',Tahoma,Arial; font-size:11pt;">'
            f"{escaped}</p>"
        )
    if not lines_html:
        lines_html.append("<p>&nbsp;</p>")

    doc = QTextDocument()
    doc.setDefaultFont(QFont("Segoe UI", 11))
    doc.setHtml("<html><body>" + "".join(lines_html) + "</body></html>")
    qtextdoc_print(doc, writer)

    with _PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(str(out_pdf_path))
        count = len(pdf)
        pdf.close()
    return max(1, count)


class OfficeComSession:
    """
    Reusable background Microsoft Office COM automation session.
    Reuses one hidden instance of Word / PowerPoint / Excel across a batch for speed,
    then quits cleanly when closed.
    """

    def __init__(self) -> None:
        self._com_initialized = False
        self._word = None
        self._ppt = None
        self._excel = None

    def __enter__(self) -> "OfficeComSession":
        try:
            import pythoncom

            pythoncom.CoInitialize()
            self._com_initialized = True
        except Exception:
            pass
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def close(self) -> None:
        for app_attr in ("_word", "_ppt", "_excel"):
            app = getattr(self, app_attr, None)
            if app is not None:
                try:
                    app.Quit()
                except Exception:
                    pass
                setattr(self, app_attr, None)
        if self._com_initialized:
            try:
                import pythoncom

                pythoncom.CoUninitialize()
            except Exception:
                pass
            self._com_initialized = False

    def _get_word(self):
        if self._word is None:
            import win32com.client

            word = win32com.client.DispatchEx("Word.Application")
            word.Visible = False
            word.DisplayAlerts = 0
            self._word = word
        return self._word

    def _get_ppt(self):
        if self._ppt is None:
            import win32com.client

            ppt = win32com.client.DispatchEx("PowerPoint.Application")
            try:
                ppt.DisplayAlerts = 1  # ppAlertsNone
            except Exception:
                pass
            self._ppt = ppt
        return self._ppt

    def _get_excel(self):
        if self._excel is None:
            import win32com.client

            excel = win32com.client.DispatchEx("Excel.Application")
            excel.Visible = False
            excel.DisplayAlerts = False
            self._excel = excel
        return self._excel

    def convert_word_to_pdf(self, src_path: str, dst_pdf: str) -> None:
        abs_src = os.path.abspath(src_path)
        abs_dst = os.path.abspath(dst_pdf)
        try:
            word = self._get_word()
            doc = None
            try:
                # Positional args work across all Office 2010..2024/365 versions without DISP_E_PARAMNOTNAMED!
                doc = word.Documents.Open(abs_src, False, True, False)
                doc.ExportAsFixedFormat(abs_dst, 17)
                return
            finally:
                if doc is not None:
                    try:
                        doc.Close(0)
                    except Exception:
                        pass
        except Exception as word_err:
            if not _try_libreoffice_to_pdf(abs_src, abs_dst):
                raise word_err

    def convert_ppt_to_pdf(self, src_path: str, dst_pdf: str) -> None:
        abs_src = os.path.abspath(src_path)
        abs_dst = os.path.abspath(dst_pdf)
        try:
            ppt = self._get_ppt()
            pres = None
            try:
                pres = ppt.Presentations.Open(abs_src, True, False, False)
                pres.SaveAs(abs_dst, 32)
                return
            finally:
                if pres is not None:
                    try:
                        pres.Close()
                    except Exception:
                        pass
        except Exception as ppt_err:
            if not _try_libreoffice_to_pdf(abs_src, abs_dst):
                raise ppt_err

    def convert_excel_to_pdf(self, src_path: str, dst_pdf: str) -> None:
        abs_src = os.path.abspath(src_path)
        abs_dst = os.path.abspath(dst_pdf)
        try:
            excel = self._get_excel()
            wb = None
            try:
                wb = excel.Workbooks.Open(abs_src, 0, True)
                for sheet in wb.Worksheets:
                    try:
                        sheet.PageSetup.Zoom = False
                        sheet.PageSetup.FitToPagesWide = 1
                        sheet.PageSetup.FitToPagesTall = False
                    except Exception:
                        pass
                wb.ExportAsFixedFormat(0, abs_dst)
                return
            finally:
                if wb is not None:
                    try:
                        wb.Close(False)
                    except Exception:
                        pass
        except Exception as xl_err:
            if not _try_libreoffice_to_pdf(abs_src, abs_dst):
                raise xl_err


def _try_libreoffice_to_pdf(abs_src: str, abs_dst: str) -> bool:
    """Fallback conversion via LibreOffice if Microsoft Office is not installed on the target Windows PC."""
    candidates = [
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        shutil.which("soffice") or "",
    ]
    soffice = next((c for c in candidates if c and os.path.isfile(c)), None)
    if not soffice:
        return False
    out_dir = Path(abs_dst).parent
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    res = subprocess.run(
        [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), abs_src],
        capture_output=True,
        creationflags=flags,
        timeout=60,
    )
    expected = out_dir / (Path(abs_src).stem + ".pdf")
    if res.returncode == 0 and expected.exists():
        if str(expected.resolve()) != str(Path(abs_dst).resolve()):
            shutil.move(str(expected), abs_dst)
        return True
    return False


def ensure_item_prepared(
    item: PrintItem, office_session: Optional[OfficeComSession] = None
) -> None:
    """
    Prepare a PrintItem by counting its exact pages (and caching PDF conversion for
    Word, PowerPoint, Excel, and Text files so preview & printing are instantaneous).
    Updates item.page_count, item.cached_pdf_path, item.status, and item.error_message.
    """
    path = Path(item.working_path)
    if not path.exists():
        item.status = ItemStatus.ERROR
        item.error_message = "الملف غير موجود"
        return

    try:
        if item.category == FileCategory.PDF:
            with _PDFIUM_LOCK:
                pdf = pdfium.PdfDocument(str(path))
                item.page_count = len(pdf)
                pdf.close()
            item.cached_pdf_path = str(path)
            item.status = ItemStatus.READY
            item.error_message = ""
            return

        if item.category == FileCategory.IMAGE:
            with Image.open(path) as img:
                frames = getattr(img, "n_frames", 1)
                item.page_count = max(1, int(frames))
            item.status = ItemStatus.READY
            item.error_message = ""
            return

        if item.category == FileCategory.TEXT:
            if not item.cached_pdf_path or not os.path.exists(item.cached_pdf_path):
                out_pdf = SESSION_TEMP.new_cached_pdf_path(path.stem)
                item.page_count = convert_text_to_pdf(path, out_pdf)
                item.cached_pdf_path = str(out_pdf)
            item.status = ItemStatus.READY
            item.error_message = ""
            return

        if item.category in (
            FileCategory.WORD,
            FileCategory.POWERPOINT,
            FileCategory.EXCEL,
        ):
            if item.cached_pdf_path and os.path.exists(item.cached_pdf_path):
                with _PDFIUM_LOCK:
                    pdf = pdfium.PdfDocument(item.cached_pdf_path)
                    item.page_count = len(pdf)
                    pdf.close()
                item.status = ItemStatus.READY
                item.error_message = ""
                return

            item.status = ItemStatus.CONVERTING
            out_pdf = SESSION_TEMP.new_cached_pdf_path(path.stem)
            own_session = office_session is None
            sess = OfficeComSession() if own_session else office_session
            if own_session:
                sess.__enter__()
            try:
                if item.category == FileCategory.WORD:
                    sess.convert_word_to_pdf(str(path), str(out_pdf))
                elif item.category == FileCategory.POWERPOINT:
                    sess.convert_ppt_to_pdf(str(path), str(out_pdf))
                elif item.category == FileCategory.EXCEL:
                    sess.convert_excel_to_pdf(str(path), str(out_pdf))
            finally:
                if own_session:
                    sess.close()

            if not out_pdf.exists():
                raise RuntimeError("تعذر تحويل ملف Office إلى PDF للمعاينة والطباعة")

            with _PDFIUM_LOCK:
                pdf = pdfium.PdfDocument(str(out_pdf))
                item.page_count = len(pdf)
                pdf.close()
            item.cached_pdf_path = str(out_pdf)
            item.status = ItemStatus.READY
            item.error_message = ""
            return

        item.status = ItemStatus.ERROR
        item.error_message = "صيغة الملف غير مدعومة"
    except Exception as exc:
        item.status = ItemStatus.ERROR
        item.error_message = str(exc)[:180]


def render_pdf_page_pil(
    pdf_path: str | Path,
    page_index: int = 0,
    dpi: int = 300,
    grayscale: bool = False,
) -> Tuple[Image.Image, int]:
    """Thread-safe PDF page renderer returning (PIL.Image RGB, total_pages)."""
    with _PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(str(pdf_path))
        try:
            total = len(pdf)
            idx = max(0, min(page_index, max(0, total - 1)))
            page = pdf[idx]
            scale = max(0.5, dpi / 72.0)
            bitmap = page.render(scale=scale, rev_byteorder=False)
            pil_out = bitmap.to_pil().convert("RGB")
            page.close()
        finally:
            pdf.close()
    if grayscale:
        pil_out = ImageOps.grayscale(pil_out).convert("RGB")
    return pil_out, total


def render_item_page_pil(
    item: PrintItem,
    page_index: int,
    dpi: int = 150,
    grayscale: bool = False,
) -> Image.Image:
    """
    Render 0-based `page_index` of `item` into an RGB or L `PIL.Image` at the requested DPI.
    Works uniformly for PDF, Word, PowerPoint, Excel, Text (via cached_pdf_path), and Images.
    """
    if item.category == FileCategory.IMAGE:
        with Image.open(item.working_path) as raw_img:
            n_frames = getattr(raw_img, "n_frames", 1)
            idx = max(0, min(page_index, n_frames - 1))
            if n_frames > 1:
                raw_img.seek(idx)
            img = ImageOps.exif_transpose(raw_img)
            # Composite transparent PNG/WebP/ICO over pure white background for crisp printing
            if img.mode in ("RGBA", "LA") or (
                img.mode == "P" and "transparency" in img.info
            ):
                rgba = img.convert("RGBA")
                white_bg = Image.new("RGB", rgba.size, (255, 255, 255))
                white_bg.paste(rgba, mask=rgba.split()[3])
                pil_out = white_bg
            else:
                pil_out = img.convert("RGB")
    else:
        pdf_path = item.cached_pdf_path or (
            item.working_path if item.category == FileCategory.PDF else None
        )
        if not pdf_path or not os.path.exists(pdf_path):
            ensure_item_prepared(item)
            pdf_path = item.cached_pdf_path
        if not pdf_path or not os.path.exists(pdf_path):
            raise RuntimeError(f"تعذر تجهيز الملف للعرض: {item.display_name}")

        pil_out, _total = render_pdf_page_pil(
            pdf_path, page_index=page_index, dpi=dpi, grayscale=False
        )

    if grayscale:
        pil_out = ImageOps.grayscale(pil_out).convert("RGB")
    return pil_out


def pil_to_qimage(pil_img: Image.Image) -> QImage:
    """Convert an RGB PIL.Image safely into a detached QImage."""
    rgb = pil_img.convert("RGB")
    w, h = rgb.size
    data = rgb.tobytes("raw", "RGB")
    qimg = QImage(data, w, h, w * 3, QImage.Format.Format_RGB888)
    return qimg.copy()


class QueueScannerWorker(QThread):
    """Background worker that scans newly added files, converts Office docs, and counts pages."""

    item_updated = pyqtSignal(str)  # item.id
    progress_changed = pyqtSignal(int, int, str)  # done, total, current_name
    finished_all = pyqtSignal()

    def __init__(
        self, items: list[PrintItem], parent: Optional[QObject] = None
    ) -> None:
        super().__init__(parent)
        self.items = items
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        total = len(self.items)
        with OfficeComSession() as office_sess:
            for idx, item in enumerate(self.items, start=1):
                if self._cancelled:
                    break
                if item.status == ItemStatus.READY and item.page_count > 0:
                    self.progress_changed.emit(idx, total, item.display_name)
                    continue
                if item.category in (
                    FileCategory.WORD,
                    FileCategory.POWERPOINT,
                    FileCategory.EXCEL,
                ):
                    item.status = ItemStatus.CONVERTING
                    self.item_updated.emit(item.id)

                self.progress_changed.emit(idx, total, item.display_name)
                ensure_item_prepared(item, office_session=office_sess)
                self.item_updated.emit(item.id)
        self.finished_all.emit()
