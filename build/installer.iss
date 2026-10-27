; Contoso Reporting Tools Suite -- per-user installer (Inno Setup 6).
;
;   .venv/Scripts/python build/make_installer.py      (finds ISCC.exe and runs it)
;
; Source: the Nuitka standalone folder dist\nuitka\ContosoReportingSuite.dist, copied
; byte-for-byte into {app} (the exe, _bundle.sig and the whole ms-playwright tree).
;
; Integrity (reporting_suite/security/integrity.py) rules this file must respect:
; * {app} must hold exactly the dist: any extra .dll/.pyd/.exe/.py/.pth/.pyc is
;   "extra-code" and the app exits. So [InstallDelete] empties the old program folder
;   before an upgrade copies the new one in.
; * Inno's uninstaller (unins000.exe + .dat) would normally land in {app} and trip
;   that same check. UninstallFilesDir puts it in a sibling folder instead
;   ("<parent of {app}>\Contoso Reporting Tools Suite Uninstall"); the Windows
;   "Installed apps" entry points there.
; * User data lives outside {app} (%APPDATA%\Contoso Reporting Suite for settings,
;   %LOCALAPPDATA%\Contoso Reporting Suite for logs/help) and is never deleted here.

#define AppName "Contoso Reporting Tools Suite"
#define AppVersion "2.0.0"
#define AppExe "ContosoReportingSuite.exe"
#ifndef DistDir
  #define DistDir "..\dist\nuitka\ContosoReportingSuite.dist"
#endif

[Setup]
AppId={{8C1F6A2E-5B7D-4E3A-9D21-DA7A50F7C0DE}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Contoso Ltd
AppComments=Developed by Abdul Raqeeb Khatri & Claude
AppCopyright=Copyright (C) Contoso Ltd
VersionInfoVersion={#AppVersion}.0
VersionInfoCompany=Contoso Ltd
VersionInfoDescription={#AppName} Setup
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\{#AppName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
UninstallFilesDir={code:UninstallDir}
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExe}
OutputDir=..\dist
OutputBaseFilename=ContosoReportingSuite-Setup-{#AppVersion}
SetupIconFile=..\reporting_suite\assets\suite.ico
WizardStyle=modern
WizardImageFile=installer_assets\wizard.bmp,installer_assets\wizard_200.bmp
WizardSmallImageFile=installer_assets\wizard_small.bmp,installer_assets\wizard_small_200.bmp
Compression=lzma2/ultra64
SolidCompression=yes
CloseApplications=yes
RestartApplications=no

[Messages]
WelcomeLabel1=Welcome to the [name] Setup
WelcomeLabel2=This will install [name/ver] for your Windows account (no administrator rights needed).%n%nVersion {#AppVersion}%nDeveloped by Abdul Raqeeb Khatri & Claude%n%nYour settings and saved sign-ins are kept when you upgrade or uninstall.%n%nClose the suite if it is running, then click Next to continue.

[InstallDelete]
; Empty the old program folder so an upgrade never leaves stale code files that
; would trip the integrity manifest. Only when {app} really is a suite install.
; Residual: a damaged install with neither marker file skips this clean-up (the
; app then exits on its integrity check; reinstall into an empty folder).
Type: filesandordirs; Name: "{app}\*"; Check: IsSuiteDir

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
; The exe embeds the Contoso icon (reporting_suite\assets\suite.ico, see test_app_icon).
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\{#AppExe}"
Name: "{userprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\{#AppExe}"

[Run]
Filename: "{app}\{#AppExe}"; Description: "Start {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: dirifempty; Name: "{app}"

[Code]
function UninstallDir(Param: String): String;
begin
  { Sibling of the program folder, never inside it (see the header). }
  Result := AddBackslash(ExtractFileDir(RemoveBackslashUnlessRoot(ExpandConstant('{app}'))))
            + '{#AppName} Uninstall';
end;

function IsSuiteDir(): Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\{#AppExe}'))
            or FileExists(ExpandConstant('{app}\_bundle.sig'));
end;
