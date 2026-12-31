from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import platform
import time
import uuid
import winreg
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, Optional, Tuple

import requests

CLIENT_PROTOCOL_KEY = b"PrintingAllPro_ClientProtocol_2026_v1_SecureKey"
DEFAULT_SERVER_URL = "http://printingallpro.atwebpages.com"


class _MachineVaultCipher:
    """
    Pure-Python authenticated stream cipher (SHA-256 CTR + HMAC-SHA256) bound
    to this PC's HWID. Replaces Rust-based `cryptography.fernet` so the packaged
    binary has zero Rust/Win10-only runtime dependencies and runs cleanly on
    Windows 7 SP1, Windows 10 Lite, Windows 10, and Windows 11.
    """

    PREFIX = "v2:"

    def __init__(self, device_id: str) -> None:
        master = hashlib.sha256(
            f"PrintingAll_LocalVault_v2|{device_id}".encode("utf-8")
        ).digest()
        self._enc_key = hashlib.sha256(master + b"|enc").digest()
        self._mac_key = hashlib.sha256(master + b"|mac").digest()

    def _keystream(self, nonce: bytes, length: int) -> bytes:
        out = bytearray()
        counter = 0
        while len(out) < length:
            block = hashlib.sha256(
                self._enc_key + nonce + counter.to_bytes(4, "big")
            ).digest()
            out.extend(block)
            counter += 1
        return bytes(out[:length])

    def encrypt_str(self, plaintext: str) -> str:
        raw = plaintext.encode("utf-8")
        nonce = os.urandom(16)
        ks = self._keystream(nonce, len(raw))
        ct = bytes(a ^ b for a, b in zip(raw, ks))
        tag = hmac.new(self._mac_key, nonce + ct, hashlib.sha256).digest()
        return self.PREFIX + base64.urlsafe_b64encode(nonce + ct + tag).decode("ascii")

    def decrypt_str(self, token: str) -> str:
        if not token.startswith(self.PREFIX):
            raise ValueError("Unsupported vault format")
        blob = base64.urlsafe_b64decode(token[len(self.PREFIX) :].encode("ascii"))
        if len(blob) < 48:
            raise ValueError("Corrupted vault token")
        nonce = blob[:16]
        tag = blob[-32:]
        ct = blob[16:-32]
        expected = hmac.new(self._mac_key, nonce + ct, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected):
            raise ValueError("Vault integrity check failed")
        ks = self._keystream(nonce, len(ct))
        raw = bytes(a ^ b for a, b in zip(ct, ks))
        return raw.decode("utf-8")


def get_device_fingerprint() -> str:
    """
    Generate a deterministic hardware Device ID (PA-XXXX-XXXX-XXXX)
    used for single-PC account binding and hardware ban enforcement.
    """
    raw_parts = [platform.node(), str(uuid.getnode())]
    for access_mask in (
        winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0x0100),
        winreg.KEY_READ,
    ):
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography",
                0,
                access_mask,
            ) as key:
                guid, _ = winreg.QueryValueEx(key, "MachineGuid")
                if guid:
                    raw_parts.append(str(guid))
                    break
        except OSError:
            continue

    digest = hashlib.sha256("|".join(raw_parts).encode("utf-8")).hexdigest().upper()
    return f"PA-{digest[0:4]}-{digest[4:8]}-{digest[8:12]}"


def _derive_machine_vault(device_id: str) -> _MachineVaultCipher:
    """Create a pure-Python authenticated cipher bound to this PC's HWID."""
    return _MachineVaultCipher(device_id)


def _legacy_fernet_decrypt(device_id: str, enc_blob: str) -> str:
    """Best-effort migration for older Fernet-encrypted vaults when `cryptography` is installed."""
    from cryptography.fernet import Fernet  # type: ignore

    key_bytes = hashlib.sha256(
        f"PrintingAll_LocalVault|{device_id}".encode("utf-8")
    ).digest()
    f = Fernet(base64.urlsafe_b64encode(key_bytes))
    return f.decrypt(enc_blob.encode("ascii")).decode("utf-8")


def _sign_client_request(username: str, device_id: str, ts_utc: int) -> str:
    msg = f"{username.strip().lower()}|{device_id.strip().upper()}|{int(ts_utc)}".encode(
        "utf-8"
    )
    return hmac.new(CLIENT_PROTOCOL_KEY, msg, hashlib.sha256).hexdigest()


