; ClinAssist AI - Windows installer (Inno Setup 6). Build with build_installer.bat.
; Per-user install (no admin), then runs setup_ai.ps1 to install Ollama + the medical model.

#ifndef AppVersion
  #define AppVersion "1.3.0"
#endif

[Setup]
AppId={{6B0C8F3E-3B1C-4E7A-9C4E-1A2B3C4D5E6F}
AppName=ClinAssist AI
AppVersion={#AppVersion}
AppVerName=ClinAssist AI {#AppVersion}
AppPublisher=ClinAssist AI
DefaultDirName={localappdata}\Programs\ClinAssistAI
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableWelcomePage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=ClinAssistAI-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
InfoBeforeFile=DISCLAIMER.txt
UninstallDisplayName=ClinAssist AI
UninstallDisplayIcon={app}\ClinicalAIAssistant.exe
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Files]
Source: "..\dist\ClinicalAIAssistant\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "setup_ai.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "DISCLAIMER.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userdesktop}\ClinAssist AI"; Filename: "{app}\ClinicalAIAssistant.exe"; WorkingDir: "{app}"
Name: "{userprograms}\ClinAssist AI"; Filename: "{app}\ClinicalAIAssistant.exe"; WorkingDir: "{app}"
Name: "{userprograms}\ClinAssist AI - Repair AI setup"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\setup_ai.ps1"""; WorkingDir: "{app}"

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\setup_ai.ps1"""; StatusMsg: "Setting up the offline medical AI (this can take 10-60 minutes)..."; Flags: waituntilterminated
Filename: "{app}\ClinicalAIAssistant.exe"; Description: "Open ClinAssist AI now"; WorkingDir: "{app}"; Flags: postinstall nowait skipifsilent

; Patient data in %LOCALAPPDATA%\ClinAssistAI is deliberately NOT removed on uninstall.
