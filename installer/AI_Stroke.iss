#define MyAppName "AI Stroke"
#define MyAppVersion "0.1.1"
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
var
  RuntimePage: TOutputMarqueeProgressWizardPage;

procedure InitializeWizard;
begin
  RuntimePage := CreateOutputMarqueeProgressPage('Installing dependencies',
    'AI Stroke is preparing the Python environment before installing the models.');
end;

procedure RuntimeOutput(const Line: String; const Error, FirstLine: Boolean);
begin
  Log(Line);
  if not Error and (Pos('SETUP: ', Line) = 1) then
    RuntimePage.SetText('Installing dependencies', Copy(Line, 8, Length(Line)));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  RuntimeRoot, Script, Args, SetupLog: String;
  ResultCode: Integer;
begin
  Result := '';
  RuntimeRoot := ExpandConstant('{localappdata}\AI_Stroke\runtimes\{#RuntimeKey}');
  if FileExists(RuntimeRoot + '\ready.txt') and FileExists(RuntimeRoot + '\Scripts\pythonw.exe') then
    Exit;

  SetupLog := ExpandConstant('{localappdata}\AI_Stroke\logs\setup.log');
  RuntimePage.SetText('Installing dependencies', 'Keep this window open. Downloads can take several minutes.');
  RuntimePage.Show;
  try
    try
      RuntimePage.Animate;
      ExtractTemporaryFile('runtime.ps1');
      ExtractTemporaryFile('requirements-windows.txt');
      Script := ExpandConstant('{tmp}\runtime.ps1');
      Args := '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + Script +
        '" -RuntimeRoot "' + RuntimeRoot + '"';
      if not ExecAndLogOutput(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
        Args, ExpandConstant('{tmp}'), SW_SHOWNORMAL, ewWaitUntilTerminated, ResultCode, @RuntimeOutput) then
        Result := 'Windows could not start dependency setup.'
      else if (ResultCode <> 0) or not FileExists(RuntimeRoot + '\ready.txt') or
        not FileExists(RuntimeRoot + '\Scripts\pythonw.exe') then
        Result := 'Dependency setup did not complete. Check your connection and run setup again.';
    except
      Log(GetExceptionMessage);
      Result := 'Dependency setup could not complete.';
    end;
  finally
    RuntimePage.Hide;
  end;
  if Result <> '' then
    Result := Result + #13#10 + #13#10 + 'Setup log: ' + SetupLog;
end;
