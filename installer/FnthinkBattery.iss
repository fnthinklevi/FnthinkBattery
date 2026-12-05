; Inno Setup script for FnthinkBattery-<version>-setup.exe.
;
; Build (after PyInstaller has made dist\FnthinkBattery):
;   iscc /DAppVersion=1.17.0 installer\FnthinkBattery.iss
; The setup lands in dist\.
;
; Per-user install, no admin prompt: the app goes to %LOCALAPPDATA%\Programs\FnthinkBattery.
; That folder stays writable, so the in-app updater can keep replacing the files.
; Registry: the uninstall entry (Settings > Apps) under HKCU, and the optional
; "Start with Windows" value under HKCU\...\Run - the same value the app's own
; menu toggle writes. Uninstall removes both (the Run value only if it points at this
; install, not at a portable copy elsewhere), the app's notification registration,
; and asks before deleting the settings in %APPDATA%\FnthinkBattery.

#ifndef AppVersion
  #error Pass the version: iscc /DAppVersion=1.2.3 installer\FnthinkBattery.iss
#endif
#if (Ver & 0xFFFFFF00) != (EncodeVer(6, 7, 4) & 0xFFFFFF00)
  #error Use the pinned Inno Setup 6.7.4 compiler from scripts/get_inno.ps1.
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\FnthinkBattery"
#endif

#define AppName "FnthinkBattery"
#define AppExe "FnthinkBattery.exe"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"

