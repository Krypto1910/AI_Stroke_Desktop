#define MyAppName "AI Stroke"
#define MyAppVersion "0.1.0"
#define MyAppPublisher "AI Stroke Research"
#define MyAppExeName "AI_Stroke.exe"

[Setup]
AppId={{B86AC0C0-38D8-4D09-B0D4-DC5E33B627B7}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\AI Stroke
DefaultGroupName={#MyAppName}
OutputDir=..\dist\installer
OutputBaseFilename=AI_Stroke_Setup_{#MyAppVersion}_x64
Compression=lzma2/ultra64
SolidCompression=yes
DiskSpanning=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
#if FileExists("..\assets\AI_Stroke.ico")
SetupIconFile=..\assets\AI_Stroke.ico
#endif
UninstallDisplayIcon={app}\{#MyAppExeName}
WizardStyle=modern

[Files]
Source: "..\dist\AI_Stroke\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent
