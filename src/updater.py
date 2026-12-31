from __future__ import annotations

import hashlib
import html
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Tuple
from urllib.parse import unquote, urlparse

import requests

from . import __version__
from .licensing import LicenseManager
from .windows_integration import get_user_data_dir, is_frozen_exe


def normalize_version_str(version: str) -> str:
    return (version or "").strip().lstrip("vV")


def parse_version(version_str: str) -> Tuple[int, ...]:
    cleaned = normalize_version_str(version_str)
    if not cleaned:
        return (0,)
    nums = [int(m) for m in re.findall(r"\d+", cleaned)]
    return tuple(nums) if nums else (0,)


def is_newer_version(remote_ver: str, local_ver: str) -> bool:
    rp = list(parse_version(remote_ver))
    lp = list(parse_version(local_ver))
    max_len = max(len(rp), len(lp))
    rp.extend([0] * (max_len - len(rp)))
    lp.extend([0] * (max_len - len(lp)))
    return tuple(rp) > tuple(lp)


def normalize_download_url(url: str) -> str:
    trimmed = (url or "").strip()
    if not trimmed:
        return ""
    m = re.match(r"^https?://drive\.google\.com/file/d/([A-Za-z0-9_-]+)", trimmed, re.I)
    if m:
        return f"https://drive.usercontent.google.com/download?id={m.group(1)}&export=download&confirm=t"
    m = re.match(r"^https?://drive\.google\.com/(?:open|uc)\?.*?\bid=([A-Za-z0-9_-]+)", trimmed, re.I)
    if m:
        return f"https://drive.usercontent.google.com/download?id={m.group(1)}&export=download&confirm=t"
    if re.match(r"^https?://(?:www\.)?dropbox\.com/", trimmed, re.I):
        trimmed = re.sub(r"([?&])dl=0(&|$)", r"\1dl=1\2", trimmed, flags=re.I)
    return trimmed


@dataclass
class ReleaseInfo:
    id: int = 0
    version: str = ""
    title: str = ""
    release_notes: str = ""
    download_url: str = ""
    direct_url: str = ""
    file_size_bytes: int = 0
    sha256: str = ""
    is_mandatory: bool = False
    is_active: bool = True
    min_supported_version: str = ""
    downloads_count: int = 0
    published_at: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> "ReleaseInfo":
        return cls(
            id=int(data.get("id") or 0),
            version=normalize_version_str(str(data.get("version") or "")),
            title=str(data.get("title") or ""),
            release_notes=str(data.get("release_notes") or ""),
            download_url=str(data.get("download_url") or ""),
            direct_url=str(data.get("direct_url") or data.get("download_url") or ""),
            file_size_bytes=int(data.get("file_size_bytes") or 0),
            sha256=str(data.get("sha256") or "").strip().lower(),
            is_mandatory=bool(data.get("is_mandatory")),
            is_active=bool(data.get("is_active", True)),
            min_supported_version=normalize_version_str(
                str(data.get("min_supported_version") or "")
            ),
            downloads_count=int(data.get("downloads_count") or 0),
            published_at=str(data.get("published_at") or ""),
        )


@dataclass
class UpdateCheckResult:
    ok: bool = False
    current_version: str = __version__
    update_available: bool = False
    force_update: bool = False
    release: Optional[ReleaseInfo] = None
    error_message: str = ""


def _filename_from_response(resp: requests.Response, url: str, version: str) -> str:
    cd = resp.headers.get("Content-Disposition", "")
    m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', cd, re.I)
    if m:
        candidate = unquote(m.group(1)).strip()
        if candidate:
            return re.sub(r'[^A-Za-z0-9._-]', '_', Path(candidate).name)
    parsed_path = unquote(urlparse(url).path or "")
    name = Path(parsed_path).name
    if name and Path(name).suffix.lower() in {".exe", ".zip", ".msi"}:
        return re.sub(r'[^A-Za-z0-9._-]', '_', name)
    return f"PrintingAllPro_Update_v{normalize_version_str(version) or 'latest'}.exe"


def _extract_gdrive_confirm_params(html_text: str) -> Optional[Tuple[str, dict]]:
    action_m = re.search(r'<form[^>]*id="download-form"[^>]*action="([^"]+)"', html_text, re.I)
    if not action_m:
        action_m = re.search(r'<form[^>]*action="(https://drive\.usercontent\.google\.com/download[^"]*)"', html_text, re.I)
    if not action_m:
        return None
    action_url = html.unescape(action_m.group(1))
    params: dict = {}
    for inp in re.findall(r'<input[^>]*type="hidden"[^>]*>', html_text, re.I):
        nm = re.search(r'name="([^"]+)"', inp, re.I)
        vl = re.search(r'value="([^"]*)"', inp, re.I)
        if nm:
            params[html.unescape(nm.group(1))] = html.unescape(vl.group(1)) if vl else ""
    return action_url, params


