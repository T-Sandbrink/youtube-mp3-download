# Windows installer build orchestrator.
#
# Runs from the project root (uses ..\..\ paths). Steps:
#   1. Ensure a build venv exists with PyInstaller installed.
#   2. Download ffmpeg essentials build, extract ffmpeg.exe + ffprobe.exe.
#   3. Run PyInstaller via the spec file.
#   4. Copy ffmpeg/ffprobe next to the launcher exe.
#   5. Compile Inno Setup script -> installer\output\YouTubeWatchSync-Setup.exe.
#
# Prerequisites the user needs:
#   - Python 3.11+ on PATH (or in $PythonExe override)
#   - Inno Setup 6 (`iscc.exe`) installed; defaults to its standard install path

[CmdletBinding()]
param(
    [string]$PythonExe = "python",
    [string]$IsccExe = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    [switch]$SkipFfmpegDownload
)

$ErrorActionPreference = "Stop"
$root = Resolve-Path "$PSScriptRoot\.."
$installer = "$root\installer"
$buildVenv = "$installer\build-venv"
$vendor = "$installer\vendor"
$ffmpegUrl = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"

Write-Host "==> Project root: $root" -ForegroundColor Cyan

# 1. Build venv
if (-not (Test-Path "$buildVenv\Scripts\python.exe")) {
    Write-Host "==> Creating build venv at $buildVenv"
    & $PythonExe -m venv $buildVenv
}
$venvPython = "$buildVenv\Scripts\python.exe"
Write-Host "==> Installing build dependencies"
& $venvPython -m pip install --upgrade pip --quiet
& $venvPython -m pip install -r "$root\requirements.txt" pyinstaller --quiet

# 2. ffmpeg
if (-not $SkipFfmpegDownload) {
    if (-not (Test-Path "$vendor\ffmpeg.exe") -or -not (Test-Path "$vendor\ffprobe.exe")) {
        Write-Host "==> Downloading ffmpeg essentials build"
        New-Item -ItemType Directory -Force -Path $vendor | Out-Null
        $zipPath = "$vendor\ffmpeg.zip"
        Invoke-WebRequest -Uri $ffmpegUrl -OutFile $zipPath -UseBasicParsing
        $extractDir = "$vendor\extract"
        if (Test-Path $extractDir) { Remove-Item $extractDir -Recurse -Force }
        Expand-Archive -Path $zipPath -DestinationPath $extractDir
        $ffmpegBinary = Get-ChildItem -Path $extractDir -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
        $ffprobeBinary = Get-ChildItem -Path $extractDir -Recurse -Filter "ffprobe.exe" | Select-Object -First 1
        if (-not $ffmpegBinary -or -not $ffprobeBinary) {
            throw "Could not find ffmpeg/ffprobe in the downloaded zip"
        }
        Copy-Item $ffmpegBinary.FullName "$vendor\ffmpeg.exe" -Force
        Copy-Item $ffprobeBinary.FullName "$vendor\ffprobe.exe" -Force
        Remove-Item $extractDir -Recurse -Force
        Remove-Item $zipPath -Force
        Write-Host "    ffmpeg.exe + ffprobe.exe -> $vendor"
    } else {
        Write-Host "==> ffmpeg already in vendor/, skipping download"
    }
} else {
    if (-not (Test-Path "$vendor\ffmpeg.exe")) {
        throw "ffmpeg.exe not in $vendor and -SkipFfmpegDownload was set"
    }
}

# 3. PyInstaller
Write-Host "==> Running PyInstaller"
$dist = "$root\dist"
$buildDir = "$root\build"
if (Test-Path $dist) { Remove-Item $dist -Recurse -Force }
if (Test-Path $buildDir) { Remove-Item $buildDir -Recurse -Force }
Push-Location $installer
try {
    & $venvPython -m PyInstaller "youtube_watch_sync.spec" --noconfirm --distpath "$dist" --workpath "$buildDir"
} finally {
    Pop-Location
}

# 4. Bundle ffmpeg next to the launcher
$bundleDir = "$dist\YouTubeWatchSync"
if (-not (Test-Path "$bundleDir\YouTubeWatchSync.exe")) {
    throw "PyInstaller output not at expected path: $bundleDir"
}
Copy-Item "$vendor\ffmpeg.exe" "$bundleDir\ffmpeg.exe" -Force
Copy-Item "$vendor\ffprobe.exe" "$bundleDir\ffprobe.exe" -Force
Write-Host "==> ffmpeg bundled into $bundleDir"

# 5. Inno Setup
if (-not (Test-Path $IsccExe)) {
    Write-Warning "Inno Setup compiler not found at $IsccExe."
    Write-Warning "Install Inno Setup 6 from https://jrsoftware.org/isdl.php and re-run."
    Write-Warning "(PyInstaller bundle is already at $bundleDir - you can ship it as a zip if you must.)"
    exit 1
}
Write-Host "==> Compiling installer with Inno Setup"
& $IsccExe "$installer\setup.iss"
$out = "$installer\output\YouTubeWatchSync-Setup.exe"
if (Test-Path $out) {
    $size = [Math]::Round((Get-Item $out).Length / 1MB, 1)
    Write-Host "==> Done. Installer ($size MB): $out" -ForegroundColor Green
} else {
    throw "Inno Setup did not produce $out"
}
