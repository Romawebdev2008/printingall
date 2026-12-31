"""
Build sealed SINGLE-FILE Windows executable (PrintingAllPro.exe) with ZERO `_internal` folder
and ZERO loose DLLs!
Automatically routes through `.venv_win7` (Python 3.8.10 + PyQt5) via ASCII NTFS junction
when inside a non-ASCII path, embedding ALL VC++ Runtime + UCRT + all 15 api-ms-win-crt-*.dll
+ pywin32 DLLs strictly INSIDE the single EXE so it runs immediately on Windows 7 SP1,
Windows 10 Lite, Windows 10, and Windows 11 with ZERO .NET requirement!
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parent.parent
BUILD_WORK = ROOT / "build_temp"
DIST_ROOT = ROOT / "dist_app"
RELEASE_DIR = ROOT / "البرنامج_الجاهز_للتثبيت"
APP_NAME = "PrintingAllPro"


def _select_build_python() -> Path:
    venv_py = ROOT / ".venv_win7" / "Scripts" / "python.exe"
    if venv_py.is_file() and os.environ.get("PRINTING_ALL_USE_SYSTEM_PY") != "1":
        try:
            str(venv_py).encode("ascii")
            return venv_py
        except UnicodeEncodeError:
            junc_dir = Path(os.environ.get("USERPROFILE", r"C:\Users\Public")) / "pa_venv_win7"
            junc_py = junc_dir / "Scripts" / "python.exe"
            if not junc_py.is_file():
                subprocess.run(
                    ["cmd.exe", "/c", "mklink", "/J", str(junc_dir), str(ROOT / ".venv_win7")],
                    check=True,
                )
            if junc_py.is_file():
                return junc_py
        return venv_py
    return Path(sys.executable).resolve()


def _detect_qt_api(py_exe: Path) -> str:
    res = subprocess.run(
        [
            str(py_exe),
            "-c",
            "import sys; sys.path.insert(0, r'" + str(ROOT) + "'); from src.qt_compat import QT_API; print(QT_API)",
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode == 0:
        return res.stdout.strip().lower() or "pyqt5"
    return "pyqt5"


def _find_runtime_dlls(py_exe: Path) -> List[Path]:
    """Collect VC++ Runtime DLLs, ucrtbase.dll, and ALL Windows downlevel api-ms-win-crt-*.dll stubs."""
    py_dir = py_exe.resolve().parent
    sys32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    downlevel = sys32 / "downlevel"

    dll_names = [
        "vcruntime140.dll",
        "vcruntime140_1.dll",
        "msvcp140.dll",
        "msvcp140_1.dll",
        "msvcp140_2.dll",
        "msvcp140_atomic_wait.dll",
        "msvcp140_codecvt_ids.dll",
        "concrt140.dll",
        "vcomp140.dll",
        "ucrtbase.dll",
    ]
    found: List[Path] = []
    seen = set()

    search_dirs = [py_dir, py_dir.parent, sys32]
    try:
        bp = subprocess.check_output(
            [str(py_exe), "-c", "import sys; print(sys.base_prefix)"],
            text=True,
        ).strip()
        if bp:
            search_dirs.insert(0, Path(bp))
    except Exception:
        pass

    msvc_redist_dirs: List[Path] = []
    ucrt_redist_dirs: List[Path] = []
    for pf_var in ("ProgramFiles", "ProgramFiles(x86)"):
        pf_val = os.environ.get(pf_var)
        if not pf_val:
            continue
        pf_path = Path(pf_val)
        vs_root = pf_path / "Microsoft Visual Studio"
        if vs_root.is_dir():
            for cand in sorted(
                vs_root.glob("*/*/VC/Redist/MSVC/*/x64/Microsoft.VC14*.CRT"),
                reverse=True,
            ):
                if cand.is_dir() and cand not in msvc_redist_dirs:
                    msvc_redist_dirs.append(cand)
        if pf_var == "ProgramFiles(x86)":
            kits_redist = pf_path / "Windows Kits" / "10" / "Redist"
            if kits_redist.is_dir():
                for cand in sorted(
                    kits_redist.glob("*/ucrt/DLLs/x64"),
                    reverse=True,
                ):
                    if cand.is_dir() and cand not in ucrt_redist_dirs:
                        ucrt_redist_dirs.append(cand)
                unversioned_ucrt = kits_redist / "ucrt" / "DLLs" / "x64"
                if unversioned_ucrt.is_dir() and unversioned_ucrt not in ucrt_redist_dirs:
                    ucrt_redist_dirs.append(unversioned_ucrt)

    search_dirs.extend(msvc_redist_dirs)
    search_dirs.extend(ucrt_redist_dirs)

    for dll in dll_names:
        for folder in search_dirs:
            cand = folder / dll
            if cand.is_file() and dll.lower() not in seen:
                seen.add(dll.lower())
                found.append(cand)
                break

    for dl_dir in [downlevel, *ucrt_redist_dirs]:
        if not dl_dir.is_dir():
            continue
        for pattern in ("api-ms-win-crt-*.dll", "api-ms-win-core-*.dll"):
            for cand in sorted(dl_dir.glob(pattern)):
                nm = cand.name.lower()
                if nm == "api-ms-win-core-path-l1-1-0.dll":
                    continue
                if cand.is_file() and nm not in seen:
                    seen.add(nm)
                    found.append(cand)

    return found


def _find_pywin32_dlls(py_exe: Path) -> List[Path]:
    """Locate pywintypesXX.dll and pythoncomXX.dll inside the build environment."""
    code = (
        "import pathlib, sysconfig;"
        "sp = pathlib.Path(sysconfig.get_paths()['purelib']) / 'pywin32_system32';"
        "print('\\n'.join(str(p) for p in sorted(sp.glob('*.dll'))) if sp.is_dir() else '')"
    )
    try:
        out = subprocess.check_output([str(py_exe), "-c", code], text=True).strip()
        return [Path(l.strip()) for l in out.splitlines() if l.strip() and Path(l.strip()).is_file()]
    except Exception:
        return []


def _audit_embedded_archive(py_exe: Path, exe_file: Path) -> None:
    """Verify embedded DLLs inside the sealed PyInstaller --onefile CArchive."""
    code = f"""
