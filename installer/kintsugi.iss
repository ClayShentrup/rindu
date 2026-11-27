; Inno Setup script for the Windows installer (built by CI)
#define AppVer GetEnv("KINTSUGI_VERSION")
[Setup]
AppName=Kintsugi
AppVersion={#AppVer}
AppPublisher=Kintsugi
AppPublisherURL=https://github.com/ClayShentrup/kintsugi
DefaultDirName={autopf}\Kintsugi
DefaultGroupName=Kintsugi
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=Kintsugi-Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
WizardStyle=modern
LicenseFile=..\LICENSE
UninstallDisplayName=Kintsugi

[Files]
Source: "..\build\Kintsugi_artefacts\Release\VST3\Kintsugi.vst3\*"; DestDir: "{commoncf64}\VST3\Kintsugi.vst3"; Flags: recursesubdirs ignoreversion
Source: "..\build\Kintsugi_artefacts\Release\CLAP\Kintsugi.clap"; DestDir: "{commoncf64}\CLAP"; Flags: ignoreversion
Source: "..\build\Kintsugi_artefacts\Release\Standalone\Kintsugi.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Kintsugi"; Filename: "{app}\Kintsugi.exe"
