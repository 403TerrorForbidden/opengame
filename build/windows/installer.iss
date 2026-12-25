#ifndef AppVersion
  #define AppVersion "1.0.5"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\DetectiveGame"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist"
#endif

[Setup]
AppId={{6BC558C8-BD8A-4DBD-9E74-C737A93CE6A2}
AppName=Первый хлеб
AppVersion={#AppVersion}
AppPublisher=Zarya-12
DefaultDirName={autopf}\Zarya-12
DefaultGroupName=Первый хлеб
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
UninstallDisplayIcon={app}\DetectiveGame.exe
SetupIconFile={#OutputDir}\icon.ico
OutputDir={#OutputDir}
OutputBaseFilename=setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Messages]
WelcomeLabel1=Приветствуем вас, следователь!
WelcomeLabel2=Установка игры «Первый хлеб».|Любые сходства с реальными людьми и событиями случайны.

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительные ярлыки:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Первый хлеб"; Filename: "{app}\DetectiveGame.exe"; IconFilename: "{app}\DetectiveGame.exe"
Name: "{autodesktop}\Первый хлеб"; Filename: "{app}\DetectiveGame.exe"; IconFilename: "{app}\DetectiveGame.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\DetectiveGame.exe"; Description: "Запустить «Первый хлеб»"; Flags: postinstall nowait skipifsilent
