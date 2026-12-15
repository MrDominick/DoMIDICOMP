; Developer-only: compile this script using Inno Setup 6.
#ifndef PublishDir
  #define PublishDir "..\.build\publish\DoMIDICOMP"
#endif
#ifndef ReleaseDir
  #define ReleaseDir "..\release"
#endif
[Setup]
AppId={{BC759C42-CC31-45CF-972D-BC72D61E81B7}
AppName=DoMIDICOMP
AppVersion=0.18
AppPublisher=DoMIDICOMP
DefaultDirName={src}\DoMIDICOMP
DefaultGroupName=DoMIDICOMP
DisableProgramGroupPage=yes
DisableDirPage=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#ReleaseDir}
OutputBaseFilename=DoMIDICOMP_v0.18_Setup_x64
SetupIconFile=..\app\assets\pixel\app.ico
UninstallDisplayIcon={app}\DoMIDICOMP.exe
UninstallFilesDir={app}\uninstall
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
VersionInfoVersion=0.18.0.0
[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
[Files]
Source: "{#PublishDir}\*"; DestDir: "{app}"; Excludes: "portable.flag,config\*"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\DoMIDICOMP"; Filename: "{app}\DoMIDICOMP.exe"; WorkingDir: "{app}"
Name: "{group}\{cm:UninstallProgram,DoMIDICOMP}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\DoMIDICOMP"; Filename: "{app}\DoMIDICOMP.exe"; WorkingDir: "{app}"; Tasks: desktopicon
[Run]
Filename: "{app}\DoMIDICOMP.exe"; Description: "{cm:LaunchProgram,DoMIDICOMP}"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent
