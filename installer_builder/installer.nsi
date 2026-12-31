; Native Win32 NSIS Installer for Printing All Pro
; Sealed SINGLE-FILE install (PrintingAllPro.exe + Uninstall.exe ONLY — ZERO `_internal` folder!)
; 100% ZERO .NET Framework requirement — works on Windows 7 SP1, Windows 10 Lite, Windows 10, Windows 11!

Unicode true
RequestExecutionLevel user
SetCompressor zlib

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"

!define APP_NAME "Printing All Pro"
!define APP_VERSION "2.0.0"
!define APP_PUBLISHER "Printing All Pro"
!define APP_EXE "PrintingAllPro.exe"
!define UNINST_REG_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PrintingAllPro"
!define SOURCE_DIST "..\dist_app\PrintingAllPro"
!ifndef OUT_SETUP
!define OUT_SETUP "..\البرنامج_الجاهز_للتثبيت\PrintingAllPro_Setup.exe"
!endif

Name "${APP_NAME}"
OutFile "${OUT_SETUP}"
InstallDir "$LOCALAPPDATA\Programs\PrintingAllPro"
InstallDirRegKey HKCU "${UNINST_REG_KEY}" "InstallLocation"
BrandingText "${APP_NAME} — ملف موحّد مغلق (Win 7 / Win 10 Lite / Win 10 / Win 11)"

!define MUI_ICON "..\assets\app_icon.ico"
!define MUI_UNICON "..\assets\app_icon.ico"
!define MUI_ABORTWARNING
!define MUI_COMPONENTSPAGE_SMALLDESC

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "تشغيل برنامج ${APP_NAME} الآن"
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "Arabic"

Section "ملفات البرنامج الأساسية (إلزامي)" SecCore
  SectionIn RO

  ; Close running instance gracefully before overwriting files
  nsExec::ExecToLog 'taskkill /F /IM "${APP_EXE}" /T'
  Sleep 400

  SetOutPath "$INSTDIR"

  ; Automatically wipe any legacy `_internal` folder or loose DLLs/PYDs from older installs!
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\*.dll"
  Delete "$INSTDIR\*.pyd"
  Delete "$INSTDIR\*.ico"

  ; Install strictly the sealed single executable + uninstaller!
  File "${SOURCE_DIST}\${APP_EXE}"
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  ; Official Add/Remove Programs registration (HKCU - no Admin UAC required!)
  WriteRegStr HKCU "${UNINST_REG_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${UNINST_REG_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "${UNINST_REG_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKCU "${UNINST_REG_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_REG_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE},0"
  WriteRegStr HKCU "${UNINST_REG_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${UNINST_REG_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNINST_REG_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_REG_KEY}" "NoRepair" 1

  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${UNINST_REG_KEY}" "EstimatedSize" "$0"
SectionEnd

Section "إنشاء اختصار على سطح المكتب" SecDesktop
  CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
SectionEnd

Section "إضافة البرنامج إلى قائمة ابدأ (Start Menu)" SecStartMenu
  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\إلغاء تثبيت ${APP_NAME}.lnk" "$INSTDIR\Uninstall.exe" "" "$INSTDIR\Uninstall.exe" 0
SectionEnd

Section "تفعيل كليك يمين الويندوز وقائمة إرسال إلى" SecContextMenu
  ; Files right-click menu with MultiSelectModel=Player (handles 100+ files!)
  WriteRegStr HKCU "Software\Classes\*\shell\PrintingAll" "" "طباعة عبر ${APP_NAME}"
  WriteRegStr HKCU "Software\Classes\*\shell\PrintingAll" "Icon" "$INSTDIR\${APP_EXE},0"
  WriteRegStr HKCU "Software\Classes\*\shell\PrintingAll" "MultiSelectModel" "Player"
  WriteRegStr HKCU "Software\Classes\*\shell\PrintingAll\command" "" '"$INSTDIR\${APP_EXE}" "%1"'

  ; Folders right-click menu
  WriteRegStr HKCU "Software\Classes\Directory\shell\PrintingAll" "" "إضافة المجلد إلى ${APP_NAME}"
  WriteRegStr HKCU "Software\Classes\Directory\shell\PrintingAll" "Icon" "$INSTDIR\${APP_EXE},0"
  WriteRegStr HKCU "Software\Classes\Directory\shell\PrintingAll" "MultiSelectModel" "Player"
  WriteRegStr HKCU "Software\Classes\Directory\shell\PrintingAll\command" "" '"$INSTDIR\${APP_EXE}" "%1"'

  ; Windows Send To shortcut
  CreateShortCut "$APPDATA\Microsoft\Windows\SendTo\Printing All - طباعة مجمعة.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
SectionEnd

Section "Uninstall"
  nsExec::ExecToLog 'taskkill /F /IM "${APP_EXE}" /T'
  Sleep 400

  ; Remove shortcuts
  Delete "$DESKTOP\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\إلغاء تثبيت ${APP_NAME}.lnk"
  RMDir "$SMPROGRAMS\${APP_NAME}"
  Delete "$APPDATA\Microsoft\Windows\SendTo\Printing All - طباعة مجمعة.lnk"

  ; Remove right-click context menu entries
  DeleteRegKey HKCU "Software\Classes\*\shell\PrintingAll"
  DeleteRegKey HKCU "Software\Classes\Directory\shell\PrintingAll"

  ; Remove installed files
  RMDir /r "$INSTDIR"

  ; Remove Add/Remove Programs registration
  DeleteRegKey HKCU "${UNINST_REG_KEY}"
SectionEnd
