from __future__ import annotations

import os
import shutil
import subprocess
import sys
import winreg
from pathlib import Path
from typing import Tuple

from PIL import Image, ImageDraw


def is_frozen_exe() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_bundle_root() -> Path:
    """
    Directory containing read-only bundled assets (assets/fonts, assets/app_icon.ico).
    Works both from Python source and inside a PyInstaller frozen .exe.
    """
    if is_frozen_exe():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass and Path(meipass).exists():
            if (Path(meipass) / "assets").exists():
                return Path(meipass)
        exe_dir = Path(sys.executable).resolve().parent
        if (exe_dir / "assets").exists():
            return exe_dir
        if (exe_dir / "_internal" / "assets").exists():
            return exe_dir / "_internal"
        return exe_dir
    return Path(__file__).resolve().parent.parent


def get_project_root() -> Path:
    """Compatibility alias returning the bundle root for read-only assets."""
    return get_bundle_root()


def get_user_data_dir() -> Path:
    """
    Writable per-user data directory (%LOCALAPPDATA%\\PrintingAllPro when installed as .exe).
    Guarantees read/write permissions across Windows 8/10/11 without Administrator UAC
    and preserves login/settings across app updates!
    """
    if is_frozen_exe():
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
        data_dir = Path(base) / "PrintingAllPro"
        data_dir.mkdir(parents=True, exist_ok=True)
        return data_dir
    return Path(__file__).resolve().parent.parent


def ensure_app_icon() -> Path:
    """Locate bundled app_icon.ico (or generate into writable data folder if missing)."""
    bundled_ico = get_bundle_root() / "assets" / "app_icon.ico"
    bundled_png = get_bundle_root() / "assets" / "app_icon.png"
    if bundled_ico.exists() and bundled_png.exists():
        return bundled_ico

    assets_dir = get_user_data_dir() / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    ico_path = assets_dir / "app_icon.ico"
    png_path = assets_dir / "app_icon.png"

    if ico_path.exists() and png_path.exists():
        return ico_path

    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle(
        [12, 12, 244, 244],
        radius=54,
        fill=(37, 99, 235, 255),
        outline=(29, 78, 216, 255),
        width=4,
    )
    draw.rounded_rectangle([78, 36, 190, 108], radius=10, fill=(191, 219, 254, 255))
    draw.rounded_rectangle([66, 46, 178, 118], radius=10, fill=(255, 255, 255, 255))
    draw.rounded_rectangle([40, 98, 216, 178], radius=20, fill=(15, 23, 42, 255))
    draw.ellipse([182, 116, 198, 132], fill=(16, 185, 129, 255))
    draw.rounded_rectangle([68, 150, 188, 220], radius=10, fill=(255, 255, 255, 255))
    for y_off, x_end in ((168, 168), (184, 156), (200, 140)):
        draw.rounded_rectangle(
            [86, y_off, x_end, y_off + 7],
            radius=3,
            fill=(37, 99, 235, 255),
        )

    img.save(png_path, format="PNG")
    img.save(
        ico_path,
        format="ICO",
        sizes=[(256, 256), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    return ico_path


def get_pythonw_executable() -> str:
    exe = Path(sys.executable)
    if is_frozen_exe():
        return str(exe)
    pythonw = exe.with_name("pythonw.exe")
    if pythonw.exists():
        return str(pythonw)
    return str(exe)


def _get_launch_target_and_args() -> Tuple[str, str, str]:
    """Return (target_exe, base_arguments, working_dir) for both frozen EXE and Python source."""
    if is_frozen_exe():
        exe_path = str(Path(sys.executable).resolve())
        return exe_path, "", str(Path(exe_path).parent)

    ensure_app_icon()
    pythonw = get_pythonw_executable()
    main_py = Path(__file__).resolve().parent.parent / "main.py"
    return pythonw, f'"{main_py}"', str(main_py.parent)


def _get_sendto_shortcut_path() -> Path:
    appdata = os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))
    return (
        Path(appdata)
        / "Microsoft"
        / "Windows"
        / "SendTo"
        / "Printing All - طباعة مجمعة.lnk"
    )


def is_context_menu_installed() -> bool:
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Classes\*\shell\PrintingAll",
        ):
            return True
    except OSError:
        return _get_sendto_shortcut_path().exists()