class UpdateManager:
    """Checks, downloads, verifies, and applies updates from the PHP subscription server."""

    def __init__(self, license_mgr: LicenseManager) -> None:
        self.license_mgr = license_mgr

    def check_for_updates(self, timeout: float = 12.0) -> UpdateCheckResult:
        try:
            resp = self.license_mgr._api_request(
                "GET",
                "updates/latest",
                extra_params={"current_version": __version__},
                timeout=timeout,
            )
            if resp.status_code != 200:
                return UpdateCheckResult(
                    ok=False,
                    current_version=__version__,
                    error_message=f"تعذر التحقق من التحديثات (HTTP {resp.status_code}).",
                )
            body = LicenseManager._decode_json_response(resp)
            if not body.get("ok"):
                return UpdateCheckResult(
                    ok=False,
                    current_version=__version__,
                    error_message=str(body.get("detail") or body.get("message") or "فشل فحص التحديثات."),
                )
            rel_raw = body.get("latest_release")
            rel = ReleaseInfo.from_dict(rel_raw) if isinstance(rel_raw, dict) else None
            avail = bool(body.get("update_available")) and rel is not None
            force = bool(body.get("force_update")) and avail
            return UpdateCheckResult(
                ok=True,
                current_version=normalize_version_str(str(body.get("current_version") or __version__)),
                update_available=avail,
                force_update=force,
                release=rel,
            )
        except requests.RequestException:
            return UpdateCheckResult(
                ok=False,
                current_version=__version__,
                error_message="تعذر الاتصال بخادم التحديثات. تحقق من الإنترنت وحاول مجدداً.",
            )
        except Exception as exc:
            return UpdateCheckResult(
                ok=False,
                current_version=__version__,
                error_message=f"خطأ أثناء قراءة بيانات التحديث: {exc}",
            )

    def download_update(
        self,
        release: ReleaseInfo,
        on_progress: Optional[Callable[[int, int, float], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
        timeout: float = 45.0,
    ) -> Tuple[bool, Optional[Path], str]:
        target_url = normalize_download_url(release.download_url or release.direct_url)
        if not target_url:
            return False, None, "لا يوجد رابط تحميل متاح لهذا الإصدار."

        updates_dir = get_user_data_dir() / "updates"
        updates_dir.mkdir(parents=True, exist_ok=True)
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "*/*",
            "Cache-Control": "no-cache",
        }

        last_err = ""
        for use_env_proxy in (False, True):
            if cancel_check and cancel_check():
                return False, None, "تم إلغاء تحميل التحديث."
            sess = requests.Session()
            sess.trust_env = use_env_proxy
            part_path: Optional[Path] = None
            try:
                resp = sess.get(
                    target_url,
                    headers=headers,
                    stream=True,
                    allow_redirects=True,
                    timeout=timeout,
                )
                # Auto-handle Google Drive large-file confirmation page
                ctype = resp.headers.get("Content-Type", "").lower()
                if "text/html" in ctype and "google.com" in resp.url.lower():
                    html_body = resp.content.decode("utf-8", errors="ignore")
                    form_info = _extract_gdrive_confirm_params(html_body)
                    resp.close()
                    if form_info is not None:
                        action_url, g_params = form_info
                        resp = sess.get(
                            action_url,
                            params=g_params,
                            headers=headers,
                            stream=True,
                            allow_redirects=True,
                            timeout=timeout,
                        )
                        ctype = resp.headers.get("Content-Type", "").lower()
                    else:
                        return False, None, "تعذر تجاوز صفحة تأكيد التحميل من Google Drive — جرّب التحميل عبر المتصفح."

                if resp.status_code != 200:
                    resp.close()
                    last_err = f"فشل تحميل التحديث من الخادم (HTTP {resp.status_code})."
                    continue

                if "text/html" in ctype:
                    resp.close()
                    return (
                        False,
                        None,
                        "أرجع الرابط صفحة ويب بدلاً من ملف التحديث. استخدم زر (تحميل عبر المتصفح) أو تحقق من الرابط.",
                    )

                final_name = _filename_from_response(resp, resp.url, release.version)
                final_path = updates_dir / final_name
                part_path = updates_dir / (final_name + ".part")

                total_bytes = int(resp.headers.get("Content-Length") or release.file_size_bytes or 0)
                downloaded = 0
                hasher = hashlib.sha256()
                start_t = time.monotonic()
                last_emit_t = 0.0

                with open(part_path, "wb") as fh:
                    for chunk in resp.iter_content(chunk_size=65536):
                        if cancel_check and cancel_check():
                            resp.close()
                            fh.close()
                            part_path.unlink(missing_ok=True)
                            return False, None, "تم إلغاء تحميل التحديث."
                        if not chunk:
                            continue
                        fh.write(chunk)
                        hasher.update(chunk)
                        downloaded += len(chunk)
                        now_t = time.monotonic()
                        if on_progress and (now_t - last_emit_t >= 0.08 or downloaded == total_bytes):
                            elapsed = max(0.05, now_t - start_t)
                            on_progress(downloaded, total_bytes, downloaded / elapsed)
                            last_emit_t = now_t

                resp.close()

                # Validate binary magic bytes so HTML error pages are never executed
                ext = final_path.suffix.lower()
                with open(part_path, "rb") as fh:
                    magic = fh.read(4)
                if ext == ".exe" and not magic.startswith(b"MZ"):
                    part_path.unlink(missing_ok=True)
                    return False, None, "الملف الذي تم تحميله ليس ملف تثبيت Windows صالح (.exe)."
                if ext == ".zip" and not magic.startswith(b"PK"):
                    part_path.unlink(missing_ok=True)
                    return False, None, "الملف الذي تم تحميله ليس أرشيف ZIP صالحاً."

                # Verify SHA-256 fingerprint when provided by server
                digest = hasher.hexdigest().lower()
                if release.sha256 and digest != release.sha256.lower():
                    part_path.unlink(missing_ok=True)
                    return (
                        False,
                        None,
                        "فشل التحقق الأمني من بصمة الملف (SHA-256 غير مطابق). تم حذف الملف لحمايتك.",
                    )

                if final_path.exists():
                    try:
                        final_path.unlink()
                    except OSError:
                        pass
                part_path.replace(final_path)
                if on_progress:
                    elapsed = max(0.05, time.monotonic() - start_t)
                    on_progress(downloaded, max(total_bytes, downloaded), downloaded / elapsed)
                return True, final_path, "اكتمل تحميل التحديث والتحقق منه بنجاح."
            except requests.RequestException as exc:
                last_err = f"انقطع الاتصال أثناء التحميل: {exc}"
                if part_path is not None:
                    part_path.unlink(missing_ok=True)
            except Exception as exc:
                last_err = f"خطأ أثناء حفظ التحديث: {exc}"
                if part_path is not None:
                    part_path.unlink(missing_ok=True)
                return False, None, last_err
            finally:
                sess.close()

        return False, None, last_err or "تعذر تحميل ملف التحديث."

    @staticmethod
    def _resolve_executable_from_zip(zip_path: Path) -> Tuple[Optional[Path], str]:
        extract_dir = zip_path.parent / f"extracted_{zip_path.stem}"
        if extract_dir.exists():
            shutil.rmtree(extract_dir, ignore_errors=True)
        extract_dir.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(extract_dir)
        except Exception as exc:
            return None, f"تعذر فك ضغط حزمة التحديث: {exc}"

        exes = sorted(extract_dir.rglob("*.exe"))
        if not exes:
            return None, "لم يتم العثور على ملف تنفيذي (.exe) داخل حزمة التحديث."
        for e in exes:
            if "setup" in e.name.lower():
                return e, ""
        for e in exes:
            if e.name.lower() == "printingallpro.exe":
                return e, ""
        return exes[0], ""

    def launch_downloaded_update(self, file_path: Path) -> Tuple[bool, str]:
        target = Path(file_path).resolve()
        if not target.exists():
            return False, "ملف التحديث غير موجود على القرص."

        if target.suffix.lower() == ".zip":
            resolved_exe, err = self._resolve_executable_from_zip(target)
            if resolved_exe is None:
                return False, err
            target = resolved_exe

        ext = target.suffix.lower()
        is_setup_installer = (ext == ".msi") or (
            ext == ".exe" and target.name.lower() != "printingallpro.exe"
        )

        # Development mode (running from Python source): never overwrite python.exe!
        if not is_frozen_exe():
            try:
                if is_setup_installer:
                    subprocess.Popen([str(target)], cwd=str(target.parent))
                    return True, "تم تشغيل مثبت التحديث بنجاح."
                subprocess.Popen(["explorer.exe", "/select,", str(target)])
                return True, "تم تحميل ملف البرنامج الجديد وفتح مجلده (وضع التطوير)."
            except Exception as exc:
                return False, f"تعذر تشغيل ملف التحديث: {exc}"

        # Installed EXE mode: write detached helper script to apply update cleanly after exit
        install_dir = Path(sys.executable).resolve().parent
        main_exe = install_dir / "PrintingAllPro.exe"
        pid = os.getpid()
        cmd_script = get_user_data_dir() / "updates" / "apply_update.cmd"
        cmd_script.parent.mkdir(parents=True, exist_ok=True)

        if ext == ".msi":
            script_body = (
                "@echo off\r\n"
                "chcp 65001 >nul\r\n"
                f":wait\r\ntasklist /FI \"PID eq {pid}\" 2>NUL | find \"{pid}\" >NUL\r\n"
                "if not errorlevel 1 (timeout /t 1 /nobreak >NUL & goto wait)\r\n"
                f"start \"\" /wait msiexec /i \"{target}\" /passive\r\n"
                f"if exist \"{main_exe}\" start \"\" \"{main_exe}\"\r\n"
            )
        elif is_setup_installer:
            # NSIS silent mode: /D= MUST be the final argument and unquoted per NSIS spec!
            script_body = (
                "@echo off\r\n"
                "chcp 65001 >nul\r\n"
                f":wait\r\ntasklist /FI \"PID eq {pid}\" 2>NUL | find \"{pid}\" >NUL\r\n"
                "if not errorlevel 1 (timeout /t 1 /nobreak >NUL & goto wait)\r\n"
                f"\"{target}\" /S /D={install_dir}\r\n"
                "if errorlevel 1 (\r\n"
                f"  start \"\" \"{target}\"\r\n"
                "  exit /b 0\r\n"
                ")\r\n"
                "timeout /t 2 /nobreak >NUL\r\n"
                "tasklist /FI \"IMAGENAME eq PrintingAllPro.exe\" 2>NUL | find /I \"PrintingAllPro.exe\" >NUL\r\n"
                f"if errorlevel 1 if exist \"{main_exe}\" start \"\" \"{main_exe}\"\r\n"
            )
        else:
            # If ZIP/portable folder contains _internal beside PrintingAllPro.exe, copy the entire folder!
            src_internal = target.parent / "_internal"
            if src_internal.is_dir():
                script_body = (
                    "@echo off\r\n"
                    "chcp 65001 >nul\r\n"
                    f":wait\r\ntasklist /FI \"PID eq {pid}\" 2>NUL | find \"{pid}\" >NUL\r\n"
                    "if not errorlevel 1 (timeout /t 1 /nobreak >NUL & goto wait)\r\n"
                    f"xcopy /E /Y /I \"{target.parent}\\*\" \"{install_dir}\\\" >NUL 2>&1\r\n"
                    f"if exist \"{main_exe}\" start \"\" \"{main_exe}\"\r\n"
                )
            else:
                script_body = (
                    "@echo off\r\n"
                    "chcp 65001 >nul\r\n"
                    f":wait\r\ntasklist /FI \"PID eq {pid}\" 2>NUL | find \"{pid}\" >NUL\r\n"
                    "if not errorlevel 1 (timeout /t 1 /nobreak >NUL & goto wait)\r\n"
                    "set /a tries=0\r\n"
                    ":copy_loop\r\n"
                    f"copy /Y \"{target}\" \"{main_exe}\" >NUL 2>&1\r\n"
                    "if errorlevel 1 (\r\n"
                    "  set /a tries+=1\r\n"
                    "  if %tries% LSS 10 (timeout /t 1 /nobreak >NUL & goto copy_loop)\r\n"
                    ")\r\n"
                    f"if exist \"{main_exe}\" start \"\" \"{main_exe}\"\r\n"
                )

        try:
            cmd_script.write_text(script_body, encoding="utf-8")
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(
                subprocess, "DETACHED_PROCESS", 0x00000008
            )
            subprocess.Popen(
                ["cmd.exe", "/c", str(cmd_script)],
                cwd=str(cmd_script.parent),
                creationflags=creationflags,
                close_fds=True,
            )
            return True, "جاري إغلاق البرنامج وتطبيق التحديث تلقائياً..."
        except Exception as exc:
            return False, f"تعذر بدء مثبت التحديث: {exc}"
