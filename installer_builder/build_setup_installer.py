"""
Compile native Win32 NSIS Installer (PrintingAllPro_Setup.exe) — 100% ZERO .NET Framework!
Works immediately on Windows 7 SP1, Windows 10 Lite, Windows 10, and Windows 11.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
BUILDER_DIR = Path(__file__).resolve().parent
APP_DIST = ROOT / "dist_app" / "PrintingAllPro"
RELEASE_DIR = ROOT / "البرنامج_الجاهز_للتثبيت"
NSI_SCRIPT = BUILDER_DIR / "installer.nsi"
SETUP_EXE = RELEASE_DIR / "PrintingAllPro_Setup.exe"


def _find_makensis() -> Optional[Path]:
    local_root = ROOT / "build_tools" / "nsis"
    if local_root.is_dir():
        for cand in sorted(local_root.rglob("makensis.exe")):
            if cand.is_file():
                return cand
    which = shutil.which("makensis")
    if which:
        return Path(which)
    candidates = [
        Path(r"C:\Program Files (x86)\NSIS\makensis.exe"),
        Path(r"C:\Program Files\NSIS\makensis.exe"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    return None


def main() -> None:
    makensis = _find_makensis()
    if not makensis:
        print("[ERROR] makensis.exe (NSIS) not found! Install NSIS 3.x first.")
        raise SystemExit(1)
    assert (APP_DIST / "PrintingAllPro.exe").exists(), "Run build_exe.py first!"
    assert NSI_SCRIPT.exists(), f"Missing NSIS script: {NSI_SCRIPT}"

    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    out_setup = SETUP_EXE
    if SETUP_EXE.exists():
        try:
            SETUP_EXE.unlink()
        except PermissionError:
            out_setup = RELEASE_DIR / "PrintingAllPro_Setup_NoInternal.exe"
            if out_setup.exists():
                try:
                    out_setup.unlink()
                except PermissionError:
                    pass
            print(
                f"[WARN] {SETUP_EXE.name} is currently open/locked by another process. "
                f"Writing fresh sealed installer to: {out_setup.name}"
            )

    stage_setup = APP_DIST.parent / out_setup.name
    if stage_setup.exists():
        stage_setup.unlink()

    print(f"[1/2] Compiling native Win32 NSIS installer using: {makensis}")
    res = subprocess.run(
        [
            str(makensis),
            "/INPUTCHARSET",
            "UTF8",
            f"/DOUT_SETUP={stage_setup}",
            str(NSI_SCRIPT),
        ],
        cwd=str(BUILDER_DIR),
    )
    if res.returncode != 0:
        raise SystemExit(res.returncode)
    assert stage_setup.exists(), f"{out_setup.name} was not generated at staging path!"
    shutil.move(str(stage_setup), str(out_setup))
    assert out_setup.exists(), f"{out_setup.name} was not generated!"

    print(f"[2/2] Auditing {out_setup.name} to confirm ZERO .NET (mscoree.dll) dependency...")
    audit_cmd = [
        sys.executable,
        str(BUILDER_DIR / "verify_win7_deps.py"),
        str(out_setup),
        "--no-bundle-check",
    ]
    audit_res = subprocess.run(audit_cmd)
    if audit_res.returncode != 0:
        raise SystemExit(audit_res.returncode)

    size_mb = out_setup.stat().st_size / (1024 * 1024)
    print(f"\n[SUCCESS] Native Win32 Universal Installer ready: {out_setup} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
