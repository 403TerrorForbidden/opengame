#ifndef AppVersion
  #define AppVersion "1.0.4"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\DetectiveGame"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist"
#endif

[Setup]
AppId={{6BC558C8-BD8A-4DBD-9E74-C737A93CE6A2}
AppName=Свидетели Колобка — Совхоз «Заря-12»
AppVersion={#AppVersion}
AppPublisher=Zarya-12
DefaultDirName={autopf}\Zarya-12
DefaultGroupName=Свидетели Колобка
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
UninstallDisplayIcon={app}\DetectiveGame.exe
OutputDir={#OutputDir}
OutputBaseFilename=setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительные ярлыки:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Свидетели Колобка"; Filename: "{app}\DetectiveGame.exe"
Name: "{autodesktop}\Свидетели Колобка"; Filename: "{app}\DetectiveGame.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\DetectiveGame.exe"; Description: "Запустить игру"; Flags: postinstall nowait skipifsilent
