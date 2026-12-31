from __future__ import annotations

from typing import Optional

from ..qt_compat import QtCore, QtGui, QtWidgets

QSize = QtCore.QSize
Qt = QtCore.Qt
QThread = QtCore.QThread
QUrl = QtCore.QUrl
pyqtSignal = QtCore.pyqtSignal
QDesktopServices = QtGui.QDesktopServices
QGuiApplication = QtGui.QGuiApplication
QIcon = QtGui.QIcon
QPixmap = QtGui.QPixmap
QApplication = QtWidgets.QApplication
QDialog = QtWidgets.QDialog
QFrame = QtWidgets.QFrame
QHBoxLayout = QtWidgets.QHBoxLayout
QInputDialog = QtWidgets.QInputDialog
QLabel = QtWidgets.QLabel
QLineEdit = QtWidgets.QLineEdit
QMessageBox = QtWidgets.QMessageBox
QPushButton = QtWidgets.QPushButton
QVBoxLayout = QtWidgets.QVBoxLayout
QWidget = QtWidgets.QWidget

from .. import __version__
from ..licensing import LicenseManager
from ..updater import UpdateCheckResult, UpdateManager, is_newer_version
from ..windows_integration import ensure_app_icon, get_project_root
from .components import ToggleSwitch
from .icons import svg_icon, svg_pixmap
from .styles import build_stylesheet
from .update_dialog import UpdateCheckWorker, UpdateDialog


