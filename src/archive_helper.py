from __future__ import annotations

import atexit
import os
import re
import shutil
import subprocess
import tempfile
import uuid
import zipfile
from pathlib import Path
from typing import List, Tuple

from .models import (
     PRINTABLE_CATEGORIES,
    FileCategory,
    PrintItem,
    detect_file_category,
)


class SessionTempManager:
    """Manages temporary extracted archives and converted PDFs for this session."""

    def __init__(self) -> None:
        self.base_dir = Path(
            tempfile.mkdtemp(prefix="PrintingAll_Session_")
        )
        self.archives_dir = self.base_dir / "archives"
        self.pdf_cache_dir = self.base_dir / "pdf_cache"
        self.archives_dir.mkdir(parents=True, exist_ok=True)
        self.pdf_cache_dir.mkdir(parents=True, exist_ok=True)
        atexit.register(self.cleanup)

    def new_archive_extract_dir(self, prefix: str = "arc_") -> Path:
        target = self.archives_dir / f"{prefix}{uuid.uuid4().hex[:8]}"
        target.mkdir(parents=True, exist_ok=True)
        return target

    def new_cached_pdf_path(self, stem: str = "doc") -> Path:
        safe_stem = re.sub(r"[^\w\u0600-\u06FF\- ]+", "_", stem)[:40].strip() or "doc"
        return self.pdf_cache_dir / f"{safe_stem}_{uuid.uuid4().hex[:8]}.pdf"

    def cleanup(self) -> None:
        try:
            if self.base_dir.exists():
                shutil.rmtree(self.base_dir, ignore_errors=True)
        except Exception:
            pass


SESSION_TEMP = SessionTempManager()


def natural_sort_key(text: str) -> list:
    """Sort strings containing numbers naturally (e.g., Lesson 2 before Lesson 10)."""
    return [
        int(tok) if tok.isdigit() else tok.lower()
        for tok in re.split(r"(\d+)", text)
    ]


def _decode_zip_filename(info: zipfile.ZipInfo) -> str:
    """Fix Arabic / non-ASCII filenames inside legacy Windows ZIP archives."""
    if info.flag_bits & 0x800:
        # UTF-8 flag is already set
        return info.filename
    try:
        raw = info.filename.encode("cp437")
    except UnicodeEncodeError:
        return info.filename

    for enc in ("utf-8", "cp1256", "cp720", "cp864"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return info.filename


def _extract_zip_safely(archive_path: Path, dest_dir: Path) -> bool:
    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            for info in zf.infolist():
                decoded_name = _decode_zip_filename(info)
                # Prevent path traversal
                rel_parts = [
                    p
                    for p in Path(decoded_name).parts
                    if p not in ("", ".", "..", "/", "\\") and ":" not in p
                ]
                if not rel_parts:
                    continue
                out_path = dest_dir.joinpath(*rel_parts)
                if info.is_dir() or decoded_name.endswith(("/", "\\")):
                    out_path.mkdir(parents=True, exist_ok=True)
                else:
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info, "r") as src, open(out_path, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        return True
    except Exception:
        return False


def _find_tool(candidates: List[str]) -> str | None:
    for c in candidates:
        if os.path.isfile(c):
            return c
        found = shutil.which(c)
        if found:
            return found
    return None


def extract_archive(archive_path: Path) -> Tuple[Path | None, str]:
    """
    Extract .zip, .rar, .7z, .tar, .gz archive into a session temporary folder.
    Returns (extracted_folder_or_None, error_message).
    """
    dest = SESSION_TEMP.new_archive_extract_dir()
    ext = archive_path.suffix.lower()
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

    if ext == ".zip":
        if _extract_zip_safely(archive_path, dest):
            return dest, ""

    if ext == ".rar":
        unrar = _find_tool(
            [
                r"C:\Program Files\WinRAR\UnRAR.exe",
                r"C:\Program Files (x86)\WinRAR\UnRAR.exe",
                "UnRAR.exe",
            ]
        )
        if unrar:
            res = subprocess.run(
                [unrar, "x", "-y", "-idq", str(archive_path), str(dest) + "\\"],
                capture_output=True,
                creationflags=creation_flags,
            )
            if res.returncode == 0:
                return dest, ""

    seven_zip = _find_tool(
        [
            r"C:\Program Files\7-Zip\7z.exe",
            r"C:\Program Files (x86)\7-Zip\7z.exe",
            "7z.exe",
        ]
    )
    if seven_zip:
        res = subprocess.run(
            [seven_zip, "x", "-y", f"-o{dest}", str(archive_path)],
            capture_output=True,
            creationflags=creation_flags,
        )
        if res.returncode == 0:
            return dest, ""

    # Fallback to Windows built-in bsdtar (supports .zip, .tar, .gz, .7z, and many .rar archives)
    tar_exe = _find_tool([r"C:\Windows\System32\tar.exe", "tar.exe"])
    if tar_exe:
        res = subprocess.run(
            [tar_exe, "-xf", str(archive_path), "-C", str(dest)],
            capture_output=True,
            creationflags=creation_flags,
        )
        if res.returncode == 0:
            return dest, ""

    return None, f"تعذر فك ضغط الملف: {archive_path.name}"


def expand_input_paths(
    raw_paths: List[str | Path],
    max_archive_depth: int = 2,
) -> Tuple[List[PrintItem], List[str]]:
    """
    Expand files, directories, and compressed archives into ordered PrintItem objects.
    Returns (items, warnings).
    """
    items: List[PrintItem] = []
    warnings: List[str] = []

    def _collect_from_path(
        p: Path,
        source_archive: str = "",
        depth: int = 0,
    ) -> None:
        if not p.exists():
            return
        # Skip temporary Office lock files like ~$Document.docx
        if p.name.startswith("~$") or p.name.startswith("."):
            return

        if p.is_dir():
            children = sorted(
                p.iterdir(), key=lambda c: (not c.is_file(), natural_sort_key(c.name))
            )
            for child in children:
                _collect_from_path(child, source_archive=source_archive, depth=depth)
            return

        cat = detect_file_category(p)
        if cat == FileCategory.ARCHIVE and depth < max_archive_depth:
            extracted_dir, err = extract_archive(p)
            if extracted_dir is None:
                warnings.append(err)
                return
            arc_label = (
                f"{source_archive} / {p.name}" if source_archive else p.name
            )
            _collect_from_path(
                extracted_dir, source_archive=arc_label, depth=depth + 1
            )
            return

        if cat in PRINTABLE_CATEGORIES:
            try:
                size = p.stat().st_size
            except OSError:
                size = 0
            items.append(
                PrintItem(
                    original_path=str(p),
                    working_path=str(p),
                    display_name=p.name,
                    category=cat,
                    source_archive=source_archive,
                    file_size_bytes=size,
                )
            )
        elif not source_archive:
            # Only warn if the user explicitly picked an unsupported file (not random metadata inside a folder/zip)
            warnings.append(f"نوع الملف غير مدعوم للطباعة: {p.name}")

    cleaned_inputs = [Path(str(rp).strip('"')) for rp in raw_paths if str(rp).strip()]
    for inp in cleaned_inputs:
        _collect_from_path(inp)

    return items, warnings