import sys
from PyInstaller.archive.readers import CArchiveReader
arch = CArchiveReader(r"{exe_file}")
names = [n.replace("\\\\", "/").split("/")[-1].lower() for n in arch.toc.keys()]
name_set = set(names)
required = ["vcruntime140.dll", "msvcp140.dll", "ucrtbase.dll"]
missing = [r for r in required if r not in name_set]
crt_stubs = sorted(n for n in name_set if n.startswith("api-ms-win-crt-"))
forbidden_sub = ["mscoree.dll", "mfplat.dll", "cv2", "api-ms-win-core-path-l1-1-0.dll", "qt6core.dll"]
bad = sorted(n for n in name_set if any(f in n for f in forbidden_sub))
print(f"[ARCHIVE] Total entries inside single EXE: {{len(names)}}")
print(f"[ARCHIVE] Embedded api-ms-win-crt-*.dll: {{len(crt_stubs)}}")
if missing:
    print("[FAIL] Missing embedded runtime DLLs:", missing)
    sys.exit(1)
if len(crt_stubs) < 12:
    print("[FAIL] Expected >= 12 embedded api-ms-win-crt-*.dll, found:", len(crt_stubs))
    sys.exit(1)
if bad:
    print("[FAIL] Forbidden embedded entries found:", bad)
    sys.exit(1)