def install_windows_integration() -> Tuple[bool, str]:
    """
    Register 'Printing All Pro' across ALL Windows versions (Win 8.1, Win 10, Win 11):
      - Files & Folders Right-Click menu with MultiSelectModel='Player' (supports 100+ selected files!)
      - Windows 'Send To' menu
    Works under HKCU without requiring Administrator privileges.
    """
    try:
        ico_path = ensure_app_icon()
        target_exe, base_args, work_dir = _get_launch_target_and_args()
        if base_args:
            cmd_str = f'"{target_exe}" {base_args} "%1"'
        else:
            cmd_str = f'"{target_exe}" "%1"'

        icon_ref = f"{target_exe},0" if is_frozen_exe() else str(ico_path)

        reg_targets = [
            (
                r"Software\Classes\*\shell\PrintingAll",
                "طباعة عبر Printing All Pro",
            ),
            (
                r"Software\Classes\Directory\shell\PrintingAll",
                "إضافة المجلد إلى Printing All Pro",
            ),
        ]

        for reg_path, label in reg_targets:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, reg_path) as key:
                winreg.SetValueEx(key, "", 0, winreg.REG_SZ, label)
                winreg.SetValueEx(key, "Icon", 0, winreg.REG_SZ, icon_ref)
                # MultiSelectModel=Player bypasses Windows' 15-file context-menu hiding limit!
                winreg.SetValueEx(key, "MultiSelectModel", 0, winreg.REG_SZ, "Player")
            with winreg.CreateKey(
                winreg.HKEY_CURRENT_USER, reg_path + r"\command"
            ) as cmd_key:
                winreg.SetValueEx(cmd_key, "", 0, winreg.REG_SZ, cmd_str)

        _create_shortcut(
            shortcut_path=_get_sendto_shortcut_path(),
            target_exe=target_exe,
            arguments=base_args,
            working_dir=work_dir,
            icon_path=target_exe if is_frozen_exe() else str(ico_path),
            description="إرسال الملفات للطباعة المجمّعة في Printing All Pro",
        )
        return (
            True,
            "تم تفعيل البرنامج في قائمة كليك يمين الويندوز وقائمة (إرسال إلى / Send To) بنجاح!",
        )
    except Exception as exc:
        return False, f"تعذر تفعيل الدمج في الويندوز: {exc}"


def uninstall_windows_integration() -> Tuple[bool, str]:
    """Remove Windows right-click registry entries and SendTo shortcut."""
    try:
        for base in (
            r"Software\Classes\*\shell\PrintingAll",
            r"Software\Classes\Directory\shell\PrintingAll",
        ):
            for sub in (base + r"\command", base):
                try:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
                except OSError:
                    pass

        sendto_lnk = _get_sendto_shortcut_path()
        if sendto_lnk.exists():
            sendto_lnk.unlink(missing_ok=True)

        return True, "تم إلغاء دمج البرنامج من قائمة كليك يمين الويندوز."
    except Exception as exc:
        return False, f"تعذر إزالة الدمج: {exc}"


def create_desktop_shortcut() -> Tuple[bool, str]:
    try:
        ico_path = ensure_app_icon()
        target_exe, base_args, work_dir = _get_launch_target_and_args()

        import win32com.client

        shell = win32com.client.Dispatch("WScript.Shell")
        desktop_dir = Path(shell.SpecialFolders("Desktop"))
        lnk_path = desktop_dir / "Printing All Pro - طباعة الكل.lnk"

        _create_shortcut(
            shortcut_path=lnk_path,
            target_exe=target_exe,
            arguments=base_args,
            working_dir=work_dir,
            icon_path=target_exe if is_frozen_exe() else str(ico_path),
            description="تشغيل برنامج الطباعة المجمّعة Printing All Pro",
        )
        return True, f"تم إنشاء الاختصار على سطح المكتب بنجاح:\n{lnk_path.name}"
    except Exception as exc:
        return False, f"تعذر إنشاء اختصار سطح المكتب: {exc}"


def _create_shortcut(
    shortcut_path: Path,
    target_exe: str,
    arguments: str,
    working_dir: str,
    icon_path: str,
    description: str,
) -> None:
    import win32com.client

    shortcut_path.parent.mkdir(parents=True, exist_ok=True)
    shell = win32com.client.Dispatch("WScript.Shell")
    shortcut = shell.CreateShortCut(str(shortcut_path))
    shortcut.Targetpath = target_exe
    shortcut.Arguments = arguments
    shortcut.WorkingDirectory = working_dir
    shortcut.IconLocation = icon_path
    shortcut.Description = description
    shortcut.save()


def open_printer_properties(printer_name: str) -> None:
    """Open native Windows Printer Printing Preferences dialog for the selected printer."""
    if not printer_name:
        return
    try:
        subprocess.Popen(
            [
                "rundll32.exe",
                "printui.dll,PrintUIEntry",
                "/e",
                "/n",
                printer_name,
            ]
        )
    except Exception:
        pass
