; ---------------------------------------------------------------------------
;  VMware Workstation Pro 26H2 (26.5.0 build-25993741) 汉化补丁
;  Adapted from the 26H1u1 (26.0.1 build-25688693) Chinese patch.
;
;  What it does (same two changes as the old patch, re-based on 26H2):
;    1. vmwarebase.dll: route primary language 0x04 (Chinese) to "zh_CN" and
;       enable the Darwin guest-OS table entries (GOS unlock, 0x3E -> 0x3F).
;       Applied as a small VCDIFF against the verified official 26H2 DLL.
;    2. Install the zh_CN satellite resources and the refreshed message
;       catalog (adds the 35 strings introduced/renamed in 26H2).
;       vmappsdk-zh_CN.dll: the old embedded 26H1 wordmark bitmaps are replaced
;       with the official 26H2 artwork (10 PNG resources, light and dark).
; ---------------------------------------------------------------------------

#define PatchName "VMware Workstation Pro 26H2 汉化补丁"
#define PatchVersion "26.5.0.3975"
#define PatchBuild "25993741"

[Setup]
AppId={{7B2E4D0C-6A1B-4F7E-9C2D-260000000001}
AppName={#PatchName}
AppVersion={#PatchVersion}
AppVerName={#PatchName} ({#PatchVersion})
AppPublisher=Wise Studio (26H2 adaptation)
VersionInfoVersion=26.5.0.3975
VersionInfoProductName=VMware Workstation Pro 26H2 汉化补丁
VersionInfoDescription=VMware Workstation Pro 26H2 (26.5.0 build-25993741) 汉化补丁
VersionInfoCompany=Wise Studio
VersionInfoProductTextVersion={#PatchVersion} build-{#PatchBuild}
DefaultDirName={autopf}\VMware\VMware Workstation
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyMemo=no
AllowNoIcons=yes
#ifdef TESTBUILD
PrivilegesRequired=lowest
OutputDir=..\..\test-output
OutputBaseFilename=Patch_Vmware_26H2-{#PatchBuild}_test
#else
PrivilegesRequired=admin
OutputDir=..\..\dist
OutputBaseFilename=Patch_Vmware_26H2-{#PatchBuild}
#endif
SetupArchitecture=x64
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
RestartApplications=no
SetupLogging=yes
CreateUninstallRegKey=no
Uninstallable=no
UsePreviousAppDir=no
ShowLanguageDialog=no

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Files]
Source: "resources\messages\zh_CN\vmware.vmsg"; DestDir: "{app}\messages\zh_CN"; Flags: ignoreversion
Source: "resources\messages\zh_CN\vmui-zh_CN.dll"; DestDir: "{app}\messages\zh_CN"; Flags: ignoreversion restartreplace
Source: "resources\messages\zh_CN\vmappsdk-zh_CN.dll"; DestDir: "{app}\messages\zh_CN"; Flags: ignoreversion restartreplace
Source: "..\..\tools\bin\xdelta3_x86_64_win.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall
Source: "payload\vmwarebase.dll.vcdiff"; DestDir: "{tmp}"; Flags: deleteafterinstall

[Code]
const
  SupportedVersion = '26.5.0.3975';
  SupportedBuild   = '26.5.0.25993741';
  OfficialSHA256   = 'A509567CE8F15324079B13FC30CF55B8897E5AD450F49A32C5A1F1ECC5EA84A5';
  PatchedSHA256    = 'F1F9A8E3C2F9843E134F69288E9579BD7DF54081039280EB8115EE42FD924EF9';

var
  AlreadyPatched: Boolean;
  TargetDir: String;

function RunHidden(const FileName, Params: String): Integer;
var
  R: Integer;
begin
  Log('RunHidden: ' + FileName + ' ' + Params);
  if not Exec(FileName, Params, '', SW_HIDE, ewWaitUntilTerminated, R) then
    R := -1;
  Result := R;
end;

procedure StopVMwareProcessesAndServices;
begin
  Log('StopVMwareProcessesAndServices: begin');
  // Close the UI/tray so no VMware module holds vmwarebase.dll open.
  RunHidden('taskkill.exe', '/F /IM vmware.exe /T');
  RunHidden('taskkill.exe', '/F /IM vmware-kvm.exe /T');
  RunHidden('taskkill.exe', '/F /IM vmware-tray.exe /T');
  // Stop the services in reverse dependency order (as the old stop.bat did).
  RunHidden('net.exe', 'stop VMUSBArbService /y');
  RunHidden('net.exe', 'stop "VMware NAT Service" /y');
  RunHidden('net.exe', 'stop VMnetDHCP /y');
  RunHidden('net.exe', 'stop VMAuthdService /y');
  Sleep(800);
end;

procedure StartVMwareServicesAndTray;
var
  R: Integer;
begin
  RunHidden('net.exe', 'start VMAuthdService');
  RunHidden('net.exe', 'start VMnetDHCP');
  RunHidden('net.exe', 'start "VMware NAT Service"');
  RunHidden('net.exe', 'start VMUSBArbService');
  if FileExists(ExpandConstant('{app}\vmware-tray.exe')) then
    Exec(ExpandConstant('{app}\vmware-tray.exe'), '', ExpandConstant('{app}'), SW_SHOWNORMAL, ewNoWait, R);
end;

function InitializeSetup(): Boolean;
var
  InstallDir, ExePath, DllPath, InstalledVersion, ProductVersion, Sha: String;
begin
  Result := False;
  AlreadyPatched := False;
  Log('InitializeSetup: begin');

  if not RegQueryStringValue(HKLM, 'SOFTWARE\VMware, Inc.\VMware Workstation', 'InstallPath', InstallDir) then
  begin
    MsgBox('未检测到已安装的 VMware Workstation Pro。' + #13#10 +
           '请先安装 VMware Workstation Pro 26H2 (26.5.0 build-{#PatchBuild}) 原版程序。',
           mbError, MB_OK);
    Exit;
  end;
  InstallDir := AddBackslash(RemoveBackslashUnlessRoot(InstallDir));
  TargetDir := InstallDir;

  ExePath := InstallDir + 'vmware.exe';
  DllPath := InstallDir + 'vmwarebase.dll';
  if not FileExists(ExePath) or not FileExists(DllPath) then
  begin
    MsgBox('在以下目录中找不到 VMware Workstation 主程序：' + #13#10 + InstallDir, mbError, MB_OK);
    Exit;
  end;

  if not GetVersionNumbersString(ExePath, InstalledVersion) then
  begin
    MsgBox('无法读取已安装的 VMware Workstation Pro 版本信息。', mbError, MB_OK);
    Exit;
  end;

  RegQueryStringValue(HKLM, 'SOFTWARE\VMware, Inc.\VMware Workstation', 'ProductVersion', ProductVersion);
  if (InstalledVersion <> SupportedVersion) or ((ProductVersion <> '') and (ProductVersion <> SupportedBuild)) then
  begin
    MsgBox('您的系统中安装的 VMware Workstation Pro 版本是 ' + InstalledVersion + '。' + #13#10 +
           '补丁程序支持的版本是 ' + SupportedVersion + ' (26H2 build-{#PatchBuild})。' + #13#10 +
           '请先安装正确版本的 VMware Workstation Pro 26H2 原版程序！',
           mbInformation, MB_OK);
    Exit;
  end;

  Sha := GetSHA256OfFile(DllPath);
  if CompareText(Sha, OfficialSHA256) = 0 then
    AlreadyPatched := False
  else if CompareText(Sha, PatchedSHA256) = 0 then
    AlreadyPatched := True
  else
  begin
    MsgBox('vmwarebase.dll 的校验值与受支持的 26H2 原版文件不一致。' + #13#10 +
           '该文件可能已被其他工具修改，或者安装的不是 build-{#PatchBuild}。' + #13#10 +
           '为避免损坏程序，补丁已停止。', mbError, MB_OK);
    Exit;
  end;

  Log('InitializeSetup: validation done, stopping VMware');
  StopVMwareProcessesAndServices;
  Log('InitializeSetup: returning True');
  Result := True;
end;

procedure InitializeWizard;
begin
  // Install into the directory reported by VMware's own registry key.
  WizardForm.DirEdit.Text := TargetDir;
end;

function ApplyBinaryPatch: Boolean;
var
  OrigDll, BackupDll, OldBackup, Xdelta, Vcdiff, OutputDll, Args: String;
  R: Integer;
begin
  Result := True;
  if AlreadyPatched then Exit;

  OrigDll   := AddBackslash(ExpandConstant('{app}')) + 'vmwarebase.dll';
  BackupDll := OrigDll + '.bak';
  OldBackup := BackupDll + '.26H1u1';
  Xdelta    := ExpandConstant('{tmp}\xdelta3_x86_64_win.exe');
  Vcdiff    := ExpandConstant('{tmp}\vmwarebase.dll.vcdiff');
  OutputDll := OrigDll + '.new';

  // Keep a pre-existing backup made by the old 26H1u1 patch instead of losing it.
  if FileExists(BackupDll) then
  begin
    if not FileExists(OldBackup) then
      RenameFile(BackupDll, OldBackup)
    else
      DeleteFile(BackupDll);
  end;

  if CompareText(GetSHA256OfFile(OrigDll), OfficialSHA256) <> 0 then
  begin
    MsgBox('补丁前校验 vmwarebase.dll 失败，未对文件做任何修改。', mbError, MB_OK);
    Result := False;
    Exit;
  end;

  if not RenameFile(OrigDll, BackupDll) then
  begin
    MsgBox('无法备份 vmwarebase.dll（可能仍有 VMware 进程占用该文件）。' + #13#10 +
           '请手动关闭 VMware Workstation 后重试。', mbError, MB_OK);
    Result := False;
    Exit;
  end;

  Args := '-d -f -s "' + BackupDll + '" "' + Vcdiff + '" "' + OrigDll + '"';
  R := RunHidden(Xdelta, Args);
  if (R <> 0) or (not FileExists(OrigDll)) or (CompareText(GetSHA256OfFile(OrigDll), PatchedSHA256) <> 0) then
  begin
    // Roll back to the untouched official DLL.
    if FileExists(OrigDll) then DeleteFile(OrigDll);
    RenameFile(BackupDll, OrigDll);
    MsgBox('向 vmwarebase.dll 应用二进制补丁失败，已恢复原版文件。', mbError, MB_OK);
    Result := False;
    Exit;
  end;

  if FileExists(OutputDll) then DeleteFile(OutputDll);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if not ApplyBinaryPatch then
      RaiseException('汉化补丁未能应用到 vmwarebase.dll，安装已中止。');
  end
  else if CurStep = ssDone then
  begin
#ifdef TESTBUILD
    // Automated test builds do not launch user-facing processes.
#else
    StartVMwareServicesAndTray;
#endif
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  // This patch intentionally registers no uninstaller; use vmwarebase.dll.bak to revert.
end;
