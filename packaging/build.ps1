param(
    [string]$Version = "1.0.0",
    [switch]$SkipZip,
    [string]$PythonExe = "python"
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$DistDir = Join-Path $RepoRoot "dist"
$BuildDir = Join-Path $RepoRoot "_build"
$AppName = "GogaPet"
$AssetsDir = Join-Path $RepoRoot "assets"
$ResolvedPython = (Get-Command $PythonExe -ErrorAction Stop).Source

Write-Host "==> Building $AppName v$Version from $RepoRoot" -ForegroundColor Cyan

Push-Location $RepoRoot
try {
    if (Test-Path $DistDir) { Remove-Item -Recurse -Force $DistDir }
    if (Test-Path $BuildDir) { Remove-Item -Recurse -Force $BuildDir }

    & $ResolvedPython -m PyInstaller `
        --windowed `
        --noconfirm `
        --clean `
        --onedir `
        --name $AppName `
        --icon (Join-Path $RepoRoot "assets\app_icon.ico") `
        --add-data "$AssetsDir;assets" `
        --distpath $DistDir `
        --workpath $BuildDir `
        --specpath $BuildDir `
        --exclude-module torch `
        --exclude-module scipy `
        --exclude-module cv2 `
        --exclude-module matplotlib `
        --exclude-module numpy `
        --exclude-module tkinter `
        --exclude-module PyQt6.QtWebEngineWidgets `
        --exclude-module PyQt6.QtWebEngineCore `
        --exclude-module PyQt6.QtWebChannel `
        --exclude-module PyQt6.QtMultimedia `
        --exclude-module PyQt6.QtSql `
        --exclude-module PyQt6.QtNetwork `
        --exclude-module PyQt6.QtQml `
        --exclude-module PyQt6.QtQuick `
        --exclude-module PyQt6.QtPrintSupport `
        --exclude-module PyQt6.QtSvg `
        --exclude-module PyQt6.QtXml `
        --exclude-module PyQt6.QtTest `
        --exclude-module PyQt6.QtDesigner `
        --exclude-module PyQt6.QtHelp `
        --exclude-module PyQt6.QtOpenGL `
        --exclude-module PyQt6.QtOpenGLWidgets `
        --exclude-module unittest `
        --exclude-module pytest `
        (Join-Path $RepoRoot "main.py")

    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE"
    }

    $AppOutDir = Join-Path $DistDir $AppName
    if (-not (Test-Path (Join-Path $AppOutDir "$AppName.exe"))) {
        throw "Expected executable not found at $AppOutDir\$AppName.exe"
    }

    & $ResolvedPython `
        (Join-Path $PSScriptRoot "repair_qt_runtime.py") `
        --python-exe $ResolvedPython `
        --app-dir $AppOutDir
    if ($LASTEXITCODE -ne 0) {
        throw "Qt runtime repair failed with exit code $LASTEXITCODE"
    }

    # Installed builds read user data from LOCALAPPDATA; portable builds keep it beside the exe.
    Set-Content -LiteralPath (Join-Path $AppOutDir "portable.mode") -Value "portable" -NoNewline

    if (-not $SkipZip) {
        $ZipPath = Join-Path $DistDir "GogaPet-Windows-Portable.zip"
        if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
        Write-Host "==> Creating portable archive: $ZipPath" -ForegroundColor Cyan
        Compress-Archive -Path $AppOutDir -DestinationPath $ZipPath -CompressionLevel Optimal
    }

    Write-Host "==> Build completed successfully!" -ForegroundColor Green
} finally {
    Pop-Location
}
