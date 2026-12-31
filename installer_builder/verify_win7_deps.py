"""
Pure-Python PE32/PE32+ import table auditor for Windows 7 SP1 / Windows 10 Lite / Zero-.NET verification.
Scans every .exe, .dll, and .pyd in a target folder (or a single EXE like PrintingAllPro_Setup.exe)
and fails if any binary imports forbidden Win10-only or .NET runtime DLLs.
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple

FORBIDDEN_IMPORTS = {
    "mscoree.dll",
    "api-ms-win-core-path-l1-1-0.dll",
    "dcomp.dll",
    "mfplat.dll",
    "bcryptprimitives.dll",
    "qt6core.dll",
    "qt6gui.dll",
    "qt6widgets.dll",
}

REQUIRED_BUNDLE_DLLS = [
    "vcruntime140.dll",
    "msvcp140.dll",
    "ucrtbase.dll",
]


def _rva_to_offset(rva: int, sections: List[Tuple[int, int, int, int]]) -> int:
    for va, v_size, raw_off, raw_size in sections:
        span = max(v_size, raw_size)
        if va <= rva < va + span:
            return raw_off + (rva - va)
    return -1


def parse_pe_imports(path: Path) -> List[str]:
    """Return lowercase list of DLL names imported by a PE32 or PE32+ binary."""
    data = path.read_bytes()
    if len(data) < 0x40 or data[:2] != b"MZ":
        return []
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_off + 24 > len(data) or data[pe_off : pe_off + 4] != b"PE\x00\x00":
        return []
    num_sections = struct.unpack_from("<H", data, pe_off + 6)[0]
    opt_size = struct.unpack_from("<H", data, pe_off + 20)[0]
    opt_off = pe_off + 24
    if opt_off + 2 > len(data):
        return []
    magic = struct.unpack_from("<H", data, opt_off)[0]
    if magic == 0x10B:  # PE32
        dd_off = opt_off + 96
    elif magic == 0x20B:  # PE32+
        dd_off = opt_off + 112
    else:
        return []
    if dd_off + 16 > len(data):
        return []
    import_rva, import_size = struct.unpack_from("<II", data, dd_off + 8)
    if import_rva == 0 or import_size == 0:
        return []

    sec_off = opt_off + opt_size
    sections: List[Tuple[int, int, int, int]] = []
    for i in range(num_sections):
        off = sec_off + i * 40
        if off + 40 > len(data):
            break
        v_size, va, raw_size, raw_off = struct.unpack_from("<IIII", data, off + 8)
        sections.append((va, v_size, raw_off, raw_size))

    imp_off = _rva_to_offset(import_rva, sections)
    if imp_off < 0:
        return []

    dlls: List[str] = []
    pos = imp_off
    while pos + 20 <= len(data):
        oft, ts, fwd, name_rva, ft = struct.unpack_from("<IIIII", data, pos)
        if oft == 0 and name_rva == 0 and ft == 0:
            break
        n_off = _rva_to_offset(name_rva, sections)
        if 0 <= n_off < len(data):
            end = data.find(b"\x00", n_off)
            if end > n_off:
                try:
                    dlls.append(data[n_off:end].decode("ascii", errors="ignore").lower())
                except Exception:
                    pass
        pos += 20
    return dlls


def audit_target(target_path: Path, check_bundle_dlls: bool = True) -> int:
    if not target_path.exists():
        print(f"[ERROR] Target does not exist: {target_path}")
        return 2

    if target_path.is_file():
        files = [target_path]
        is_dir = False
    else:
        files = [
            p
            for p in sorted(target_path.rglob("*"))
            if p.is_file() and p.suffix.lower() in (".exe", ".dll", ".pyd")
        ]
        is_dir = True

    violations: Dict[str, List[str]] = {}
    all_imports: Set[str] = set()
    for f in files:
        try:
            imps = parse_pe_imports(f)
        except Exception:
            continue
        for imp in imps:
            all_imports.add(imp)
            if imp in FORBIDDEN_IMPORTS:
                rel = str(f.relative_to(target_path)) if is_dir else f.name
                violations.setdefault(rel, []).append(imp)

    print(f"[AUDIT] Scanned {len(files)} PE binaries in: {target_path}")
    print(f"[AUDIT] Unique imported DLLs: {len(all_imports)}")

    failed = False
    if violations:
        failed = True
        print("[FAIL] Forbidden Win10-only / .NET / Qt6 imports detected:")
        for rel, bad in sorted(violations.items()):
            print(f"  - {rel}: {', '.join(sorted(set(bad)))}")
    else:
        print("[OK] ZERO forbidden Win10-only / .NET / Qt6 imports found.")

    if is_dir and check_bundle_dlls:
        root_lower = {p.name.lower() for p in target_path.iterdir() if p.is_file()}
        missing = [d for d in REQUIRED_BUNDLE_DLLS if d not in root_lower]
        crt_stubs = sorted(d for d in root_lower if d.startswith("api-ms-win-crt-"))
        print(f"[AUDIT] Bundled api-ms-win-crt-*.dll in root: {len(crt_stubs)}")
        if missing:
            failed = True
            print(f"[FAIL] Missing required runtime DLLs next to EXE: {', '.join(missing)}")
        if len(crt_stubs) < 12:
            failed = True
            print(f"[FAIL] Expected >= 12 api-ms-win-crt-*.dll stubs in root, found {len(crt_stubs)}")

    return 1 if failed else 0


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python verify_win7_deps.py <path-to-exe-or-dir> [--no-bundle-check]")
        return 2
    target = Path(sys.argv[1])
    check_bundle = "--no-bundle-check" not in sys.argv[2:]
    return audit_target(target, check_bundle_dlls=check_bundle)


if __name__ == "__main__":
    raise SystemExit(main())