print("[OK] Sealed single EXE archive verified 100% Win7 / Win10 Lite clean!")
"""
    res = subprocess.run([str(py_exe), "-c", code])
    if res.returncode != 0:
        raise SystemExit(res.returncode)


def main() -> None:
    py_exe = _select_build_python()
    qt_api = _detect_qt_api(py_exe)
    print(f"[INFO] Build Python: {py_exe}")
    print(f"[INFO] Bundled Qt API: {qt_api.upper()}")

    for d in (BUILD_WORK, DIST_ROOT):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)

    target_dir = DIST_ROOT / APP_NAME
    target_dir.mkdir(parents=True, exist_ok=True)

    ico_path = ROOT / "assets" / "app_icon.ico"
    assert ico_path.exists(), f"Missing icon: {ico_path}"

    excludes = [
        "tkinter",
        "unittest",
        "pytest",
        "playwright",
        "fastapi",
        "uvicorn",
        "starlette",
        "Flask",
        "Jinja2",
        "yt_dlp",
        "google",
        "PyAutoGUI",
        "matplotlib",
        "scipy",
        "pandas",
        "openpyxl",
        "docx",
        "pptx",
        "pdfplumber",
        "pdfminer",
        "PyPDF2",
        "cryptography",
        "cv2",
    ]
    if qt_api == "pyqt5":
        excludes.extend(["PyQt6", "PyQt6.QtCore", "PyQt6.QtGui", "PyQt6.QtWidgets"])
        hidden_qt = [
            "--hidden-import=PyQt5.QtSvg",
            "--hidden-import=PyQt5.QtPrintSupport",
            "--hidden-import=PyQt5.QtNetwork",
            "--hidden-import=PyQt5.sip",
        ]
    else:
        excludes.extend(["PyQt5", "PyQt5.QtCore", "PyQt5.QtGui", "PyQt5.QtWidgets"])
        hidden_qt = [
            "--hidden-import=PyQt6.QtSvg",
            "--hidden-import=PyQt6.QtPrintSupport",
            "--hidden-import=PyQt6.QtNetwork",
        ]

    cmd = [
        str(py_exe),
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--optimize=2",
        f"--name={APP_NAME}",
        f"--icon={ico_path}",
        f"--workpath={BUILD_WORK}",
        f"--distpath={target_dir}",
        f"--specpath={BUILD_WORK}",
        f"--add-data={ROOT / 'assets'};assets",
        "--collect-all=pypdfium2",
        "--collect-all=pypdfium2_raw",
        "--collect-data=certifi",
        *hidden_qt,
        "--hidden-import=win32com.client",
        "--hidden-import=pythoncom",
        "--hidden-import=pywintypes",
        "--hidden-import=win32print",
    ]

    runtime_dlls = _find_runtime_dlls(py_exe)
    pywin32_dlls = _find_pywin32_dlls(py_exe)
    seen_bins = set()
    for dll in runtime_dlls + pywin32_dlls:
        key = dll.name.lower()
        if key not in seen_bins:
            seen_bins.add(key)
            cmd.append(f"--add-binary={dll};.")
    print(
        f"[INFO] Embedding {len(runtime_dlls)} VC++/UCRT DLLs + {len(pywin32_dlls)} pywin32 DLLs INSIDE single EXE..."
    )

    for ex in excludes:
        cmd.append(f"--exclude-module={ex}")

    cmd.append(str(ROOT / "main.py"))

    print("[1/4] Running PyInstaller (--onefile sealed build — ZERO _internal folder!)...")
    res = subprocess.run(cmd, cwd=str(ROOT))
    if res.returncode != 0:
        raise SystemExit(res.returncode)

    exe_file = target_dir / f"{APP_NAME}.exe"
    assert exe_file.exists(), "PrintingAllPro.exe was not generated!"
    assert not (target_dir / "_internal").exists(), "Unexpected _internal folder found!"
    entries = [p.name for p in target_dir.iterdir()]
    assert entries == [f"{APP_NAME}.exe"], f"Expected ONLY single EXE, found: {entries}"

    print("[2/4] Auditing outer EXE PE imports (Win7 / Win10 Lite / Zero-.NET)...")
    audit_cmd = [
        str(py_exe),
        str(ROOT / "installer_builder" / "verify_win7_deps.py"),
        str(exe_file),
        "--no-bundle-check",
    ]
    if subprocess.run(audit_cmd).returncode != 0:
        raise SystemExit(1)

    print("[3/4] Auditing embedded DLL archive inside PrintingAllPro.exe...")
    _audit_embedded_archive(py_exe, exe_file)

    print("[4/4] Saving clean single-file Portable Edition (PrintingAllPro_Portable.exe)...")
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    # Remove legacy onedir portable folder/zip so release directory stays clean
    old_port_dir = RELEASE_DIR / "نسخة_محمولة_تشغيل_فوري"
    if old_port_dir.exists():
        shutil.rmtree(old_port_dir, ignore_errors=True)
    old_port_zip = RELEASE_DIR / "PrintingAllPro_Portable.zip"
    if old_port_zip.exists():
        old_port_zip.unlink()

    portable_exe = RELEASE_DIR / "PrintingAllPro_Portable.exe"
    shutil.copy2(exe_file, portable_exe)

    shutil.rmtree(BUILD_WORK, ignore_errors=True)
    print(f"\n[SUCCESS] Sealed single EXE ready: {exe_file} ({exe_file.stat().st_size / (1024*1024):.1f} MB)")
    print(f"[SUCCESS] Single-file Portable ready: {portable_exe} ({portable_exe.stat().st_size / (1024*1024):.1f} MB)")


if __name__ == "__main__":
    main()