[Languages]
; Keep this list in sync with fnthink/i18n.py LANGUAGES. Inno ships most of
; these; Chinese needs the vendored official translations and Kazakh is an
; unofficial Inno translation. The language dialog is the first wizard page.
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "zh_CN"; MessagesFile: "languages\ChineseSimplified.isl"
Name: "zh_TW"; MessagesFile: "languages\ChineseTraditional.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "pl"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "kk"; MessagesFile: "languages\Kazakh.islu"
Name: "uk"; MessagesFile: "compiler:Languages\Ukrainian.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Setup]
; Never change AppId: it is how setup finds an existing install to upgrade.
AppId={{1E3A3904-9F39-4150-82EA-25D23968E2D6}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=FnthinkBattery contributors
AppPublisherURL=https://github.com/fnthinklevi/FnthinkBattery
AppSupportURL=https://github.com/fnthinklevi/FnthinkBattery/issues
AppUpdatesURL=https://github.com/fnthinklevi/FnthinkBattery/releases
VersionInfoVersion={#AppVersion}
VersionInfoProductName=FnthinkBattery
VersionInfoProductVersion={#AppVersion}
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\FnthinkBattery
DisableProgramGroupPage=yes
DefaultGroupName={#AppName}
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile=..\fnthink.ico
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=FnthinkBattery-{#AppVersion}-setup
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Ask for the installer language before the welcome page. The selected
; language applies to the whole wizard, including the uninstaller.
ShowLanguageDialog=yes
; The tray app is closed by PrepareToInstall below; Restart Manager is not needed.
CloseApplications=no
#ifdef SignedUninstallerCache
; The token-free CI compiler reuses a separately verified, externally signed
; cache. Inno embeds this signature in uninstallers and temporary setup copies.
; No signing command or credential is passed to the compiler.
#ifdef SignedInnoHelper
; Only the independently pinned, append-only patched private Setup.e32 template
; differs from the vendor compiler data. Keep all other ISSig checks enabled.
DisablePrecompiledFileVerifications=setup
#else
  #error Signed cache builds require the verified signed Inno helper.
#endif
SignedUninstaller=yes
SignedUninstallerDir={#SignedUninstallerCache}
#endif

[Tasks]
Name: "autostart"; Description: "{cm:autostart}"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[CustomMessages]
en.autostart=Start FnthinkBattery when I sign in to Windows
zh_CN.autostart=登录 Windows 时启动 FnthinkBattery
zh_TW.autostart=登入 Windows 時啟動 FnthinkBattery
fr.autostart=Démarrer FnthinkBattery à l'ouverture de Windows
es.autostart=Iniciar FnthinkBattery al iniciar sesión en Windows
pt.autostart=Iniciar o FnthinkBattery ao entrar no Windows
pl.autostart=Uruchamiaj FnthinkBattery po zalogowaniu do Windows
ja.autostart=Windows へのサインイン時に FnthinkBattery を起動する
kk.autostart=Windows-қа кірген кезде FnthinkBattery іске қосу
uk.autostart=Запускати FnthinkBattery під час входу в Windows
ru.autostart=Запускать FnthinkBattery при входе в Windows

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "FnthinkBattery"; ValueData: """{app}\{#AppExe}"""; Tasks: autostart

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[InstallDelete]
; Upgrade or downgrade: start from a clean library folder, so no file of the old
; version is left next to the new one (PyInstaller mixes them up).
Type: filesandordirs; Name: "{app}\_internal"
; Setup lays down a known-good copy, so an in-app update's leftovers are no longer
; needed: the backups the updater moved aside and its recovery record. Left in place
; they block every later in-app update. Exact names only; user files stay.
Type: files; Name: "{app}\FnthinkBattery.exe.old"
Type: filesandordirs; Name: "{app}\_internal.old"
Type: files; Name: "{app}\.fnthinkbattery-update.json"

[UninstallDelete]
; Updated program libraries may not be in the original uninstall log. User data
; (portable.txt, config/history, iconify and settings-window.json) stays at {app}.
; Never recursively delete the install root: it can contain the user's own files.
Type: filesandordirs; Name: "{app}\_internal"
Type: dirifempty; Name: "{app}"

[Code]
const
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{1E3A3904-9F39-4150-82EA-25D23968E2D6}_is1';

{ Every version shares the AppId, so there is only ever one install, one folder and one
  uninstall entry: a newer or the same version upgrades or repairs it in place. An older
  setup asks first; silent (/VERYSILENT) it refuses with exit code 1 unless /ALLOWDOWNGRADE
  is given. The installed version is read from the uninstall entry, which the app keeps
  current after an in-app update. }
function HasParam(const Name: String): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), Name) = 0 then
      Result := True;
end;

function InitializeSetup(): Boolean;
var
  Installed: String;
  Have, Want: Int64;
begin
  Result := True;
  if not RegQueryStringValue(HKCU, UninstallKey, 'DisplayVersion', Installed) then
    Exit;
  if not (StrToVersion(Installed, Have) and StrToVersion('{#AppVersion}', Want)) then
    Exit;
  if ComparePackedVersion(Have, Want) <= 0 then
    Exit;
  if WizardSilent then
  begin
    Result := HasParam('/ALLOWDOWNGRADE');
    if not Result then
      Log('FnthinkBattery ' + Installed + ' is installed; not downgrading to {#AppVersion} without /ALLOWDOWNGRADE');
  end
  else
    Result := MsgBox('FnthinkBattery ' + Installed + ' is installed, which is newer than {#AppVersion}.' + #13#10 +
                     'Replace it with the older version? Your settings are kept.',
                     mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
end;

{ Native handle types follow the installer bitness, including 32-bit setup on
  64-bit Windows. DWORD process IDs and buffer lengths remain 32-bit.
  Sources:
  https://jrsoftware.org/ishelp/topic_scriptdll.htm
  https://learn.microsoft.com/windows/win32/api/psapi/nf-psapi-enumprocesses
  https://learn.microsoft.com/windows/win32/api/winbase/nf-winbase-queryfullprocessimagenamew
  https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-terminateprocess }
type
  TProcessIds = array of Cardinal;
  TProcessHandles = array of THandle;

function InstallerEnumProcesses(var FirstId: Cardinal; BufferBytes: Cardinal;
  var BytesUsed: Cardinal): BOOL;
  external 'K32EnumProcesses@kernel32.dll stdcall';
function InstallerOpenProcess(Access: Cardinal; Inherit: BOOL; Id: Cardinal): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function InstallerQueryImage(Process: THandle; Flags: Cardinal; Image: String;
  var Characters: Cardinal): BOOL;
  external 'QueryFullProcessImageNameW@kernel32.dll stdcall';
function InstallerTerminateProcess(Process: THandle; ExitCode: Cardinal): BOOL;
  external 'TerminateProcess@kernel32.dll stdcall';
function InstallerWait(Process: THandle; Milliseconds: Cardinal): Cardinal;
  external 'WaitForSingleObject@kernel32.dll stdcall';
function InstallerCloseHandle(Process: THandle): BOOL;
  external 'CloseHandle@kernel32.dll stdcall';
function InstallerTicks(): Int64;
  external 'GetTickCount64@kernel32.dll stdcall';

function IsInstallProcess(Process: THandle): Boolean;
var
  Image: String;
  Characters: Cardinal;
begin
  Result := False;
  Characters := 32768;
  Image := StringOfChar(#0, Characters);
  if not InstallerQueryImage(Process, 0, Image, Characters) then
    Exit;                         { Unknown identity must never authorize a kill. }
  SetLength(Image, Characters);
  Image := ExpandFileName(Image);
  Result := CompareText(Image, ExpandFileName(ExpandConstant('{app}\{#AppExe}'))) = 0;
end;

function CloseApp(): String;
var
  Ids: TProcessIds;
  Handles: TProcessHandles;
  BytesUsed, BufferBytes: Cardinal;
  I, IdCount, HandleCount: Integer;
  Process: THandle;
  Deadline, Remaining: Int64;
  ErrorText: String;
begin
  Result := '';
  ErrorText := 'Unable to close FnthinkBattery in ' + ExpandConstant('{app}') + '.' + #13#10 +
    'Close this copy of FnthinkBattery and its Settings window, then try again.';
  SetArrayLength(Handles, 0);
  try
    try
      SetArrayLength(Ids, 1024);
      repeat
        BufferBytes := GetArrayLength(Ids) * 4;
        if not InstallerEnumProcesses(Ids[0], BufferBytes, BytesUsed) then
        begin
          Result := ErrorText;
          Exit;
        end;
        if BytesUsed < BufferBytes then
          Break;
        if GetArrayLength(Ids) >= 65536 then
        begin
          Result := ErrorText;     { An incomplete process list is not success. }
          Exit;
        end;
        SetArrayLength(Ids, GetArrayLength(Ids) * 2);
      until False;
      IdCount := BytesUsed div 4;
      for I := 0 to IdCount - 1 do
      begin
        { Query, terminate and wait use this same pinned process handle, so PID
          reuse cannot redirect termination to an unrelated portable copy. }
        Process := InstallerOpenProcess($00101001, False, Ids[I]);
        if Process <> 0 then
        begin
          try
            if IsInstallProcess(Process) then
            begin
              HandleCount := GetArrayLength(Handles);
              SetArrayLength(Handles, HandleCount + 1);
              Handles[HandleCount] := Process;
              Process := 0;       { Transfer ownership to the final cleanup below. }
            end;
          finally
            if Process <> 0 then
              InstallerCloseHandle(Process);
          end;
        end;
      end;
      for I := 0 to GetArrayLength(Handles) - 1 do
        if InstallerWait(Handles[I], 0) <> 0 then
          if not InstallerTerminateProcess(Handles[I], 0) then
            if InstallerWait(Handles[I], 0) <> 0 then
              Result := ErrorText;
      { TerminateProcess is asynchronous. One shared deadline bounds waiting
        for every verified process handle. }
      Deadline := InstallerTicks() + 5000;
      for I := 0 to GetArrayLength(Handles) - 1 do
      begin
        Remaining := Deadline - InstallerTicks();
        if Remaining < 0 then
          Remaining := 0;
        if InstallerWait(Handles[I], Cardinal(Remaining)) <> 0 then
          Result := ErrorText;
      end;
    except
      Log('Closing this install failed: ' + GetExceptionMessage);
      Result := ErrorText;
    end;
  finally
    for I := 0 to GetArrayLength(Handles) - 1 do
      InstallerCloseHandle(Handles[I]);
  end;
  { No name-wide fallback: an unqueryable process is left alone; normal file-in-
    use errors remain available if it holds this install's files open. }
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := CloseApp();
end;

function InitializeUninstall(): Boolean;
var
  ErrorText: String;
begin
  ErrorText := CloseApp();
  Result := ErrorText = '';
  if not Result then
    SuppressibleMsgBox(ErrorText, mbError, MB_OK, IDOK);
end;

function RunValueBelongsToInstall(const Cmd: String): Boolean;
begin
  { Both setup and the frozen app write one quoted executable, without args.
    Preserve portable commands and unfamiliar/manual command lines. }
  Result := CompareText(Trim(Cmd), '"' + ExpandConstant('{app}\{#AppExe}') + '"') = 0;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data, Cmd: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;
  { Also when "Start with Windows" was turned on from the app's menu, not by setup -
    but not when it points at a portable copy somewhere else. }
  if RegQueryStringValue(HKCU, '{#RunKey}', 'FnthinkBattery', Cmd) and
     RunValueBelongsToInstall(Cmd) then
    RegDeleteValue(HKCU, '{#RunKey}', 'FnthinkBattery');
  RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Classes\AppUserModelId\FnthinkBattery');
  Data := ExpandConstant('{userappdata}\FnthinkBattery');
  if DirExists(Data) and not UninstallSilent then
    if MsgBox('Also delete your FnthinkBattery settings and battery history?' + #13#10 + Data,
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(Data, True, True, True);
end;
