from __future__ import annotations

import os
import sys
from typing import Any

# Choose Qt binding: allow explicit override via PRINTING_ALL_QT=pyqt5|pyqt6
_preferred = os.environ.get("PRINTING_ALL_QT", "").strip().lower()

if _preferred == "pyqt5":
    from PyQt5 import QtCore, QtGui, QtNetwork, QtPrintSupport, QtSvg, QtWidgets  # type: ignore
    from PyQt5.QtWidgets import QAction  # type: ignore

    QT_API = "pyqt5"
    QT_VERSION_MAJOR = 5
elif _preferred == "pyqt6":
    from PyQt6 import QtCore, QtGui, QtNetwork, QtPrintSupport, QtSvg, QtWidgets  # type: ignore
    from PyQt6.QtGui import QAction  # type: ignore

    QT_API = "pyqt6"
    QT_VERSION_MAJOR = 6
else:
    try:
        from PyQt6 import QtCore, QtGui, QtNetwork, QtPrintSupport, QtSvg, QtWidgets  # type: ignore
        from PyQt6.QtGui import QAction  # type: ignore

        QT_API = "pyqt6"
        QT_VERSION_MAJOR = 6
    except ImportError:
        from PyQt5 import QtCore, QtGui, QtNetwork, QtPrintSupport, QtSvg, QtWidgets  # type: ignore
        from PyQt5.QtWidgets import QAction  # type: ignore

        QT_API = "pyqt5"
        QT_VERSION_MAJOR = 5


class _DummyRoundingPolicy:
    PassThrough = 0


def _patch_pyqt5_scoped_enums() -> None:
    """
    Expose PyQt6-style scoped enum namespaces onto PyQt5 classes once at import
    so the entire codebase runs unchanged on both PyQt5 (Win7 / Python 3.8) and
    PyQt6 (Win10/11 / Python 3.10+).
    """
    qt_cls = QtCore.Qt
    for attr in (
        "AlignmentFlag",
        "AspectRatioMode",
        "BrushStyle",
        "CheckState",
        "ContextMenuPolicy",
        "CursorShape",
        "ItemDataRole",
        "ItemFlag",
        "LayoutDirection",
        "MouseButton",
        "Orientation",
        "PenStyle",
        "ScrollBarPolicy",
        "TextFlag",
        "TransformationMode",
        "WindowType",
        "GlobalColor",
    ):
        if not hasattr(qt_cls, attr):
            setattr(qt_cls, attr, qt_cls)

    if not hasattr(qt_cls, "HighDpiScaleFactorRoundingPolicy"):
        if hasattr(qt_cls, "HighDpiScaleFactorRoundingPolicy"):
            pass
        else:
            setattr(qt_cls, "HighDpiScaleFactorRoundingPolicy", _DummyRoundingPolicy)

    mappings = [
        (QtPrintSupport.QPrinter, ("ColorMode", "DuplexMode", "PrinterMode")),
        (QtGui.QPageSize, ("PageSizeId", "Unit")),
        (QtGui.QPageLayout, ("Orientation", "Unit")),
        (QtGui.QImage, ("Format",)),
        (QtGui.QPainter, ("RenderHint",)),
        (QtGui.QFont, ("Weight",)),
        (QtWidgets.QDialog, ("DialogCode",)),
        (QtWidgets.QMessageBox, ("StandardButton",)),
        (
            QtWidgets.QAbstractItemView,
            ("EditTrigger", "SelectionBehavior", "SelectionMode"),
        ),
        (QtWidgets.QHeaderView, ("ResizeMode",)),
        (QtWidgets.QSizePolicy, ("Policy",)),
        (QtWidgets.QLineEdit, ("EchoMode",)),
        (QtWidgets.QFrame, ("Shape",)),
    ]
    for cls, attrs in mappings:
        for attr in attrs:
            if not hasattr(cls, attr):
                setattr(cls, attr, cls)


if QT_VERSION_MAJOR == 5:
    _patch_pyqt5_scoped_enums()


