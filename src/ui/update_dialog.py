from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..qt_compat import QtCore, QtGui, QtWidgets

QSize = QtCore.QSize
Qt = QtCore.Qt
QThread = QtCore.QThread
QUrl = QtCore.QUrl
pyqtSignal = QtCore.pyqtSignal
QDesktopServices = QtGui.QDesktopServices
QDialog = QtWidgets.QDialog
QFrame = QtWidgets.QFrame
QHBoxLayout = QtWidgets.QHBoxLayout
QLabel = QtWidgets.QLabel
QMessageBox = QtWidgets.QMessageBox
QProgressBar = QtWidgets.QProgressBar
QPushButton = QtWidgets.QPushButton
QTextEdit = QtWidgets.QTextEdit
QVBoxLayout = QtWidgets.QVBoxLayout
QWidget = QtWidgets.QWidget

from .. import __version__
from ..updater import ReleaseInfo, UpdateCheckResult, UpdateManager
from .icons import svg_icon, svg_pixmap
from .styles import build_stylesheet


def _fmt_bytes(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "غير محدد"
    if num_bytes >= 1048576:
        return f"{num_bytes / 1048576:.1f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes} B"


class UpdateCheckWorker(QThread):
    checkFinished = pyqtSignal(object)

    def __init__(self, updater: UpdateManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.updater = updater

    def run(self) -> None:
        res = self.updater.check_for_updates()
        self.checkFinished.emit(res)


class UpdateDownloadWorker(QThread):
    progressChanged = pyqtSignal(int, int, float)
    downloadFinished = pyqtSignal(bool, str, str)

    def __init__(
        self,
        updater: UpdateManager,
        release: ReleaseInfo,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.updater = updater
        self.release = release
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        ok, path, msg = self.updater.download_update(
            self.release,
            on_progress=lambda d, t, s: self.progressChanged.emit(d, t, float(s)),
            cancel_check=lambda: self._cancelled,
        )
        self.downloadFinished.emit(ok, str(path) if path else "", msg)


class UpdateDialog(QDialog):
    """Arabic RTL dialog displaying available update details and live download progress."""

    def __init__(
        self,
        updater: UpdateManager,
        result: UpdateCheckResult,
        font_family: str = "Cairo",
        dark_mode: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.updater = updater
        self.result = result
        self.release: ReleaseInfo = result.release or ReleaseInfo()
        self.force_update: bool = bool(result.force_update)
        self.update_launched: bool = False
        self._dl_worker: Optional[UpdateDownloadWorker] = None

        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setWindowTitle(
            "تحديث إجباري للبرنامج — Printing All Pro"
            if self.force_update
            else "يتوفر تحديث جديد — Printing All Pro"
        )
        self.setStyleSheet(build_stylesheet(dark=dark_mode, font_family=font_family))
        self.setMinimumWidth(520)
        self.setModal(True)

        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        # Header Card
        hdr_card = QFrame()
        hdr_card.setObjectName("HeroSubCard")
        h_lay = QVBoxLayout(hdr_card)
        h_lay.setContentsMargins(16, 13, 16, 13)
        h_lay.setSpacing(6)

        title_row = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(svg_pixmap("download", "#34D399" if not self.force_update else "#FBBF24", 22))
        title_row.addWidget(ic)

        title_lbl = QLabel(
            self.release.title or f"الإصدار الجديد v{self.release.version}"
        )
        title_lbl.setStyleSheet(
            "color: #FFFFFF; font-size: 11.5pt; font-weight: 800; background: transparent;"
        )
        title_row.addWidget(title_lbl, 1)

        badge_lbl = QLabel("تحديث إجباري" if self.force_update else "تحديث موصى به")
        badge_lbl.setStyleSheet(
            "background-color: rgba(239,68,68,0.28); color: #FCA5A5; border: 1px solid #EF4444; "
            "border-radius: 9px; padding: 2px 9px; font-size: 7.9pt; font-weight: 800;"
            if self.force_update
            else "background-color: rgba(16,185,129,0.22); color: #6EE7B7; border: 1px solid #10B981; "
            "border-radius: 9px; padding: 2px 9px; font-size: 7.9pt; font-weight: 800;"
        )
        title_row.addWidget(badge_lbl)
        h_lay.addLayout(title_row)

        meta_lbl = QLabel(
            f"الإصدار الحالي: v{__version__}   ←   الإصدار الجديد: v{self.release.version}"
            f"   |   الحجم: {_fmt_bytes(self.release.file_size_bytes)}"
            f"   |   النشر: {self.release.published_at[:10] or '—'}"
        )
        meta_lbl.setStyleSheet("color: #CBD5E1; font-size: 8.4pt; background: transparent;")
        meta_lbl.setWordWrap(True)
        h_lay.addWidget(meta_lbl)
        root.addWidget(hdr_card)

        # Changelog
        notes_lbl = QLabel("ما الجديد في هذا التحديث:")
        notes_lbl.setObjectName("FieldLabel")
        root.addWidget(notes_lbl)

        self.notes_box = QTextEdit()
        self.notes_box.setReadOnly(True)
        self.notes_box.setMinimumHeight(130)
        self.notes_box.setMaximumHeight(220)
        self.notes_box.setPlainText(
            self.release.release_notes or "تحسينات في الأداء والاستقرار وإصلاحات عامة."
        )
        root.addWidget(self.notes_box)

        if self.release.sha256:
            sha_lbl = QLabel(f"البصمة الأمنية (SHA-256): {self.release.sha256[:24]}...")
            sha_lbl.setStyleSheet("color: #94A3B8; font-size: 7.8pt;")
            sha_lbl.setToolTip(self.release.sha256)
            root.addWidget(sha_lbl)

        # Progress Area (hidden until download begins)
        self.status_lbl = QLabel("جاهز لتحميل التحديث وتثبيته.")
        self.status_lbl.setObjectName("PageSubtitle")
        root.addWidget(self.status_lbl)

        self.prog_bar = QProgressBar()
        self.prog_bar.setRange(0, 100)
        self.prog_bar.setValue(0)
        self.prog_bar.setVisible(False)
        root.addWidget(self.prog_bar)

        # Action Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.update_btn = QPushButton("  تحديث وتثبيت الآن")
        self.update_btn.setObjectName("PrintCtaBtn")
        self.update_btn.setIcon(svg_icon("download", "#FFFFFF", 16))
        self.update_btn.setIconSize(QSize(16, 16))
        self.update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_btn.clicked.connect(self._on_start_update)
        btn_row.addWidget(self.update_btn, 1)

        self.browser_btn = QPushButton("تحميل عبر المتصفح")
        self.browser_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browser_btn.clicked.connect(self._open_in_browser)
        btn_row.addWidget(self.browser_btn)

        self.cancel_btn = QPushButton("إغلاق البرنامج" if self.force_update else "لاحقاً")
        if self.force_update:
            self.cancel_btn.setObjectName("DangerBtn")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self._on_cancel_or_later)
        btn_row.addWidget(self.cancel_btn)

        root.addLayout(btn_row)

    def _on_start_update(self) -> None:
        if self._dl_worker and self._dl_worker.isRunning():
            return
        self.update_btn.setEnabled(False)
        self.update_btn.setText("  جاري تحميل التحديث...")
        self.cancel_btn.setText("إلغاء التحميل")
        self.prog_bar.setVisible(True)
        self.prog_bar.setValue(0)
        self.status_lbl.setText("جاري الاتصال بسيرفر التحديثات...")

        self._dl_worker = UpdateDownloadWorker(self.updater, self.release, self)
        self._dl_worker.progressChanged.connect(self._on_progress)
        self._dl_worker.downloadFinished.connect(self._on_download_done)
        self._dl_worker.start()

    def _on_progress(self, downloaded: int, total: int, speed_bps: float) -> None:
        speed_mb = speed_bps / 1048576.0
        if total > 0:
            pct = min(100, int((downloaded / total) * 100))
            self.prog_bar.setRange(0, 100)
            self.prog_bar.setValue(pct)
            self.status_lbl.setText(
                f"جاري التحميل... {_fmt_bytes(downloaded)} / {_fmt_bytes(total)} ({speed_mb:.2f} MB/s)"
            )
        else:
            self.prog_bar.setRange(0, 0)
            self.status_lbl.setText(
                f"جاري التحميل... {_fmt_bytes(downloaded)} ({speed_mb:.2f} MB/s)"
            )

    def _on_download_done(self, ok: bool, path_str: str, msg: str) -> None:
        self.prog_bar.setRange(0, 100)
        if not ok or not path_str:
            self.update_btn.setEnabled(True)
            self.update_btn.setText("  إعادة المحاولة")
            self.cancel_btn.setText("إغلاق البرنامج" if self.force_update else "لاحقاً")
            self.status_lbl.setText(msg)
            QMessageBox.warning(self, "تنبيه التحديث", msg)
            return

        self.prog_bar.setValue(100)
        self.status_lbl.setText("اكتمل التحميل! جاري تشغيل المثبّت...")
        launched, launch_msg = self.updater.launch_downloaded_update(Path(path_str))
        if launched:
            self.update_launched = True
            QMessageBox.information(self, "بدء التحديث", launch_msg)
            self.accept()
        else:
            self.update_btn.setEnabled(True)
            self.update_btn.setText("  تحديث وتثبيت الآن")
            self.cancel_btn.setText("إغلاق البرنامج" if self.force_update else "لاحقاً")
            QMessageBox.warning(self, "خطأ في التثبيت", launch_msg)

    def _open_in_browser(self) -> None:
        url = self.release.download_url or self.release.direct_url
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def _on_cancel_or_later(self) -> None:
        if self._dl_worker and self._dl_worker.isRunning():
            self._dl_worker.cancel()
            self.status_lbl.setText("جاري إلغاء التحميل...")
            return
        self.reject()

    def closeEvent(self, event) -> None:
        if self._dl_worker and self._dl_worker.isRunning():
            self._dl_worker.cancel()
            self._dl_worker.wait(1500)
        super().closeEvent(event)
