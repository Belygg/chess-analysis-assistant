# Builds ChessAssistantSetup.exe (Python, the app and Stockfish in one installer).
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1
# Needs: the venv with `pip install pyinstaller`, and Inno Setup 6 (winget install JRSoftware.InnoSetup).
# Output goes outside OneDrive (thousands of files): %USERPROFILE%\chess-bot-build\ChessAssistantSetup.exe
param(
    [string]$Python = "$env:USERPROFILE\venvs\chess-bot\Scripts\python.exe",
    [string]$BuildDir = "$env:USERPROFILE\chess-bot-build",
    [string]$Version = "0.1.0"
)
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent

# 1. App + Python -> $BuildDir\dist\ChessAssistant
& $Python -m PyInstaller --noconfirm --clean --distpath "$BuildDir\dist" --workpath "$BuildDir\work" "$PSScriptRoot\chess_assistant.spec"
if ($LASTEXITCODE) { throw "PyInstaller failed" }

# 2. The installed config.toml: your settings, but Stockfish from the install folder and threads picked per PC.
$config = Get-Content "$Root\config.toml" -Raw -Encoding UTF8
if ($config -notmatch '(?m)^path = "([^"]+)"') { throw "no [engine] path in config.toml" }
$stockfish = $Matches[1]
$config = $config -replace '(?m)^path = "[^"]+"', 'path = "stockfish/stockfish.exe"'
$config = $config -replace '(?m)^threads = \d+', 'threads = 0              # 0 = auto (half of this PC''s CPU threads)'
[IO.File]::WriteAllText("$BuildDir\config.toml", $config, (New-Object Text.UTF8Encoding $false))

# 3. Installer
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 not found" }
& $iscc /Q "/DBuildDir=$BuildDir" "/DStockfishExe=$stockfish" `
    "/DStockfishLicense=$(Join-Path (Split-Path $stockfish) 'Copying.txt')" "/DAppVersion=$Version" "$PSScriptRoot\installer.iss"
if ($LASTEXITCODE) { throw "Inno Setup failed" }
Get-Item "$BuildDir\ChessAssistantSetup.exe" | Select-Object FullName, @{n = "MB"; e = { [int]($_.Length / 1MB) } }