class _ServerCheckWorker(QThread):
    finishedCheck = pyqtSignal(bool, str)

    def __init__(self, license_mgr: LicenseManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.license_mgr = license_mgr

    def run(self) -> None:
        ok, msg = self.license_mgr.fetch_public_info()
        self.finishedCheck.emit(ok, msg)


class _LoginAuthWorker(QThread):
    finishedAuth = pyqtSignal(bool, str, str)

    def __init__(
        self,
        license_mgr: LicenseManager,
        username: str,
        password: str,
        remember: bool,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.license_mgr = license_mgr
        self.username = username
        self.password = password
        self.remember = remember

    def run(self) -> None:
        ok, code, msg = self.license_mgr.login_online(
            self.username, self.password, remember=self.remember
        )
        self.finishedAuth.emit(ok, code, msg)


class LoginGateWindow(QDialog):
    """
    Mandatory Online Subscription Login Gate.
    Blocks access to Printing All Pro unless internet & server verify an active subscriber account.
    """

    def __init__(
        self,
        license_mgr: LicenseManager,
        font_family: str = "Cairo",
        lockout_reason: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.license_mgr = license_mgr
        self.updater = UpdateManager(license_mgr)
        self.font_family = font_family
        self._check_worker: Optional[_ServerCheckWorker] = None
        self._auth_worker: Optional[_LoginAuthWorker] = None
        self._upd_worker: Optional[UpdateCheckWorker] = None
        self._latest_update_result: Optional[UpdateCheckResult] = None

        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setWindowTitle("تسجيل الدخول — Printing All Pro")
        self.setStyleSheet(build_stylesheet(dark=True, font_family=self.font_family))

        ico = ensure_app_icon()
        if ico.exists():
            self.setWindowIcon(QIcon(str(ico)))

        self._fit_dialog_size()
        self._build_ui(lockout_reason)
        self._ping_server()

    def _fit_dialog_size(self) -> None:
        self.setMinimumSize(680, 430)
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            av = screen.availableGeometry()
            w = min(770, int(av.width() * 0.85))
            h = min(470, int(av.height() * 0.84))
            self.resize(w, h)
        else:
            self.resize(760, 465)

    def _build_ui(self, lockout_reason: str) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        # 1. Right Card: Online Login Form
        login_card = QFrame()
        login_card.setObjectName("Card")
        r_lay = QVBoxLayout(login_card)
        r_lay.setContentsMargins(20, 18, 20, 16)
        r_lay.setSpacing(9)

        # Brand + Server Config Gear
        top_row = QHBoxLayout()
        logo_lbl = QLabel()
        png_logo = get_project_root() / "assets" / "app_icon.png"
        if png_logo.exists():
            logo_lbl.setPixmap(
                QPixmap(str(png_logo)).scaled(
                    32,
                    32,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        top_row.addWidget(logo_lbl)

        b_title = QLabel("Printing All Pro")
        b_title.setObjectName("PageTitle")
        top_row.addWidget(b_title)

        pro_pill = QLabel("CLOUD")
        pro_pill.setObjectName("ProPill")
        top_row.addWidget(pro_pill)

        ver_pill = QLabel(f"v{__version__}")
        ver_pill.setStyleSheet(
            "background-color: rgba(99,102,241,0.22); color: #C7D2FE; "
            "border: 1px solid rgba(99,102,241,0.45); border-radius: 7px; "
            "padding: 1px 7px; font-size: 7.7pt; font-weight: 800;"
        )
        top_row.addWidget(ver_pill)
        top_row.addStretch()
        r_lay.addLayout(top_row)

        # Hidden update notification banner (shown when a newer version is available on server)
        self.update_banner_btn = QPushButton()
        self.update_banner_btn.setVisible(False)
        self.update_banner_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_banner_btn.setStyleSheet(
            "background-color: rgba(16,185,129,0.18); color: #6EE7B7; "
            "border: 1px solid rgba(16,185,129,0.50); border-radius: 8px; "
            "padding: 6px 10px; font-size: 8.2pt; font-weight: 800;"
        )
        self.update_banner_btn.clicked.connect(self._open_update_dialog)
        r_lay.addWidget(self.update_banner_btn)

        # Live Server Status Indicator
        status_row = QHBoxLayout()
        self.server_status_lbl = QLabel("◌ جاري فحص الاتصال بالسيرفر...")
        self.server_status_lbl.setStyleSheet(
            "color: #FBBF24; font-size: 8.2pt; font-weight: 700;"
        )
        status_row.addWidget(self.server_status_lbl)
        status_row.addStretch()

        retry_btn = QPushButton("تحديث الاتصال")
        retry_btn.setObjectName("GhostToolBtn")
        retry_btn.setIcon(svg_icon("refresh", "#818CF8", 13))
        retry_btn.clicked.connect(self._ping_server)
        status_row.addWidget(retry_btn)
        r_lay.addLayout(status_row)

        # Alert Banner (for lockout, ban, expiry, offline)
        self.alert_lbl = QLabel()
        self.alert_lbl.setWordWrap(True)
        self.alert_lbl.setVisible(bool(lockout_reason))
        self.alert_lbl.setText(lockout_reason)
        self.alert_lbl.setStyleSheet(
            "background-color: rgba(239, 68, 68, 0.16); color: #FCA5A5; "
            "border: 1px solid rgba(239, 68, 68, 0.45); border-radius: 8px; "
            "padding: 7px 10px; font-size: 8.3pt; font-weight: 700;"
        )
        r_lay.addWidget(self.alert_lbl)

        # Username & Password
        r_lay.addWidget(self._lbl("اسم المستخدم (Username)"))
        self.user_edit = QLineEdit(self.license_mgr.saved_username)
        self.user_edit.setPlaceholderText("أدخل اسم المستخدم المسلم لك من الإدارة")
        r_lay.addWidget(self.user_edit)

        r_lay.addWidget(self._lbl("كلمة المرور (Password)"))
        self.pass_edit = QLineEdit(self.license_mgr.saved_password)
        self.pass_edit.setPlaceholderText("••••••••")
        self.pass_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.pass_edit.returnPressed.connect(self._attempt_login)
        r_lay.addWidget(self.pass_edit)

        self.remember_toggle = ToggleSwitch("تذكر بيانات الدخول على هذا الجهاز")
        self.remember_toggle.setChecked(self.license_mgr.remember_me)
        r_lay.addWidget(self.remember_toggle)

        self.login_btn = QPushButton("  تسجيل الدخول وبدء البرنامج")
        self.login_btn.setObjectName("PrintCtaBtn")
        self.login_btn.setIcon(svg_icon("shield_check", "#FFFFFF", 17))
        self.login_btn.setIconSize(QSize(17, 17))
        self.login_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.login_btn.clicked.connect(self._attempt_login)
        r_lay.addWidget(self.login_btn)

        r_lay.addStretch()

        # Device Fingerprint ID Footer
        dev_row = QHBoxLayout()
        dev_lbl = QLabel(f"بصمة الجهاز: {self.license_mgr.device_id}")
        dev_lbl.setStyleSheet("color: #94A3B8; font-size: 7.9pt; font-weight: 700;")
        dev_row.addWidget(dev_lbl)
        dev_row.addStretch()

        copy_btn = QPushButton(" نسخ البصمة")
        copy_btn.setObjectName("GhostToolBtn")
        copy_btn.setIcon(svg_icon("copy", "#818CF8", 12))
        copy_btn.clicked.connect(self._copy_hwid)
        dev_row.addWidget(copy_btn)
        r_lay.addLayout(dev_row)

        # 2. Left Card: Contact Numbers, Trial (4 Days) & Plans Info
        contact_card = QFrame()
        contact_card.setObjectName("HeroSubCard")
        c_lay = QVBoxLayout(contact_card)
        c_lay.setContentsMargins(18, 18, 18, 16)
        c_lay.setSpacing(8)

        c_hdr = QHBoxLayout()
        crown = QLabel()
        crown.setPixmap(svg_pixmap("crown", "#FBBF24", 20))
        c_hdr.addWidget(crown)
        c_title = QLabel("الاشتراكات وأرقام التواصل")
        c_title.setStyleSheet(
            "color: #FFFFFF; font-size: 11pt; font-weight: 800; background: transparent;"
        )
        c_hdr.addWidget(c_title)
        c_hdr.addStretch()
        c_lay.addLayout(c_hdr)

        self.announce_lbl = QLabel()
        self.announce_lbl.setWordWrap(True)
        self.announce_lbl.setStyleSheet(
            "background-color: rgba(255,255,255,0.10); color: #FDE68A; "
            "border-radius: 8px; padding: 6px 9px; font-size: 8.1pt; font-weight: 700;"
        )
        c_lay.addWidget(self.announce_lbl)

        self.plans_info_lbl = QLabel()
        self.plans_info_lbl.setWordWrap(True)
        self.plans_info_lbl.setStyleSheet(
            "color: #E2E8F0; font-size: 8.4pt; background: transparent; line-height: 1.5;"
        )
        c_lay.addWidget(self.plans_info_lbl)

        self.phones_box = QLabel()
        self.phones_box.setWordWrap(True)
        self.phones_box.setStyleSheet(
            "background-color: rgba(7, 11, 20, 0.48); color: #F8FAFC; "
            "border: 1px solid rgba(255,255,255,0.14); border-radius: 9px; "
            "padding: 9px 11px; font-size: 8.4pt; font-weight: 600;"
        )
        c_lay.addWidget(self.phones_box)

        c_lay.addStretch()

        self.wa_btn = QPushButton("  تواصل عبر واتساب لطلب أو تجديد اشتراك")
        self.wa_btn.setObjectName("PrintCtaBtn")
        self.wa_btn.setStyleSheet("font-size: 8.6pt; padding: 7px 12px;")
        self.wa_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.wa_btn.clicked.connect(self._open_whatsapp)
        c_lay.addWidget(self.wa_btn)

        web_btn = QPushButton("  فتح موقع الباقات وصفحة التواصل")
        web_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        web_btn.setStyleSheet(
            "background-color: rgba(255,255,255,0.10); color: #FFFFFF; "
            "border: 1px solid rgba(255,255,255,0.22); border-radius: 8px; padding: 6px 10px; font-size: 8.3pt;"
        )
        web_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(self.license_mgr.server_url))
        )
        c_lay.addWidget(web_btn)

        root.addWidget(login_card, 6)
        root.addWidget(contact_card, 5)

        self._refresh_contact_labels()

    @staticmethod
    def _lbl(txt: str) -> QLabel:
        l = QLabel(txt)
        l.setObjectName("FieldLabel")
        return l

    def _refresh_contact_labels(self) -> None:
        c = self.license_mgr.contact
        self.announce_lbl.setText(
            c.announcement
            or f"🎁 متاح اشتراك تجريبي لمدة {c.trial_days} أيام + باقات شهرية وسنوية!"
        )
        self.plans_info_lbl.setText(
            f"• باقة تجريبية: {c.trial_days} أيام للتجربة الكاملة\n"
            f"• باقة أساسية شهرية: {c.price_monthly}\n"
            f"• باقة أساسية سنوية: {c.price_yearly}"
        )
        extra_phone = f"\n📱 هاتف إضافي: {c.secondary_phone}" if c.secondary_phone else ""
        self.phones_box.setText(
            f"💬 واتساب: {c.whatsapp_number}\n"
            f"📞 الدعم والمبيعات: {c.support_phone}{extra_phone}\n"
            f"💳 الدفع والتجديد: {c.payment_wallet}\n"
            f"🕒 المواعيد: {c.working_hours}"
        )

    def _ping_server(self) -> None:
        if self._check_worker and self._check_worker.isRunning():
            return
        self.server_status_lbl.setText("◌ جاري الاتصال بخادم الاشتراكات...")
        self.server_status_lbl.setStyleSheet("color: #FBBF24; font-size: 8.2pt; font-weight: 700;")
        self._check_worker = _ServerCheckWorker(self.license_mgr, self)
        self._check_worker.finishedCheck.connect(self._on_ping_done)
        self._check_worker.start()

    def _on_ping_done(self, ok: bool, msg: str) -> None:
        self._refresh_contact_labels()
        if ok:
            self.server_status_lbl.setText("● متصل بالسيرفر والإنترنت")
            self.server_status_lbl.setStyleSheet(
                "color: #34D399; font-size: 8.2pt; font-weight: 700;"
            )
            hint = self.license_mgr.latest_update_hint
            if isinstance(hint, dict) and is_newer_version(str(hint.get("version", "")), __version__):
                self._check_updates_in_background()
        else:
            self.server_status_lbl.setText("✕ غير متصل بالسيرفر (يتطلب إنترنت)")
            self.server_status_lbl.setStyleSheet(
                "color: #F87171; font-size: 8.2pt; font-weight: 700;"
            )

    def _attempt_login(self) -> None:
        if self._auth_worker and self._auth_worker.isRunning():
            return
        user = self.user_edit.text().strip()
        pw = self.pass_edit.text().strip()
        if not user or not pw:
            self._show_error("يرجى كتابة اسم المستخدم وكلمة المرور.")
            return

        self.alert_lbl.setVisible(False)
        self.login_btn.setEnabled(False)
        self.login_btn.setText("  جاري التحقق من الاشتراك عبر الإنترنت...")

        self._auth_worker = _LoginAuthWorker(
            self.license_mgr,
            username=user,
            password=pw,
            remember=self.remember_toggle.isChecked(),
            parent=self,
        )
        self._auth_worker.finishedAuth.connect(self._on_login_finished)
        self._auth_worker.start()

    def _on_login_finished(self, ok: bool, code: str, msg: str) -> None:
        self.login_btn.setEnabled(True)
        self.login_btn.setText("  تسجيل الدخول وبدء البرنامج")
        self._refresh_contact_labels()

        if ok:
            self.accept()
            return

        self._show_error(msg)
        if code == "offline":
            self.server_status_lbl.setText("✕ غير متصل بالسيرفر (يتطلب إنترنت)")
            self.server_status_lbl.setStyleSheet(
                "color: #F87171; font-size: 8.2pt; font-weight: 700;"
            )

    def _show_error(self, msg: str) -> None:
        self.alert_lbl.setText(msg)
        self.alert_lbl.setVisible(True)

    def _copy_hwid(self) -> None:
        QApplication.clipboard().setText(self.license_mgr.device_id)
        QMessageBox.information(
            self,
            "بصمة الجهاز",
            f"تم نسخ بصمة جهازك لإرسالها للدعم الفني:\n{self.license_mgr.device_id}",
        )

    def _open_whatsapp(self) -> None:
        wa = self.license_mgr.contact.whatsapp_wa_digits
        text = f"السلام عليكم، أرغب في الاشتراك في برنامج Printing All Pro (بصمة جهازي: {self.license_mgr.device_id})"
        url = QUrl(f"https://wa.me/{wa}?text={text}")
        QDesktopServices.openUrl(url)

    def _check_updates_in_background(self) -> None:
        if self._upd_worker and self._upd_worker.isRunning():
            return
        self._upd_worker = UpdateCheckWorker(self.updater, self)
        self._upd_worker.checkFinished.connect(self._on_update_check_done)
        self._upd_worker.start()

    def _on_update_check_done(self, res: UpdateCheckResult) -> None:
        if not res.ok or not res.update_available or res.release is None:
            return
        self._latest_update_result = res
        self.update_banner_btn.setText(
            f"⬇ يتوفر تحديث جديد v{res.release.version} — اضغط للتحديث الآن"
        )
        self.update_banner_btn.setVisible(True)
        if res.force_update:
            self._open_update_dialog()

    def _open_update_dialog(self) -> None:
        res = self._latest_update_result
        if res is None or res.release is None:
            return
        dlg = UpdateDialog(
            updater=self.updater,
            result=res,
            font_family=self.font_family,
            dark_mode=True,
            parent=self,
        )
        dlg.exec()
        if dlg.update_launched or res.force_update:
            self.reject()

    def _configure_server_url(self) -> None:
        val, ok = QInputDialog.getText(
            self,
            "عنوان سيرفر الاشتراكات",
            "أدخل رابط السيرفر (مثال: http://127.0.0.1:8000 أو https://yourdomain.com):",
            QLineEdit.EchoMode.Normal,
            self.license_mgr.server_url,
        )
        if ok and val.strip():
            self.license_mgr.set_server_url(val.strip())
            self._ping_server()
