; Built by build.py. Needs admin rights, for the Windows Firewall rule.
Unicode true
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"

!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\SimpleDisplay"
!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"

Name "SimpleDisplay"
OutFile "${OUTPUT}"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "SimpleDisplay"
VIAddVersionKey "FileDescription" "SimpleDisplay Setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" ""

!define MUI_WELCOMEPAGE_TITLE "Install SimpleDisplay"
!define MUI_WELCOMEPAGE_TEXT "This installs the app. It also lets PCs in your own network through Windows Firewall to SimpleDisplay.$\r$\n$\r$\nClick Install to continue."
!define MUI_FINISHPAGE_TITLE "SimpleDisplay is installed"
!define MUI_FINISHPAGE_TEXT "Choose Host on the PC with the mouse and keyboard you want to use, and Join on the others."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Start SimpleDisplay"
!define MUI_FINISHPAGE_RUN_FUNCTION StartApp
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; Explorer starts it as the normal user, not as admin.
Function StartApp
  Exec '"$WINDIR\explorer.exe" "$INSTDIR\app\SimpleDisplay.exe"'
FunctionEnd

!macro INIT un
Function ${un}.onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "SimpleDisplay needs 64-bit Windows." /SD IDOK
    Abort
  ${EndIf}
  StrCpy $INSTDIR "$PROGRAMFILES64\SimpleDisplay"
FunctionEnd
!macroend
!insertmacro INIT ""
!insertmacro INIT "un"

!macro WAIT_UNTIL_CLOSED un
Function ${un}WaitUntilClosed
  retry:
  IfFileExists "$INSTDIR\app\SimpleDisplay.exe" 0 done
  ClearErrors
  FileOpen $0 "$INSTDIR\app\SimpleDisplay.exe" a ; fails while it is running
  IfErrors 0 closed
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "SimpleDisplay is open. Close it and click Retry." /SD IDCANCEL IDRETRY retry
  SetErrorLevel 1
  Quit
  closed:
  FileClose $0
  done:
FunctionEnd
!macroend
!insertmacro WAIT_UNTIL_CLOSED ""
!insertmacro WAIT_UNTIL_CLOSED "un."

Section
  Call WaitUntilClosed
  RMDir /r "$INSTDIR\app"
  SetOutPath "$INSTDIR\app"
  File /r "${APP}\*"
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  DetailPrint "Letting PCs in your network through the firewall..."
  nsExec::Exec 'netsh advfirewall firewall delete rule name="SimpleDisplay"'
  Pop $0
  nsExec::Exec 'netsh advfirewall firewall add rule name="SimpleDisplay" dir=in action=allow protocol=TCP remoteip=localsubnet program="$INSTDIR\app\SimpleDisplay.exe"'
  Pop $0
  nsExec::Exec 'netsh advfirewall firewall add rule name="SimpleDisplay" dir=in action=allow protocol=UDP remoteip=localsubnet program="$INSTDIR\app\SimpleDisplay.exe"'
  Pop $0

  SetShellVarContext all
  CreateShortCut "$SMPROGRAMS\SimpleDisplay.lnk" "$INSTDIR\app\SimpleDisplay.exe"
  SetRegView 64
  WriteRegStr HKLM "${UNINSTALL_KEY}" "DisplayName" "SimpleDisplay"
  WriteRegStr HKLM "${UNINSTALL_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\app\SimpleDisplay.exe"
  WriteRegStr HKLM "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKLM "${UNINSTALL_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKLM "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKLM "${UNINSTALL_KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKLM "${UNINSTALL_KEY}" "EstimatedSize" $0
SectionEnd

Section "Uninstall"
  Call un.WaitUntilClosed
  nsExec::Exec 'netsh advfirewall firewall delete rule name="SimpleDisplay"'
  Pop $0
  SetShellVarContext all
  Delete "$SMPROGRAMS\SimpleDisplay.lnk"
  SetShellVarContext current
  RMDir /r "$LOCALAPPDATA\SimpleDisplay" ; the saved settings
  SetOutPath "$TEMP"
  RMDir /r /REBOOTOK "$INSTDIR"
  SetRegView 64
  DeleteRegKey HKLM "${UNINSTALL_KEY}"
SectionEnd
