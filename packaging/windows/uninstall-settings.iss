; Only the Windows standard client uses this opt-in. Never follow paths from settings.json.
[CustomMessages]
zhcn.RemoveOptions=卸载职行助手
en.RemoveOptions=Uninstall CareerTask Agent
zhcn.RemoveSettings=清除个人设置(&P)
en.RemoveSettings=Clear &personal settings
zhcn.RemoveExplanation=默认保留设置。勾选后，卸载将清除本机保存的 API 密钥、模式、工作区路径、开发者设置和语言偏好。桌面版与 Web 工作台共用语言偏好。
en.RemoveExplanation=Settings are kept by default. Select this option to remove the locally saved API key, mode, workspace path, developer settings and language preference. The desktop app and Web workspace share this language preference.
zhcn.RemovePreserve=会话、求职档案、用量记录、日志和工作区文件都会保留。请先退出职行助手。
en.RemovePreserve=Chats, career profiles, usage history, logs and workspace files will be kept. Quit CareerTask before continuing.
zhcn.RemoveContinue=下一步(&N)
en.RemoveContinue=&Next
zhcn.RemoveCancel=取消
en.RemoveCancel=Cancel
zhcn.RemoveIncomplete=未能清除全部个人设置。请退出职行助手，检查个人数据目录中的 settings.json 和 language.txt。请勿删除整个目录。
en.RemoveIncomplete=Some settings could not be removed. Close CareerTask and check settings.json and language.txt in your data folder. Keep the rest of the folder.

[Code]
var
  ClearSettings: Boolean;

function ReadAttributes(FileName: String): Cardinal;
  external 'GetFileAttributesW@kernel32.dll stdcall';

function SettingsText(Form: TSetupForm; Key: String; Top: Integer): Integer;
var
  Text: TNewStaticText;
begin
  Text := TNewStaticText.Create(Form);
  Text.Parent := Form;
  Text.AutoSize := False;
  Text.WordWrap := True;
  Text.Left := ScaleX(20);
  Text.Top := Top;
  Text.Width := Form.ClientWidth - 2 * Text.Left;
  Text.Caption := CustomMessage(Key);
  Text.AdjustHeight;
  Result := Text.Top + Text.Height;
end;

function SettingsForm(var Choice: TNewCheckBox): TSetupForm;
var
  NextButton, CancelButton: TNewButton;
  Bottom, Width: Integer;
begin
#if Ver >= EncodeVer(6, 6, 0)
  Result := CreateCustomForm(ScaleX(440), ScaleY(240), True, True);
#else
  Result := CreateCustomForm;
  Result.ClientWidth := ScaleX(440);
#endif
  Result.Caption := CustomMessage('RemoveOptions');
  Choice := TNewCheckBox.Create(Result);
  Choice.Parent := Result;
  Choice.Left := ScaleX(20);
  Choice.Top := ScaleY(18);
  Choice.Width := Result.ClientWidth - 2 * Choice.Left;
  Choice.Height := ScaleY(22);
  Choice.Caption := CustomMessage('RemoveSettings');
  Choice.Checked := False;
  Bottom := SettingsText(Result, 'RemoveExplanation', Choice.Top + Choice.Height + ScaleY(8));
  Bottom := SettingsText(Result, 'RemovePreserve', Bottom + ScaleY(12));

  NextButton := TNewButton.Create(Result);
  NextButton.Parent := Result;
  NextButton.Caption := CustomMessage('RemoveContinue');
  NextButton.Default := True;
  NextButton.ModalResult := mrOk;
  CancelButton := TNewButton.Create(Result);
  CancelButton.Parent := Result;
  CancelButton.Caption := CustomMessage('RemoveCancel');
  CancelButton.Cancel := True;
  CancelButton.ModalResult := mrCancel;
  Width := Result.CalculateButtonWidth([NextButton.Caption, CancelButton.Caption]);
  CancelButton.SetBounds(Result.ClientWidth - Width - ScaleX(20),
    Bottom + ScaleY(20), Width, ScaleY(26));
  NextButton.SetBounds(CancelButton.Left - Width - ScaleX(8),
    CancelButton.Top, Width, CancelButton.Height);
  Result.ClientHeight := CancelButton.Top + CancelButton.Height + ScaleY(16);
  Result.ActiveControl := NextButton;
end;

function InitializeUninstall: Boolean;
var
  Form: TSetupForm;
  Choice: TNewCheckBox;
begin
  Result := True;
  ClearSettings := False;
  if UninstallSilent then Exit;
  Form := SettingsForm(Choice);
  try
    Result := Form.ShowModal = mrOk;
    ClearSettings := Result and Choice.Checked;
  finally
    Form.Free;
  end;
end;

function RemovePreference(const Path: String): Boolean;
var
  Attr: Cardinal;
begin
  Attr := ReadAttributes(Path);
  if Attr = $FFFFFFFF then begin
    Result := DLLGetLastError = 2;  { Already absent }
    Exit;
  end;
  { Never remove directories or reparse points, even if they look like a preference. }
  Result := (Attr and ($10 or $400)) = 0;
  if Result then Result := DeleteFile(Path);
end;

function RemovePreferences(const Directory: String): Boolean;
var
  Attr: Cardinal;
  SettingsRemoved, LanguageRemoved: Boolean;
begin
  Attr := ReadAttributes(Directory);
  if Attr = $FFFFFFFF then begin
    Result := DLLGetLastError = 2;
    Exit;
  end;
  Result := (Attr and ($10 or $400)) = $10;
  if not Result then Exit;
  SettingsRemoved := RemovePreference(Directory + '\settings.json');
  LanguageRemoved := RemovePreference(Directory + '\language.txt');
  Result := SettingsRemoved and LanguageRemoved;
end;

function ApplyUninstallChoice(Step: TUninstallStep; Silent, Selected: Boolean;
  const ProgramFile, Directory: String): Boolean;
begin
  { The standard confirmation happens after InitializeUninstall. Never delete on Cancel. }
  Result := True;
  if (Step <> usPostUninstall) or Silent or not Selected then Exit;
  Result := not FileExists(ProgramFile);
  if Result then Result := RemovePreferences(Directory);
end;
