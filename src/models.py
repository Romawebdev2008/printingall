from __future__ import annotations

import json
import math
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import List, Optional


class FileCategory(str, Enum):
    PDF = "pdf"
    WORD = "word"
    POWERPOINT = "powerpoint"
    EXCEL = "excel"
    IMAGE = "image"
    TEXT = "text"
    ARCHIVE = "archive"
    UNKNOWN = "unknown"


class ItemStatus(str, Enum):
    SCANNING = "scanning"
    READY = "ready"
    CONVERTING = "converting"
    PRINTING = "printing"
    DONE = "done"
    SKIPPED = "skipped"
    ERROR = "error"


STATUS_LABELS_AR = {
    ItemStatus.SCANNING: "جاري الفحص...",
    ItemStatus.READY: "جاهز للطباعة",
    ItemStatus.CONVERTING: "جاري التجهيز...",
    ItemStatus.PRINTING: "جاري الطباعة...",
    ItemStatus.DONE: "تمت الطباعة ✓",
    ItemStatus.SKIPPED: "تم التخطي",
    ItemStatus.ERROR: "خطأ",
}

CATEGORY_LABELS_AR = {
    FileCategory.PDF: "PDF",
    FileCategory.WORD: "Word",
    FileCategory.POWERPOINT: "PowerPoint",
    FileCategory.EXCEL: "Excel",
    FileCategory.IMAGE: "صورة",
    FileCategory.TEXT: "ملف نصي",
    FileCategory.ARCHIVE: "ملف مضغوط",
    FileCategory.UNKNOWN: "غير مدعوم",
}

EXTENSION_CATEGORY_MAP = {
    ".pdf": FileCategory.PDF,
    ".docx": FileCategory.WORD,
    ".doc": FileCategory.WORD,
    ".rtf": FileCategory.WORD,
    ".odt": FileCategory.WORD,
    ".pptx": FileCategory.POWERPOINT,
    ".ppt": FileCategory.POWERPOINT,
    ".ppsx": FileCategory.POWERPOINT,
    ".pps": FileCategory.POWERPOINT,
    ".xlsx": FileCategory.EXCEL,
    ".xls": FileCategory.EXCEL,
    ".csv": FileCategory.EXCEL,
    ".png": FileCategory.IMAGE,
    ".jpg": FileCategory.IMAGE,
    ".jpeg": FileCategory.IMAGE,
    ".bmp": FileCategory.IMAGE,
    ".webp": FileCategory.IMAGE,
    ".tif": FileCategory.IMAGE,
    ".tiff": FileCategory.IMAGE,
    ".gif": FileCategory.IMAGE,
    ".ico": FileCategory.IMAGE,
    ".txt": FileCategory.TEXT,
    ".md": FileCategory.TEXT,
    ".log": FileCategory.TEXT,
    ".zip": FileCategory.ARCHIVE,
    ".rar": FileCategory.ARCHIVE,
    ".7z": FileCategory.ARCHIVE,
    ".tar": FileCategory.ARCHIVE,
    ".gz": FileCategory.ARCHIVE,
}

PRINTABLE_CATEGORIES = {
    FileCategory.PDF,
    FileCategory.WORD,
    FileCategory.POWERPOINT,
    FileCategory.EXCEL,
    FileCategory.IMAGE,
    FileCategory.TEXT,
}


def detect_file_category(path: str | Path) -> FileCategory:
    ext = Path(path).suffix.lower()
    return EXTENSION_CATEGORY_MAP.get(ext, FileCategory.UNKNOWN)


def parse_page_range(
    range_text: str,
    total_pages: int,
    page_filter: str = "all",
    reverse_order: bool = False,
) -> List[int]:
    """
    Parse 1-based page range text like '' or '1-3, 5, 8-10' into 0-based page indices.
    Applies odd/even page_filter ('all' | 'odd' | 'even') and reverse_order.
    """
    if total_pages <= 0:
        return []

    cleaned = (range_text or "").strip()
    cleaned = (
        cleaned.replace("الكل", "")
        .replace("كل", "")
        .replace("،", ",")
        .replace("؛", ",")
        .replace(" إلى ", "-")
    )
    # Convert Eastern Arabic numerals (٠١٢٣٤٥٦٧٨٩) if user typed them
    arabic_digits = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
    cleaned = cleaned.translate(arabic_digits)

    if not cleaned:
        pages_1based = list(range(1, total_pages + 1))
    else:
        pages_1based = []
        seen = set()
        for part in cleaned.split(","):
            part = part.strip()
            if not part:
                continue
            m_range = re.match(r"^(\d+)\s*-\s*(\d+)$", part)
            m_open = re.match(r"^(\d+)\s*-\s*$", part)
            m_single = re.match(r"^(\d+)$", part)
            if m_range:
                start = max(1, int(m_range.group(1)))
                end = min(total_pages, int(m_range.group(2)))
                step = 1 if start <= end else -1
                seq = range(start, end + step, step)
            elif m_open:
                start = max(1, int(m_open.group(1)))
                seq = range(start, total_pages + 1)
            elif m_single:
                val = int(m_single.group(1))
                seq = [val] if 1 <= val <= total_pages else []
            else:
                continue
            for p in seq:
                if 1 <= p <= total_pages and p not in seen:
                    seen.add(p)
                    pages_1based.append(p)

    if page_filter == "odd":
        pages_1based = [p for p in pages_1based if p % 2 == 1]
    elif page_filter == "even":
        pages_1based = [p for p in pages_1based if p % 2 == 0]

    if reverse_order:
        pages_1based = list(reversed(pages_1based))

    return [p - 1 for p in pages_1based]


@dataclass
class PrintItem:
    original_path: str
    working_path: str
    display_name: str
    category: FileCategory
    source_archive: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    page_count: int = 0
    status: ItemStatus = ItemStatus.SCANNING
    error_message: str = ""
    enabled: bool = True
    copies_override: Optional[int] = None  # None = follow global copies
    page_range: str = ""  # "" = all pages
    printer_override: str = ""  # "" = auto (follows multi-printer selection)
    active_printer: str = ""  # runtime printer handling/completed this item
    cached_pdf_path: Optional[str] = None
    file_size_bytes: int = 0

    def effective_copies(self, global_copies: int) -> int:
        if self.copies_override is not None and self.copies_override >= 1:
            return self.copies_override
        return max(1, global_copies)

    def selected_page_indices(
        self, page_filter: str = "all", reverse_order: bool = False
    ) -> List[int]:
        if self.page_count <= 0:
            return []
        return parse_page_range(
            self.page_range,
            self.page_count,
            page_filter=page_filter,
            reverse_order=reverse_order,
        )


@dataclass
class PrintSettings:
    printer_name: str = ""
    selected_printers: List[str] = field(default_factory=list)
    multi_printer_mode: str = "distribute"  # distribute | broadcast
    copies: int = 1
    collate: bool = True
    duplex_mode: str = "simplex"  # simplex | long_edge | short_edge
    color_mode: str = "color"  # color | grayscale
    paper_size: str = "A4"  # A4 | A3 | A5 | Letter | Legal
    orientation: str = "auto"  # auto | portrait | landscape
    pages_per_sheet: int = 1  # 1 | 2 | 4
    page_filter: str = "all"  # all | odd | even
    reverse_order: bool = False
    scale_mode: str = "fit"  # fit | shrink_only | actual | fill
    margin_top_mm: float = 6.0
    margin_bottom_mm: float = 6.0
    margin_right_mm: float = 6.0
    margin_left_mm: float = 6.0
    margins_linked: bool = True
    show_margin_guides: bool = True
    merge_single_job: bool = False
    dpi: int = 300  # 150 | 300 | 600
    draw_nup_border: bool = False
    price_per_unit: float = 1.0  # legacy / active bw fallback
    price_bw: float = 1.0
    price_color: float = 3.0
    currency_label: str = "ج.م"
    price_by_sheet: bool = False  # False = per printed side/page, True = per physical sheet
    dark_mode: bool = True  # Default to sleek executive dark slate theme!
    always_on_top: bool = False

    def active_printers(self) -> List[str]:
        """Return deduplicated list of currently selected target printers."""
        cleaned: List[str] = []
        seen = set()
        for name in (self.selected_printers or []):
            n = str(name).strip()
            if n and n not in seen:
                seen.add(n)
                cleaned.append(n)
        if not cleaned and self.printer_name and self.printer_name.strip():
            cleaned.append(self.printer_name.strip())
        return cleaned

    def active_unit_price(self) -> float:
        if self.color_mode == "color":
            return max(0.0, self.price_color)
        return max(0.0, self.price_bw)

    def save(self, path: str | Path) -> None:
        try:
            Path(path).write_text(
                json.dumps(asdict(self), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    @classmethod
    def load(cls, path: str | Path) -> "PrintSettings":
        p = Path(path)
        if not p.exists():
            return cls()
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            valid_fields = {f for f in cls.__dataclass_fields__}
            filtered = {k: v for k, v in raw.items() if k in valid_fields}
            return cls(**filtered)
        except Exception:
            return cls()


def calculate_queue_totals(
    items: List[PrintItem], settings: PrintSettings
) -> dict:
    """Calculate selected files, total logical pages, physical sheets, and estimated cost."""
    selected_files = 0
    total_logical_pages = 0
    total_printed_sides = 0
    total_physical_sheets = 0

    nup = max(1, settings.pages_per_sheet)
    is_duplex = settings.duplex_mode in ("long_edge", "short_edge")
    active_printers = (
        settings.active_printers()
        if hasattr(settings, "active_printers")
        else ([settings.printer_name] if settings.printer_name else [])
    )
    printer_count = max(1, len(active_printers))
    is_broadcast = (
        getattr(settings, "multi_printer_mode", "distribute") == "broadcast"
        and printer_count > 1
    )

    for item in items:
        if not item.enabled or item.status == ItemStatus.ERROR:
            continue
        selected_files += 1
        if item.page_count <= 0:
            continue

        indices = item.selected_page_indices(
            page_filter=settings.page_filter,
            reverse_order=False,
        )
        num_pages = len(indices)
        copies = item.effective_copies(settings.copies)
        has_override = bool(getattr(item, "printer_override", ""))
        multiplier = printer_count if (is_broadcast and not has_override) else 1

        total_logical_pages += num_pages * copies * multiplier
        sides_per_copy = math.ceil(num_pages / nup) if num_pages > 0 else 0
        total_printed_sides += sides_per_copy * copies * multiplier

        if is_duplex:
            sheets_per_copy = math.ceil(sides_per_copy / 2)
        else:
            sheets_per_copy = sides_per_copy
        total_physical_sheets += sheets_per_copy * copies * multiplier

    billable_units = (
        total_physical_sheets if settings.price_by_sheet else total_printed_sides
    )
    unit_price = (
        settings.active_unit_price()
        if hasattr(settings, "active_unit_price")
        else max(0.0, settings.price_per_unit)
    )
    estimated_cost = billable_units * unit_price

    return {
        "selected_files": selected_files,
        "total_logical_pages": total_logical_pages,
        "total_printed_sides": total_printed_sides,
        "total_physical_sheets": total_physical_sheets,
        "estimated_cost": estimated_cost,
        "active_printers_count": printer_count,
        "is_broadcast": is_broadcast,
    }