@dataclass
class ContactInfo:
    brand_name: str = "Printing All Pro"
    whatsapp_number: str = "201113784080"
    whatsapp_wa_digits: str = "201113784080"
    support_phone: str = "01113784080"
    secondary_phone: str = ""
    payment_wallet: str = "فودافون كاش: 01080347475 — إنستاباي: 01113784080"
    working_hours: str = "يومياً من 9 صباحاً حتى 11 مساءً"
    trial_days: int = 4
    price_monthly: str = "150 ج.م / شهرياً"
    price_yearly: str = "1200 ج.م / سنوياً"
    announcement: str = "مرحباً بك في Printing All Pro — متاح الآن تجربة مجانية لمدة 4 أيام!"


@dataclass
class SubscriberProfile:
    id: int = 0
    username: str = ""
    full_name: str = ""
    business_name: str = ""
    phone: str = ""
    city: str = ""
    plan_type: str = "trial_4d"
    plan_label_ar: str = "اشتراك تجريبي (4 أيام)"
    starts_at: str = ""
    expires_at: str = ""
    status: str = "active"
    effective_status: str = "active"
    remaining_days: int = 0
    remaining_hours: int = 0
    max_devices: int = 1
    bound_hwid: str = ""


class LicenseManager:
    """
    Strictly-Online Cloud Subscription & Anti-Tamper Client.
    Requires live internet/server connectivity for startup login, periodic heartbeats, and print execution.
    """

    def __init__(self, storage_path: Path) -> None:
        self.storage_path = storage_path
        self.device_id = get_device_fingerprint()
        self.hostname = platform.node() or "Windows-PC"
        self.os_info = f"Windows {platform.release()} ({platform.machine()})"
        self._vault = _derive_machine_vault(self.device_id)

        self.server_url: str = DEFAULT_SERVER_URL
        self.saved_username: str = ""
        self.saved_password: str = ""
        self.remember_me: bool = True

        self.session_token: str = ""
        self.is_authenticated: bool = False
        self.profile: SubscriberProfile = SubscriberProfile()
        self.contact: ContactInfo = ContactInfo()
        self.latest_update_hint: Optional[dict] = None

        self._load_local_vault()

    # ------------------------------------------------------------------
    # Local HWID-Encrypted Vault (Server URL + Optional Remembered Login)
    # ------------------------------------------------------------------
    def _load_local_vault(self) -> None:
        if not self.storage_path.exists():
            return
        try:
            wrapper = json.loads(self.storage_path.read_text(encoding="utf-8"))
            # Lock production client strictly to DEFAULT_SERVER_URL so customers cannot redirect to a fake server
            self.server_url = DEFAULT_SERVER_URL.rstrip("/")
            c_raw = wrapper.get("cached_contact")
            if isinstance(c_raw, dict) and c_raw.get("whatsapp_number") != "201000000000":
                valid_c = {f for f in ContactInfo.__dataclass_fields__}
                self.contact = ContactInfo(
                    **{k: v for k, v in c_raw.items() if k in valid_c}
                )
            enc_blob = wrapper.get("vault", "")
            if enc_blob:
                if enc_blob.startswith(_MachineVaultCipher.PREFIX):
                    decrypted_txt = self._vault.decrypt_str(enc_blob)
                else:
                    decrypted_txt = _legacy_fernet_decrypt(self.device_id, enc_blob)
                decrypted = json.loads(decrypted_txt)
                self.saved_username = str(decrypted.get("username", ""))
                self.saved_password = str(decrypted.get("password", ""))
                self.remember_me = bool(decrypted.get("remember_me", True))
        except Exception:
            # If file was copied from another PC (different HWID), decryption fails safely!
            self.saved_username = ""
            self.saved_password = ""

    def save_local_vault(self) -> None:
        try:
            secret_payload = {
                "username": self.saved_username if self.remember_me else "",
                "password": self.saved_password if self.remember_me else "",
                "remember_me": self.remember_me,
            }
            enc_blob = self._vault.encrypt_str(
                json.dumps(secret_payload, ensure_ascii=False)
            )
            wrapper = {
                "server_url": self.server_url.rstrip("/"),
                "cached_contact": asdict(self.contact),
                "vault": enc_blob,
            }
            self.storage_path.write_text(
                json.dumps(wrapper, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def set_server_url(self, url: str) -> None:
        cleaned = url.strip().rstrip("/")
        if cleaned and not cleaned.startswith(("http://", "https://")):
            cleaned = "http://" + cleaned
        self.server_url = cleaned or DEFAULT_SERVER_URL
        self.save_local_vault()

    def _apply_contact_dict(self, data: Optional[dict]) -> None:
        if not isinstance(data, dict):
            return
        valid = {f for f in ContactInfo.__dataclass_fields__}
        merged = asdict(self.contact)
        for k, v in data.items():
            if k in valid and v is not None:
                merged[k] = v
        self.contact = ContactInfo(**merged)

    def _apply_subscriber_dict(self, data: Optional[dict]) -> None:
        if not isinstance(data, dict):
            return
        valid = {f for f in SubscriberProfile.__dataclass_fields__}
        filtered = {k: v for k, v in data.items() if k in valid}
        self.profile = SubscriberProfile(**filtered)

    # ------------------------------------------------------------------
    # Live Online Server Operations (Universal PHP api.php + Free-Host Cold-Start Retry)
    # ------------------------------------------------------------------
    @staticmethod
    def _decode_json_response(resp: requests.Response) -> dict:
        """Safely decode JSON even if free web hosting prepends BOM or trailing HTML snippets."""
        raw = resp.content.decode("utf-8-sig", errors="replace").strip()
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end > start:
            data = json.loads(raw[start : end + 1])
            if isinstance(data, dict):
                return data
        raise ValueError("Invalid JSON payload from server")

    def _api_request(
        self,
        method: str,
        route: str,
        json_body: Optional[dict] = None,
        timeout: float = 12.0,
        extra_params: Optional[dict] = None,
    ) -> requests.Response:
        """
        Call `{server_url}/api.php?route={route}` with automatic cold-start retry
        and broken-system-proxy bypass (`trust_env=False` fallback).
        """
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Cache-Control": "no-cache",
            "Connection": "close",
        }
        base = self.server_url.rstrip("/")
        if base.endswith(".php"):
            base = base.rsplit("/", 1)[0]

        php_url = f"{base}/api.php"
        params = {"route": route, "_t": int(time.time())}
        if extra_params:
            params.update(extra_params)
        last_exc: Optional[Exception] = None

        # Attempt 1 & 2: direct (trust_env=False avoids broken Windows proxy settings on client PCs),
        # Attempt 3: with system proxy (trust_env=True) for corporate proxy networks.
        for attempt_idx, use_env_proxy in enumerate((False, False, True)):
            sess = requests.Session()
            sess.trust_env = use_env_proxy
            try:
                resp = sess.request(
                    method=method,
                    url=php_url,
                    params=params,
                    json=json_body,
                    headers=headers,
                    timeout=timeout,
                )
                if resp.status_code == 404 and "application/json" not in resp.headers.get(
                    "Content-Type", ""
                ):
                    resp = sess.request(
                        method=method,
                        url=f"{base}/api/v1/{route}",
                        params=extra_params,
                        json=json_body,
                        headers=headers,
                        timeout=timeout,
                    )
                if resp.status_code >= 500 and attempt_idx < 2:
                    time.sleep(0.7)
                    continue
                return resp
            except requests.RequestException as exc:
                last_exc = exc
                if attempt_idx < 2:
                    time.sleep(0.6)
            finally:
                sess.close()

        if last_exc is not None:
            raise last_exc
        raise requests.ConnectionError("Unable to reach subscription server")

    def fetch_public_info(self, timeout: float = 12.0) -> Tuple[bool, str]:
        """Check PHP server reachability and sync latest contact numbers & plan details."""
        try:
            resp = self._api_request("GET", "public/info", timeout=timeout)
            if resp.status_code == 200:
                body = self._decode_json_response(resp)
                self._apply_contact_dict(body)
                if "latest_update" in body:
                    hint = body.get("latest_update")
                    self.latest_update_hint = hint if isinstance(hint, dict) else None
                self.save_local_vault()
                return True, "متصل بخادم الاشتراكات (PHP)"
            return False, f"استجابة غير متوقعة من الخادم ({resp.status_code})"
        except requests.RequestException:
            return (
                False,
                "لا يوجد اتصال بالإنترنت أو بخادم الاشتراكات — البرنامج يعمل أونلاين فقط.",
            )
        except Exception as exc:
            return False, f"تعذر قراءة استجابة الخادم ({exc})"

    def login_online(
        self,
        username: str,
        password: str,
        remember: bool = True,
        timeout: float = 14.0,
    ) -> Tuple[bool, str, str]:
        """
        Authenticate strictly online against the PHP subscription server.
        Returns (ok, status_code, arabic_message).
        """
        user = username.strip()
        pw = password.strip()
        if not user or not pw:
            return False, "invalid_credentials", "يرجى إدخال اسم المستخدم وكلمة المرور."

        now_ts = int(time.time())
        sig = _sign_client_request(user, self.device_id, now_ts)

        try:
            resp = self._api_request(
                "POST",
                "client/login",
                json_body={
                    "username": user,
                    "password": pw,
                    "device_id": self.device_id,
                    "hostname": self.hostname,
                    "os_info": self.os_info,
                    "client_utc_ts": now_ts,
                    "signature": sig,
                },
                timeout=timeout,
            )
            body = self._decode_json_response(resp)
        except requests.RequestException:
            self.is_authenticated = False
            self.session_token = ""
            return (
                False,
                "offline",
                "تعذر الاتصال بالإنترنت أو بخادم الاشتراكات. هذا البرنامج لا يعمل بدون اتصال بالإنترنت.",
            )
        except Exception as exc:
            self.is_authenticated = False
            return False, "error", f"خطأ في استجابة الخادم: {exc}"

        self._apply_contact_dict(body.get("contact"))

        if resp.status_code == 200 and body.get("ok"):
            self.session_token = str(body.get("token", ""))
            self.is_authenticated = True
            self._apply_subscriber_dict(body.get("subscriber"))
            if "latest_update" in body:
                hint = body.get("latest_update")
                self.latest_update_hint = hint if isinstance(hint, dict) else None
            self.remember_me = remember
            if remember:
                self.saved_username = user
                self.saved_password = pw
            else:
                self.saved_username = ""
                self.saved_password = ""
            self.save_local_vault()
            return True, "ok", str(body.get("message", "تم تسجيل الدخول بنجاح."))

        self.is_authenticated = False
        self.session_token = ""
        code = str(body.get("code", "auth_failed"))
        msg = str(body.get("message") or body.get("detail") or "فشل تسجيل الدخول.")
        self.save_local_vault()
        return False, code, msg

    def heartbeat_online(self, timeout: float = 12.0) -> Tuple[bool, str, str]:
        """
        Verify live session, internet connectivity, remote admin ban, and subscription expiry.
        Returns (ok, status_code, arabic_message).
        """
        if not self.is_authenticated or not self.session_token:
            return False, "not_logged_in", "يرجى تسجيل الدخول أولاً."

        now_ts = int(time.time())
        sig = _sign_client_request(self.profile.username, self.device_id, now_ts)

        try:
            resp = self._api_request(
                "POST",
                "client/heartbeat",
                json_body={
                    "token": self.session_token,
                    "device_id": self.device_id,
                    "client_utc_ts": now_ts,
                    "signature": sig,
                },
                timeout=timeout,
            )
            body = self._decode_json_response(resp)
        except requests.RequestException:
            return (
                False,
                "offline",
                "انقطع الاتصال بالإنترنت أو بخادم الاشتراكات! البرنامج يتطلب اتصالاً مستمراً بالإنترنت.",
            )
        except Exception:
            return False, "offline", "تعذر التحقق من الاتصال بخادم الاشتراكات."

        self._apply_contact_dict(body.get("contact"))

        if resp.status_code == 200 and body.get("ok"):
            self._apply_subscriber_dict(body.get("subscriber"))
            if "latest_update" in body:
                hint = body.get("latest_update")
                self.latest_update_hint = hint if isinstance(hint, dict) else None
            return True, "ok", "متصل ونشط"

        self.is_authenticated = False
        self.session_token = ""
        code = str(body.get("code", "revoked"))
        msg = str(body.get("message") or "تم إيقاف الجلسة من الخادم.")
        return False, code, msg

    def logout_online(self) -> None:
        if self.session_token:
            now_ts = int(time.time())
            sig = _sign_client_request(self.profile.username, self.device_id, now_ts)
            try:
                self._api_request(
                    "POST",
                    "client/logout",
                    json_body={
                        "token": self.session_token,
                        "device_id": self.device_id,
                        "client_utc_ts": now_ts,
                        "signature": sig,
                    },
                    timeout=2.5,
                )
            except Exception:
                pass
        self.is_authenticated = False
        self.session_token = ""
        self.saved_password = ""
        self.save_local_vault()
