; Compile with ISCC /O<temporary-directory> test-uninstall.iss.
; Run the resulting fixture with /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LANG=zhcn or /LANG=en.
; No installation, registration, shortcuts, application profile or visible form.
[Setup]
AppName=CareerTask settings check
AppVersion=1.0
CreateAppDir=no
Uninstallable=no
PrivilegesRequired=lowest
CloseApplications=no
OutputBaseFilename=settings-check
WizardStyle=modern

[Languages]
Name: "zhcn"; MessagesFile: "compiler:Default.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

#include "uninstall-settings.iss"

function InitializeSetup: Boolean;
begin
  Result := WizardSilent;
end;

procedure Require(OK: Boolean; Reason: String);
begin
  if not OK then RaiseException(Reason);
end;

function GetCustomSetupExitCode: Integer;
var
  Directory, Settings, Language, Binary: String;
  Form: TSetupForm;
  Choice: TNewCheckBox;
  Keep: TArrayOfString;
  I: Integer;
begin
  Result := 1;
  Directory := ExpandConstant('{tmp}\profile');
  Settings := Directory + '\settings.json';
  Language := Directory + '\language.txt';
  Binary := ExpandConstant('{tmp}\program.exe');
  Form := SettingsForm(Choice);
  try
    Require(not Choice.Checked, 'Unexpected opt-in');
    Require(Choice.Caption = CustomMessage('RemoveSettings'), 'Missing caption');
    Require(Form.ActiveControl <> Choice, 'Space must not select cleanup by default');
    Require(ForceDirectories(Directory + '\workspaces\example'), 'Profile');
    Require(SaveStringToFile(Settings, '{}', False), 'Settings');
    Require(SaveStringToFile(Language, 'en', False), 'Language');
    Keep := ['workspaces\example\resume.txt', 'usage.sqlite3', 'notes.txt', 'settings.json.bak'];
    for I := 0 to GetArrayLength(Keep) - 1 do
      Require(SaveStringToFile(Directory + '\' + Keep[I], 'keep', False), 'Sentinel');

    Require(ApplyUninstallChoice(usPostUninstall, False, Choice.Checked, Binary, Directory), 'Default');
    Choice.Checked := True;
    Require(ApplyUninstallChoice(usUninstall, False, Choice.Checked, Binary, Directory), 'Premature');
    Require(ApplyUninstallChoice(usPostUninstall, True, Choice.Checked, Binary, Directory), 'Silent');
    Require(SaveStringToFile(Binary, 'still installed', False), 'Program');
    Require(not ApplyUninstallChoice(usPostUninstall, False, Choice.Checked, Binary, Directory),
      'Incomplete uninstall must keep preferences');
    Require(FileExists(Settings) and FileExists(Language), 'Unexpected deletion');
    Require(DeleteFile(Binary), 'Fixture program');

    Require(ApplyUninstallChoice(usPostUninstall, False, Choice.Checked, Binary, Directory), 'Opt-in');
    Require(not FileExists(Settings) and not FileExists(Language), 'Settings remain');
    Require(RemovePreferences(Directory), 'Already absent');
    for I := 0 to GetArrayLength(Keep) - 1 do
      Require(FileExists(Directory + '\' + Keep[I]), 'Lost user data');
    Require(ForceDirectories(Settings), 'Settings as directory');
    Require(not RemovePreferences(Directory) and DirExists(Settings), 'Directory removed');
    Log('Verified optional settings cleanup: ' + ActiveLanguage);
    Result := 0;
  finally
    Form.Free;
  end;
end;
