#ifndef ProductVersion
  #error "Use build.ps1 to supply ProductVersion"
#endif
#ifndef BundleDir
  #error "Use build.ps1 to supply BundleDir"
#endif
#define ProductName "职行助手兼容版 CareerTask Legacy"
#define ProductExe "CareerTaskLegacy.exe"

[Setup]
AppId={{BC612017-F88E-4C75-A6B2-E1B713274438}
AppName={#ProductName}
AppVersion={#ProductVersion}
AppVerName={#ProductName} {#ProductVersion}
AppPublisher=YufeiWang-cn
AppPublisherURL=https://github.com/YufeiWang-cn/career-task-agent
AppUpdatesURL=https://github.com/YufeiWang-cn/career-task-agent/releases
VersionInfoVersion={#ProductVersion}.0
VersionInfoCompany=YufeiWang-cn
VersionInfoDescription={#ProductName} 实验版安装程序
DefaultDirName={localappdata}\Programs\CareerTaskLegacy
UsePreviousAppDir=yes
PrivilegesRequired=lowest
MinVersion=6.1sp1
DisableWelcomePage=no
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

[Languages]
Name: "zhcn"; MessagesFile: "compiler:Default.isl"

[LangOptions]
LanguageName=简体中文
LanguageID=$0804

[Messages]
SetupWindowTitle=%1 安装程序
WelcomeLabel1=[name]（实验性）
WelcomeLabel2=即将在当前用户账户中安装 [name/ver]。%n%n这是独立的实验兼容版，需要 Windows 7 SP1 或更新系统及 .NET Framework 4.8。未在 Windows 7 实机验证。%n%n支持求职与通用对话，不含工具执行和档案管理。请勿在不受信任的系统上输入密钥或敏感信息。
ClickNext=单击“下一步”继续，或单击“取消”退出。
ButtonBack=上一步(&B)
ButtonNext=下一步(&N)
ButtonInstall=安装(&I)
ButtonOK=确定
ButtonCancel=取消
ButtonYes=是(&Y)
ButtonNo=否(&N)
ButtonFinish=完成(&F)
ButtonBrowse=浏览(&B)…
ButtonWizardBrowse=浏览(&R)…
ButtonNewFolder=新建文件夹(&M)
WizardSelectDir=选择安装位置
SelectDirDesc=请选择 [name] 的安装位置。
SelectDirLabel3=安装程序将把 [name] 安装到以下文件夹。
SelectDirBrowseLabel=单击“下一步”继续，或单击“浏览”选择其他文件夹。
DiskSpaceGBLabel=至少需要 [gb] GB 可用空间。
DiskSpaceMBLabel=至少需要 [mb] MB 可用空间。
WizardSelectTasks=选择快捷方式
SelectTasksDesc=请选择需要创建的快捷方式。
SelectTasksLabel2=安装 [name] 时将创建开始菜单快捷方式。你也可以在桌面创建快捷方式。
WizardReady=准备安装
ReadyLabel1=已准备好安装 [name]。
ReadyLabel2a=单击“安装”继续，或单击“上一步”修改设置。
ReadyLabel2b=单击“安装”继续。
ReadyMemoDir=安装位置
ReadyMemoTasks=附加任务
WizardPreparing=正在准备安装
PreparingDesc=正在准备安装 [name]。
WizardInstalling=正在安装
InstallingLabel=正在安装 [name]，请稍候。
StatusClosingApplications=正在关闭应用…
StatusCreateDirs=正在创建文件夹…
StatusExtractFiles=正在解压文件…
StatusCreateIcons=正在创建快捷方式…
StatusCreateRegistryEntries=正在登记应用…
StatusSavingUninstall=正在保存卸载信息…
StatusRunProgram=正在完成安装…
FinishedHeadingLabel=[name] 安装完成
FinishedLabel=可以通过开始菜单中的快捷方式启动 [name]。
FinishedLabelNoIcons=[name] 已安装完成。
ExitSetupTitle=退出安装
ExitSetupMessage=安装尚未完成。现在退出将取消安装。%n%n确认退出吗？
UninstallAppTitle=卸载
UninstallAppFullTitle=卸载 %1
ConfirmUninstall=确认卸载 %1？不会卸载职行助手标准版。
WizardUninstalling=正在卸载
StatusUninstalling=正在卸载 %1…
UninstallStatusLabel=正在卸载 %1，请稍候。
UninstalledAll=%1 已卸载。
UninstalledMost=%1 已卸载。部分文件仍保留，请稍后检查。

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"

[Files]
Source: "{#BundleDir}\{#ProductExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\{#ProductName}"; Filename: "{app}\{#ProductExe}"; WorkingDir: "{app}"; Check: not WizardNoIcons
Name: "{userdesktop}\{#ProductName}"; Filename: "{app}\{#ProductExe}"; WorkingDir: "{app}"; Tasks: desktopicon; Check: not WizardNoIcons

[Run]
Filename: "{app}\{#ProductExe}"; Description: "启动{#ProductName}"; Flags: nowait postinstall skipifsilent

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
      if MsgBox('需要 Microsoft .NET Framework 4.8。请先安装运行时，再重新运行安装包。' + #13#10 + '是否打开微软官网下载页？', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        ShellExec('open', 'https://dotnet.microsoft.com/en-us/download/dotnet-framework/net48', '', '', SW_SHOWNORMAL, ewNoWait, Err);
    end;
  end;
end;