def _ensure_qt_plugin_paths() -> None:
    """
    Guarantee Qt5/Qt6 locates its platform & image plugins even when the app or
    venv lives inside a folder containing Arabic/non-ASCII characters on Windows!
    """
    candidates = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        for root in ([meipass] if meipass else []) + [exe_dir, os.path.join(exe_dir, "_internal")]:
            for sub in (
                os.path.join("PyQt5", "Qt5", "plugins"),
                os.path.join("PyQt5", "Qt", "plugins"),
                os.path.join("PyQt6", "Qt6", "plugins"),
                "plugins",
            ):
                candidates.append(os.path.join(root, sub))
    else:
        try:
            import sysconfig

            sp = sysconfig.get_paths().get("purelib", "")
            if sp:
                candidates.extend(
                    [
                        os.path.join(sp, "PyQt5", "Qt5", "plugins"),
                        os.path.join(sp, "PyQt5", "Qt", "plugins"),
                        os.path.join(sp, "PyQt6", "Qt6", "plugins"),
                    ]
                )
        except Exception:
            pass

    for pdir in candidates:
        plat = os.path.join(pdir, "platforms")
        if os.path.isdir(plat):
            os.environ.setdefault("QT_PLUGIN_PATH", pdir)
            os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", plat)
            break


def apply_legacy_windows_env() -> None:
    """
    Must be called BEFORE creating QApplication (and ideally before importing Qt modules).
    Enables software OpenGL on Windows < 10, safe High-DPI scaling, and explicit Qt plugin
    paths so Arabic/Unicode install directories never fail on PyQt5/Windows!
    """
    _ensure_qt_plugin_paths()
    if sys.platform == "win32":
        try:
            ver = sys.getwindowsversion()
            if ver.major < 10:
                os.environ.setdefault("QT_OPENGL", "software")
                os.environ.setdefault("QT_ANGLE_PLATFORM", "warp")
        except Exception:
            pass
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.fonts.warning=false")


def apply_high_dpi_attributes() -> None:
    """Apply High-DPI attributes right before instantiating QApplication."""
    if QT_VERSION_MAJOR == 5:
        for attr_name in ("AA_EnableHighDpiScaling", "AA_UseHighDpiPixmaps"):
            attr = getattr(QtCore.Qt, attr_name, None)
            if attr is not None:
                try:
                    QtCore.QCoreApplication.setAttribute(attr, True)
                except Exception:
                    pass
    try:
        QtGui.QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            QtCore.Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass


def event_pos(event: Any) -> QtCore.QPointF:
    """Cross-version mouse event local position returning QPointF."""
    if hasattr(event, "position"):
        return event.position()
    if hasattr(event, "localPos"):
        return QtCore.QPointF(event.localPos())
    return QtCore.QPointF(event.pos())


def qtextdoc_print(doc: Any, writer: Any) -> None:
    """Call QTextDocument.print_ on PyQt5 or .print on PyQt6."""
    if hasattr(doc, "print_"):
        doc.print_(writer)
    else:
        doc.print(writer)


def pil_resampling_lanczos() -> int:
    """Return Pillow LANCZOS resampling constant across Pillow 8..11+."""
    resampling = getattr(
        __import__("PIL.Image", fromlist=["Image"]), "Resampling", None
    )
    if resampling is not None and hasattr(resampling, "LANCZOS"):
        return resampling.LANCZOS
    from PIL import Image

    return getattr(Image, "LANCZOS", getattr(Image, "BICUBIC", 3))


def qimage_to_pil_rgb(qimg: QtGui.QImage):
    """Convert a QImage safely to an RGB PIL.Image on both PyQt5 and PyQt6."""
    import numpy as np
    from PIL import Image

    qrgb = qimg.convertToFormat(QtGui.QImage.Format.Format_RGB888)
    w_out, h_out = qrgb.width(), qrgb.height()
    bpl = qrgb.bytesPerLine()
    ptr = qrgb.bits()
    ptr.setsize(h_out * bpl)
    arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h_out, bpl))
    return Image.fromarray(arr[:, : w_out * 3].reshape((h_out, w_out, 3)).copy())


__all__ = [
    "QT_API",
    "QT_VERSION_MAJOR",
    "QtCore",
    "QtGui",
    "QtWidgets",
    "QtNetwork",
    "QtPrintSupport",
    "QtSvg",
    "QAction",
    "apply_legacy_windows_env",
    "apply_high_dpi_attributes",
    "event_pos",
    "qtextdoc_print",
    "pil_resampling_lanczos",
    "qimage_to_pil_rgb",
]
