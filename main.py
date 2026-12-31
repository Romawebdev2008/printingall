from __future__ import annotations

import ctypes
import json
import os
import sys
import time
from pathlib import Path
from typing import List, Optional

# Guard stdout/stderr in frozen --noconsole Windows EXE so libraries never crash writing to None
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

# Cross-Windows High-DPI & legacy GPU driver safety (Win 7 / Win 10 Lite / Win 11)
from src.qt_compat import (  # noqa: E402
    apply_high_dpi_attributes,
    apply_legacy_windows_env,
)

apply_legacy_windows_env()

from src.qt_compat import QtCore, QtGui, QtNetwork, QtWidgets  # noqa: E402

Qt = QtCore.Qt
QFont = QtGui.QFont
QGuiApplication = QtGui.QGuiApplication
QLocalServer = QtNetwork.QLocalServer
QLocalSocket = QtNetwork.QLocalSocket
QApplication = QtWidgets.QApplication
QDialog = QtWidgets.QDialog

# Ensure project root is on sys.path regardless of working directory
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.licensing import LicenseManager  # noqa: E402
from src.ui.icons import load_bundled_arabic_font  # noqa: E402
from src.ui.login_window import LoginGateWindow  # noqa: E402
from src.ui.main_window import MainWindow  # noqa: E402
from src.windows_integration import get_user_data_dir  # noqa: E402

IPC_SERVER_NAME = "PrintingAll_IPC_Server_v1"
MUTEX_NAME = "Local\\PrintingAll_SingleInstance_Mutex_v1"
ERROR_ALREADY_EXISTS = 183

_KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
_KERNEL32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
_KERNEL32.CreateMutexW.restype = ctypes.c_void_p
_KERNEL32.CloseHandle.argtypes = [ctypes.c_void_p]
_KERNEL32.CloseHandle.restype = ctypes.c_bool


def _try_acquire_single_instance_mutex():
    """
    Acquire a Windows Named Mutex so that even if Windows Explorer spawns 20 processes
    simultaneously from a multi-file Right-Click action, strictly ONE process becomes
    the primary UI window and the other 19 forward their file arguments via IPC.
    Returns (mutex_handle, is_primary).
    """
    ctypes.set_last_error(0)
    handle = _KERNEL32.CreateMutexW(None, False, MUTEX_NAME)
    last_err = ctypes.get_last_error()
    is_primary = bool(handle) and (last_err != ERROR_ALREADY_EXISTS)
    return handle, is_primary


def _send_paths_to_running_instance(paths: List[str], timeout_sec: float = 15.0) -> bool:
    """Retry connecting to the primary instance's QLocalServer and send file paths."""
    payload = json.dumps({"paths": paths}, ensure_ascii=False).encode("utf-8")
    deadline = time.monotonic() + timeout_sec

    while time.monotonic() < deadline:
        sock = QLocalSocket()
        sock.connectToServer(IPC_SERVER_NAME)
        if sock.waitForConnected(250):
            sock.write(payload)
            sock.flush()
            sock.waitForBytesWritten(1000)
            sock.disconnectFromServer()
            return True
        time.sleep(0.08)
    return False


def main() -> int:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "PrintingAll.BatchPrinter.App.2"
        )
    except Exception:
        pass

    cli_paths = [arg for arg in sys.argv[1:] if arg.strip()]
    mutex_handle, is_primary = _try_acquire_single_instance_mutex()

    apply_high_dpi_attributes()

    app = QApplication(sys.argv)
    app.setApplicationName("Printing All Pro")
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    font_family = load_bundled_arabic_font()
    app.setFont(QFont(font_family, 9))

    if not is_primary:
        if _send_paths_to_running_instance(cli_paths):
            return 0

    QLocalServer.removeServer(IPC_SERVER_NAME)
    ipc_server = QLocalServer()
    ipc_server.listen(IPC_SERVER_NAME)

    data_dir = get_user_data_dir()
    license_mgr = LicenseManager(data_dir / "client_auth.json")
    pending_paths: List[str] = list(cli_paths)
    active_window: List[Optional[MainWindow]] = [None]
    active_login_dlg: List[Optional[LoginGateWindow]] = [None]

    def _on_new_ipc_connection() -> None:
        while ipc_server.hasPendingConnections():
            conn = ipc_server.nextPendingConnection()
            if conn is None:
                continue
            if conn.bytesAvailable() == 0:
                conn.waitForReadyRead(1000)
            raw = bytes(conn.readAll()).decode("utf-8", errors="ignore").strip()
            conn.disconnectFromServer()

            incoming: List[str] = []
            if raw:
                try:
                    incoming = json.loads(raw).get("paths", [])
                except Exception:
                    incoming = []

            win = active_window[0]
            if win is not None and license_mgr.is_authenticated:
                if incoming:
                    win.enqueue_external_paths(incoming)
                win.bring_to_front()
            else:
                # Buffer incoming right-click files until subscriber completes online login!
                if incoming:
                    pending_paths.extend(incoming)
                dlg = active_login_dlg[0]
                if dlg is not None:
                    dlg.showNormal()
                    dlg.raise_()
                    dlg.activateWindow()

    ipc_server.newConnection.connect(_on_new_ipc_connection)

    lockout_reason = ""
    exit_code = 0

    while True:
        login_dlg = LoginGateWindow(
            license_mgr=license_mgr,
            font_family=font_family,
            lockout_reason=lockout_reason,
        )
        active_login_dlg[0] = login_dlg
        res = login_dlg.exec()
        active_login_dlg[0] = None

        if res != QDialog.DialogCode.Accepted or not license_mgr.is_authenticated:
            break

        revoked_box: List[Optional[str]] = [None]
        window = MainWindow(
            initial_paths=list(pending_paths),
            font_family=font_family,
            license_mgr=license_mgr,
        )
        pending_paths.clear()
        active_window[0] = window

        def _on_revoked(reason: str) -> None:
            revoked_box[0] = reason

        window.sessionRevoked.connect(_on_revoked)
        window.show()
        exit_code = app.exec()
        active_window[0] = None

        if revoked_box[0] is not None:
            # Session was revoked (remote ban, expired trial/plan, internet disconnected, or user logout) -> loop back to LoginGate!
            lockout_reason = revoked_box[0]
            continue
        break

    ipc_server.close()
    if mutex_handle:
        _KERNEL32.CloseHandle(mutex_handle)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
