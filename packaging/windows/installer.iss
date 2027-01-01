#ifndef ProductVersion
  #error "Use build.ps1 to supply ProductVersion"
#endif
#ifndef BundleDir
  #error "Use build.ps1 to supply BundleDir"
#endif
#ifndef TargetArch
  #error "Use build.ps1 to supply TargetArch"
#endif
#if TargetArch == "arm64"
  #define SystemArch "arm64"
  #define Suffix "-arm64"
#elif TargetArch == "x64"
  #define SystemArch "x64compatible"
  #define Suffix ""
#else
  #error "Expected x64 or arm64"
#endif
#define EnglishName "CareerTask Agent"
#define ProductName "职行助手 CareerTask Agent"
#define ProductExe "CareerTask.exe"

[Setup]
AppId={{A04B7830-F937-4C57-B0ED-96F2C3B761DD}
AppName={cm:DisplayName}
AppVersion={#ProductVersion}
AppVerName={cm:DisplayName} {#ProductVersion}
AppPublisher=YufeiWang-cn
AppPublisherURL=https://github.com/YufeiWang-cn/career-task-agent
AppUpdatesURL=https://github.com/YufeiWang-cn/career-task-agent/releases
VersionInfoVersion={#ProductVersion}.0
VersionInfoCompany=YufeiWang-cn
VersionInfoProductName={#ProductName}
VersionInfoDescription={#ProductName} 安装程序
DefaultDirName={localappdata}\Programs\CareerTask
UsePreviousAppDir=yes
PrivilegesRequired=lowest
ArchitecturesAllowed={#SystemArch}
ArchitecturesInstallIn64BitMode={#SystemArch}
MinVersion=10.0.17763
DisableWelcomePage=no
ShowLanguageDialog=yes
AllowNoIcons=yes
DisableProgramGroupPage=yes
WizardStyle=modern
SetupIconFile=CareerTask.ico
UninstallDisplayIcon={app}\{#ProductExe}
OutputBaseFilename=CareerTask-Setup-{#ProductVersion}{#Suffix}
OutputDir=..\..\dist
Compression=lzma2/normal
SolidCompression=yes
RestartApplications=no

#include "messages.iss"

[Messages]
zhcn.WelcomeLabel1=欢迎安装 [name]
zhcn.WelcomeLabel2=即将在当前用户账户中安装 [name/ver]（{#TargetArch}）。%n%n升级前请先保存工作并退出正在运行的职行助手。
zhcn.ConfirmUninstall=确认卸载 %1？会话、求职档案和工作区文件将保留。
zhcn.UninstalledAll=%1 已卸载。会话、求职档案和工作区文件已保留。
en.WelcomeLabel2=Install [name/ver] ({#TargetArch}) for this user.%n%nBefore upgrading, save your work and close CareerTask Agent.
en.ConfirmUninstall=Remove %1? Chats, career profiles and workspace files will be kept.
en.UninstalledAll=%1 has been removed. Chats, career profiles and workspace files have been kept.

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopShortcut}"

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\{#ProductName}"; Filename: "{app}\{#ProductExe}"; WorkingDir: "{app}"; Check: not WizardNoIcons
Name: "{userdesktop}\{#ProductName}"; Filename: "{app}\{#ProductExe}"; WorkingDir: "{app}"; Tasks: desktopicon; Check: not WizardNoIcons

[Run]
Filename: "{app}\{#ProductExe}"; Description: "{cm:Launch}"; Flags: nowait postinstall skipifsilent

#include "uninstall-settings.iss"

procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if not ApplyUninstallChoice(Step, UninstallSilent, ClearSettings,
    ExpandConstant('{app}\{#ProductExe}'), ExpandConstant('{localappdata}\CareerTask')) then
    MsgBox(CustomMessage('RemoveIncomplete'), mbError, MB_OK);
end;
