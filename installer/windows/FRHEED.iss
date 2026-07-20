#ifndef AppVersion
  #error AppVersion must be supplied by package_windows_installer.ps1
#endif
#ifndef NumericVersion
  #error NumericVersion must be supplied by package_windows_installer.ps1
#endif
#ifndef SourceDir
  #error SourceDir must be supplied by package_windows_installer.ps1
#endif
#ifndef OutputDir
  #error OutputDir must be supplied by package_windows_installer.ps1
#endif

#define AppExeName "FRHEED.exe"

[Setup]
AppId={#AppId}
AppName={#ProductName}
AppVersion={#AppVersion}
AppVerName={#ProductName} {#AppVersion}
AppPublisher={#Publisher}
AppPublisherURL={#HomepageUrl}
AppSupportURL={#SupportUrl}
AppUpdatesURL={#UpdatesUrl}
AppContact={#SupportUrl}
AppComments={#Description}
AppCopyright={#CopyrightText}
DefaultDirName={autopf}\{#ProductName}
DefaultGroupName={#ProductName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir={#OutputDir}
OutputBaseFilename={#ProductName}-Setup-v{#AppVersion}-win-x64
SetupIconFile={#IconPath}
UninstallDisplayIcon={app}\{#AppExeName}
LicenseFile={#LicensePath}
InfoAfterFile={#InstallNotesPath}
AppReadmeFile={app}\INSTALL_NOTES.txt
Compression=lzma2/max
SolidCompression=yes
CompressionThreads=auto
WizardStyle=modern
SetupLogging=yes
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
UsePreviousGroup=yes
UsePreviousTasks=yes
AllowNoIcons=no
VersionInfoVersion={#NumericVersion}
VersionInfoTextVersion={#AppVersion}
VersionInfoProductVersion={#NumericVersion}
VersionInfoProductTextVersion={#AppVersion}
VersionInfoCompany={#Publisher}
VersionInfoDescription={#Description}
VersionInfoProductName={#ProductName}
VersionInfoCopyright={#CopyrightText}

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#InstallNotesPath}"; DestDir: "{app}"; DestName: "INSTALL_NOTES.txt"; Flags: ignoreversion
Source: "{#LicensePath}"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#ProductName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#AppExeName}"; Comment: "{#Description}"; AppUserModelID: "{#AppUserModelId}"
Name: "{autodesktop}\{#ProductName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#AppExeName}"; Comment: "{#Description}"; AppUserModelID: "{#AppUserModelId}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(ProductName, '&', '&&')}}"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent
