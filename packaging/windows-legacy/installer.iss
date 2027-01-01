#ifndef ProductVersion
  #error "Use build.ps1 to supply ProductVersion"
#endif
#ifndef BundleDir
  #error "Use build.ps1 to supply BundleDir"
#endif
#define ProductName "职行助手兼容版 CareerTask Legacy"
#define EnglishName "CareerTask Legacy"
#define ProductExe "CareerTaskLegacy.exe"

[Setup]
AppId={{BC612017-F88E-4C75-A6B2-E1B713274438}
AppName={cm:DisplayName}
AppVersion={#ProductVersion}
AppVerName={cm:DisplayName} {#ProductVersion}
AppPublisher=YufeiWang-cn
AppPublisherURL=https://github.com/YufeiWang-cn/career-task-agent
AppUpdatesURL=https://github.com/YufeiWang-cn/career-task-agent/releases
VersionInfoVersion={#ProductVersion}.0
VersionInfoCompany=YufeiWang-cn
VersionInfoProductName={#ProductName}
VersionInfoDescription={#ProductName} 实验版安装程序
DefaultDirName={localappdata}\Programs\CareerTaskLegacy
UsePreviousAppDir=yes
PrivilegesRequired=lowest
MinVersion=6.1sp1
DisableWelcomePage=no
ShowLanguageDialog=yes
AllowNoIcons=yes
DisableProgramGroupPage=yes
WizardStyle=modern
SetupIconFile=..\windows\CareerTask.ico
UninstallDisplayIcon={app}\{#ProductExe}
OutputBaseFilename=CareerTask-Legacy-Setup-{#ProductVersion}
OutputDir={#BundleDir}
Compression=lzma2/normal
SolidCompression=yes
RestartApplications=no

#include "..\windows\messages.iss"

[Messages]
zhcn.WelcomeLabel1=[name]（实验性）
zhcn.WelcomeLabel2=即将在当前用户账户中安装 [name/ver]。%n%n这是独立的实验兼容版，需要 Windows 7 SP1 或更新系统及 .NET Framework 4.8。未在 Windows 7 实机验证。%n%n支持求职与通用对话，不含工具执行和档案管理。请勿在不受信任的系统上输入密钥或敏感信息。
zhcn.ConfirmUninstall=确认卸载 %1？不会卸载职行助手标准版。
zhcn.UninstalledAll=%1 已卸载。语言选择已保留。
en.WelcomeLabel1=CareerTask Legacy (experimental)
en.WelcomeLabel2=Install CareerTask Legacy {#ProductVersion} for this user.%n%nThis separate experimental edition requires Windows 7 SP1 or later and .NET Framework 4.8. It has not been tested on a Windows 7 machine.%n%nIt offers career and general chat without tools or profile management. Do not enter keys or sensitive data on untrusted systems.
en.ConfirmUninstall=Remove %1? The standard edition will be left intact.
en.UninstalledAll=%1 has been removed. Your language setting is retained.

[CustomMessages]
zhcn.FrameworkRequired=需要 Microsoft .NET Framework 4.8。请先安装运行时，再重新运行安装包。%n是否打开微软官网下载页？
en.FrameworkRequired=Install Microsoft .NET Framework 4.8 first, then run this installer again.%nOpen the official Microsoft download page?

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopShortcut}"

[Files]
Source: "{#BundleDir}\{#ProductExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\{#ProductName}"; Filename: "{app}\{#ProductExe}"; WorkingDir: "{app}"; Check: not WizardNoIcons
Name: "{userdesktop}\{#ProductName}"; Filename: "{app}\{#ProductExe}"; WorkingDir: "{app}"; Tasks: desktopicon; Check: not WizardNoIcons

[Run]
Filename: "{app}\{#ProductExe}"; Description: "{cm:Launch}"; Flags: nowait postinstall skipifsilent

[Code]
function InitializeSetup(): Boolean;
var
  Err: Integer;
begin
  Result := IsDotNetInstalled(net48, 0);
  if not Result then
  begin
    if not WizardSilent then
    begin
      if MsgBox(CustomMessage('FrameworkRequired'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        ShellExec('open', 'https://dotnet.microsoft.com/en-us/download/dotnet-framework/net48', '', '', SW_SHOWNORMAL, ewNoWait, Err);
    end;
  end;
end;
