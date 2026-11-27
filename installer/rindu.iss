; Inno Setup script for the Windows installer (built by CI)
#define AppVer GetEnv("RINDU_VERSION")
[Setup]
AppName=Rindu
AppVersion={#AppVer}
AppPublisher=Rindu
AppPublisherURL=https://github.com/ClayShentrup/rindu
DefaultDirName={autopf}\Rindu
DefaultGroupName=Rindu
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=Rindu-Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
WizardStyle=modern
LicenseFile=..\LICENSE
UninstallDisplayName=Rindu

[Files]
Source: "..\build\Rindu_artefacts\Release\VST3\Rindu.vst3\*"; DestDir: "{commoncf64}\VST3\Rindu.vst3"; Flags: recursesubdirs ignoreversion
Source: "..\build\Rindu_artefacts\Release\CLAP\Rindu.clap"; DestDir: "{commoncf64}\CLAP"; Flags: ignoreversion
Source: "..\build\Rindu_artefacts\Release\Standalone\Rindu.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Rindu"; Filename: "{app}\Rindu.exe"
