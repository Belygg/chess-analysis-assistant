; Inno Setup script for ChessAssistantSetup.exe. Run packaging\build.ps1, which passes these:
;   /DBuildDir=...      folder with dist\ChessAssistant\ and config.toml (the installed version)
;   /DStockfishExe=...  Stockfish .exe to bundle
;   /DStockfishLicense=... its GPL license text (Copying.txt), shipped next to it
;   /DAppVersion=...

#define AppName "Chess Assistant"

[Setup]
AppId={{6F1C2B9E-3D47-4F2A-9C61-CA55E5A1B7D2}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Chess Assistant
; Per-user install: no admin rights needed, and the app can write its data folder next to itself.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Chess Assistant
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir={#BuildDir}
OutputBaseFilename=ChessAssistantSetup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
InfoBeforeFile=README_installed.txt
UninstallDisplayIcon={app}\ChessAssistant.exe

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"
Name: "ollama"; Description: "Download and install Ollama for AI explanations (about 1-2 GB; the app later downloads a 5 GB AI model)"; Check: not OllamaInstalled

[Files]
Source: "{#BuildDir}\dist\ChessAssistant\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
; Keep the user's own settings when installing a newer version over an old one.
Source: "{#BuildDir}\config.toml"; DestDir: "{app}"; Flags: onlyifdoesntexist
Source: "{#StockfishExe}"; DestDir: "{app}\stockfish"; DestName: "stockfish.exe"; Flags: ignoreversion
Source: "{#StockfishLicense}"; DestDir: "{app}\stockfish"; DestName: "Stockfish license (GPL).txt"
Source: "README_installed.txt"; DestDir: "{app}"; DestName: "README.txt"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\ChessAssistant.exe"; WorkingDir: "{app}"
Name: "{group}\Read me"; Filename: "{app}\README.txt"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\ChessAssistant.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{tmp}\OllamaSetup.exe"; StatusMsg: "Installing Ollama (follow its window)..."; Tasks: ollama; Flags: waituntilterminated skipifdoesntexist
Filename: "{app}\ChessAssistant.exe"; Description: "Start {#AppName} now"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; Learned pieces, the explanation cache and the log.
Type: filesandordirs; Name: "{app}\data"

[Code]
var
  DownloadPage: TDownloadWizardPage;

function OllamaInstalled: Boolean;
begin
  Result := FileExists(ExpandConstant('{localappdata}\Programs\Ollama\ollama.exe'));
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage('Downloading Ollama', 'This can take a few minutes.', nil);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = wpReady) and WizardIsTaskSelected('ollama') then
  begin
    DownloadPage.Clear;
    DownloadPage.Add('https://ollama.com/download/OllamaSetup.exe', 'OllamaSetup.exe', '');
    DownloadPage.Show;
    try
      try
        DownloadPage.Download;
      except
        // Not fatal: the app works without Ollama, and it can be installed later from ollama.com.
        if not DownloadPage.AbortedByUser then
          MsgBox('Could not download Ollama:' + #13#10 + GetExceptionMessage + #13#10#13#10 +
                 'Chess Assistant will still be installed. You can get Ollama later from ollama.com.',
                 mbInformation, MB_OK);
      end;
    finally
      DownloadPage.Hide;
    end;
  end;
end;
