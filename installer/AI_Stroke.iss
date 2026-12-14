#define MyAppName "AI Stroke"
#define MyAppVersion "0.1.2"
#define MyAppPublisher "AI Stroke Research"
#define MyAppExeName "AI_Stroke.exe"

[Setup]
AppId={{B86AC0C0-38D8-4D09-B0D4-DC5E33B627B7}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
VersionInfoVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\AI Stroke
DefaultGroupName={#MyAppName}
OutputDir=..\dist\installer
OutputBaseFilename=AI_Stroke_Setup_{#MyAppVersion}_x64_Online
Compression=lzma2/ultra64
SolidCompression=yes
DiskSpanning=no
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
PrivilegesRequired=lowest
SetupIconFile=..\assets\AI_Stroke_Sagittal.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
WizardStyle=modern

[Files]
Source: "runtime.ps1"; Flags: dontcopy
Source: "requirements-windows.txt"; Flags: dontcopy
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[Code]
const
  DependencyShare = 80;

var
  OverallGauge: TNewProgressBar;
  ProgressLabel: TNewStaticText;
  StartedAt: Cardinal;
  OverallPercent, FileStart: Integer;
  FilesStarted: Boolean;

function GetTickCount: Cardinal;
  external 'GetTickCount@kernel32.dll stdcall';

procedure InitializeWizard;
var
  Original: TNewProgressBar;
begin
  Original := WizardForm.ProgressGauge;
  OverallGauge := TNewProgressBar.Create(WizardForm);
  OverallGauge.Parent := Original.Parent;
  OverallGauge.SetBounds(Original.Left, Original.Top, Original.Width, Original.Height);
  OverallGauge.Max := 100;
  ProgressLabel := TNewStaticText.Create(WizardForm);
  ProgressLabel.Parent := Original.Parent;
  ProgressLabel.Left := Original.Left;
  ProgressLabel.Top := Original.Top + Original.Height + ScaleY(8);
  ProgressLabel.Width := Original.Width;
end;

procedure SetOverallProgress(Percent: Integer);
var
  SecondsElapsed, Remaining: Integer;
  Status: String;
begin
  if Percent > OverallPercent then
    OverallPercent := Percent;
  OverallGauge.Position := OverallPercent;
  SecondsElapsed := (GetTickCount - StartedAt) div 1000;
  Status := IntToStr(OverallPercent) + '%';
  if OverallPercent = 100 then
    Status := Status + ' | Complete'
  else if (SecondsElapsed >= 5) and (OverallPercent >= 5) then begin
    Remaining := (SecondsElapsed * (100 - OverallPercent)) div OverallPercent;
    if Remaining < 60 then
      Status := Status + ' | About ' + IntToStr(Remaining) + ' s remaining'
    else
      Status := Status + ' | About ' + IntToStr((Remaining + 59) div 60) + ' min remaining';
  end
  else
    Status := Status + ' | Estimating time remaining...';
  ProgressLabel.Caption := Status;
end;

procedure RuntimeOutput(const Line: String; const Error, FirstLine: Boolean);
var
  Percent: Integer;
begin
  Log(Line);
  if Error then
    Exit;
  if Pos('SETUP: ', Line) = 1 then
    WizardForm.FilenameLabel.Caption := Copy(Line, 8, Length(Line))
  else if Pos('SETUP_PROGRESS: ', Line) = 1 then begin
    Percent := StrToIntDef(Copy(Line, 17, Length(Line)), 0);
    if (Percent >= 0) and (Percent <= DependencyShare) then
      SetOverallProgress(Percent);
  end;
end;

procedure InstallDependencies;
var
  RuntimeRoot, Script, Args, SetupLog: String;
  ResultCode: Integer;
begin
  RuntimeRoot := ExpandConstant('{localappdata}\AI_Stroke\runtimes\{#RuntimeKey}');
  if FileExists(RuntimeRoot + '\ready.txt') and FileExists(RuntimeRoot + '\Scripts\pythonw.exe') then
    Exit;

  FileStart := DependencyShare;
  SetupLog := ExpandConstant('{localappdata}\AI_Stroke\logs\setup.log');
  WizardForm.StatusLabel.Caption := 'Installing dependencies...';
  WizardForm.FilenameLabel.Caption := 'Checking Python and Microsoft runtimes...';
  WizardForm.CancelButton.Enabled := False;
  try
    ExtractTemporaryFile('runtime.ps1');
    ExtractTemporaryFile('requirements-windows.txt');
    Script := ExpandConstant('{tmp}\runtime.ps1');
    Args := '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + Script +
      '" -RuntimeRoot "' + RuntimeRoot + '"';
    if not ExecAndLogOutput(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
      Args, ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, ResultCode, @RuntimeOutput) then
      RaiseException('Windows could not start dependency setup.' + #13#10 + SetupLog);
    if (ResultCode <> 0) or not FileExists(RuntimeRoot + '\ready.txt') or
      not FileExists(RuntimeRoot + '\Scripts\pythonw.exe') then
      RaiseException('Dependency setup did not complete. Run Setup again after checking the log.' + #13#10 + SetupLog);
    SetOverallProgress(FileStart);
  finally
    WizardForm.CancelButton.Enabled := True;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then begin
    StartedAt := GetTickCount;
    WizardForm.ProgressGauge.Visible := False;
    SetOverallProgress(0);
    InstallDependencies;
    FilesStarted := True;
  end
  else if CurStep = ssPostInstall then
    SetOverallProgress(100);
end;

procedure CurInstallProgressChanged(CurProgress, MaxProgress: Integer);
var
  Percent: Integer;
begin
  if FilesStarted and (MaxProgress > 0) then begin
    Percent := FileStart + Integer((Int64(CurProgress) * (100 - FileStart)) div MaxProgress);
    if Percent > 99 then
      Percent := 99;
    SetOverallProgress(Percent);
  end;
end;
