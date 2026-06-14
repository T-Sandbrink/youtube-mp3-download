; Inno Setup script for YouTube Watch Sync.
; Compile with: iscc installer\setup.iss
; Expects dist\YouTubeWatchSync\ to exist (produced by build.ps1).

#define MyAppName "YouTube Watch Sync"
#define MyAppVersion "0.4.0"
#define MyAppPublisher "T-Sandbrink"
#define MyAppExeName "YouTubeWatchSync.exe"

[Setup]
AppId={{F7A6E4B1-3D2C-4F1A-9E5B-72A38C6F1D4E}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\YouTube Watch Sync
DefaultGroupName=YouTube Watch Sync
DisableProgramGroupPage=yes
OutputDir=output
OutputBaseFilename=YouTubeWatchSync-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "dutch"; MessagesFile: "compiler:Languages\Dutch.isl"

[Tasks]
Name: "desktopicon"; Description: "Bureaubladsnelkoppeling aanmaken"; GroupDescription: "Snelkoppelingen:"; Flags: unchecked

[Files]
; PyInstaller --onedir output (one entry recursively pulls everything in)
Source: "..\dist\YouTubeWatchSync\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
