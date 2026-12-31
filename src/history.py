from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import List


@dataclass
class PrintHistoryEntry:
    timestamp: str
    printer_name: str
    job_type: str  # طباعة مباشرة | تصدير PDF موحد
    files_count: int
    total_pages: int
    physical_sheets: int
    color_mode: str  # color | grayscale
    duplex_mode: str
    estimated_cost: float
    currency: str = "ج.م"


class PrintHistoryStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.entries: List[PrintHistoryEntry] = self._load()

    def _load(self) -> List[PrintHistoryEntry]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            valid = {f for f in PrintHistoryEntry.__dataclass_fields__}
            return [
                PrintHistoryEntry(**{k: v for k, v in row.items() if k in valid})
                for row in raw
                if isinstance(row, dict)
            ]
        except Exception:
            return []

    def save(self) -> None:
        try:
            data = [asdict(e) for e in self.entries[:500]]
            self.path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def record_batch(
        self,
        printer_name: str,
        job_type: str,
        files_count: int,
        total_pages: int,
        physical_sheets: int,
        color_mode: str,
        duplex_mode: str,
        estimated_cost: float,
        currency: str = "ج.م",
    ) -> None:
        entry = PrintHistoryEntry(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M"),
            printer_name=printer_name or "PDF الموحّد",
            job_type=job_type,
            files_count=files_count,
            total_pages=total_pages,
            physical_sheets=physical_sheets,
            color_mode=color_mode,
            duplex_mode=duplex_mode,
            estimated_cost=round(estimated_cost, 2),
            currency=currency,
        )
        self.entries.insert(0, entry)
        self.save()

    def clear(self) -> None:
        self.entries.clear()
        self.save()

    def summary_stats(self) -> dict:
        today_prefix = datetime.now().strftime("%Y-%m-%d")
        today_jobs = sum(
            1 for e in self.entries if e.timestamp.startswith(today_prefix)
        )
        total_jobs = len(self.entries)
        total_files = sum(e.files_count for e in self.entries)
        total_pages = sum(e.total_pages for e in self.entries)
        total_sheets = sum(e.physical_sheets for e in self.entries)
        total_revenue = sum(e.estimated_cost for e in self.entries)
        return {
            "today_jobs": today_jobs,
            "total_jobs": total_jobs,
            "total_files": total_files,
            "total_pages": total_pages,
            "total_sheets": total_sheets,
            "total_revenue": total_revenue,
        }
