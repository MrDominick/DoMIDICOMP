# Developer-only. Produces two self-contained Windows x64 packages.
param([string]$Python = 'python', [string]$ISCC = '', [string]$FFmpeg = '')
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = Split-Path -Parent $PSScriptRoot
$work = Join-Path $root '.build'
$release = Join-Path $root 'release'
$publish = Join-Path $work 'publish'
$stage = Join-Path $publish 'DoMIDICOMP'
$native = Join-Path $work 'native'
$sources = Join-Path $work 'sources'
$fluidVersion = '2.6.3'
function Run([string]$exe, [string[]]$arguments) {
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "Error $LASTEXITCODE ejecutando $exe" }
}
function Get-Bytes([string]$path) {
    return [long]((Get-ChildItem -LiteralPath $path -File -Recurse -Force | Measure-Object Length -Sum).Sum)
}
function Smoke([string]$dir, [string]$result) {
    Remove-Item -LiteralPath $result -Force -ErrorAction SilentlyContinue
    $exe = Join-Path $dir 'DoMIDICOMP.exe'
    $p = Start-Process -FilePath $exe -ArgumentList ('--installation-check "' + $result + '"') -WorkingDirectory $dir -PassThru
    if (-not $p.WaitForExit(180000)) { $p.Kill(); throw 'Tiempo agotado en prueba del EXE.' }
    $p.Refresh()
    if (-not (Test-Path -LiteralPath $result)) { throw "El EXE no generó el resultado (código $($p.ExitCode))." }
    $check = Get-Content -LiteralPath $result -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($p.ExitCode -ne 0 -or -not $check.ok) { throw "Prueba fallida: $($check.error)" }
    if (-not $check.mixer_ok) { throw 'Falta la prueba de apertura del mixer. Actualiza app/install_check.py.' }
    if (-not $check.dpi_ok -or $check.dpi.window_awareness -notin @(1,2)) { throw 'El EXE no tiene la ventana configurada en DPI nativo.' }
    Write-Host (Get-Content -LiteralPath $result -Raw)
}
if ($env:OS -ne 'Windows_NT' -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'La compilación requiere Windows x64.' }
if (-not $FFmpeg) { $FFmpeg = Join-Path $native 'ffmpeg.exe' }
$FFmpeg = (Resolve-Path -LiteralPath $FFmpeg).Path
if (-not $ISCC) {
    $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($cmd) { $ISCC = $cmd.Source }
    else { $ISCC = Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe' }
}
if (-not (Test-Path -LiteralPath $ISCC -PathType Leaf)) { throw 'Instala Inno Setup 6 en el equipo de compilación.' }
Run $Python @('-c','import struct, tkinter, PyInstaller; assert struct.calcsize(chr(80))==8')
foreach ($path in @($publish,$release)) {
    if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Recurse -Force }
    New-Item -ItemType Directory -Path $path -Force | Out-Null
}
New-Item -ItemType Directory -Path $native,$sources -Force | Out-Null
# The normal PyInstaller manifest is intentional: avoid the v0.8 side-by-side failure.
# PyInstaller resolves relative data/icon paths against the generated .spec directory.
# Use absolute source paths because the .spec is written to .build, not app.
$appDir = (Resolve-Path -LiteralPath (Join-Path $root 'app')).Path
$assetsDir = (Resolve-Path -LiteralPath (Join-Path $appDir 'assets')).Path
$entryPoint = Join-Path $appDir 'app.py'
$appIcon = Join-Path $assetsDir 'pixel\app.ico'
$gmFont = Join-Path $assetsDir 'soundfonts\TimGM6mb.sf2'
foreach ($file in @($entryPoint, $appIcon, $gmFont)) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing required application file: $file" }
}
Write-Host "PyInstaller entry point: $entryPoint"
Write-Host "PyInstaller assets: $assetsDir"
Write-Host "PyInstaller icon: $appIcon"
Push-Location $appDir
try {
    Write-Host 'Verificando el inicio del editor y el mixer en ambos temas...'
    Run $Python @('-c', 'from app import Composer; from install_check import check_interface; check_interface(Composer)')
    Run $Python @('-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--windowed', '--name', 'DoMIDICOMP', '--contents-directory', 'recursos', '--icon', $appIcon, '--add-data', "$assetsDir;assets", '--distpath', $publish, '--workpath', (Join-Path $work 'pyinstaller'), '--specpath', $work, $entryPoint)
} finally { Pop-Location }
$fluidDir = Join-Path $stage 'runtime\fluidsynth\bin'
$ffDir = Join-Path $stage 'runtime\ffmpeg\bin'
$licenses = Join-Path $stage 'licencias'
New-Item -ItemType Directory -Path $fluidDir,$ffDir,$licenses -Force | Out-Null
Copy-Item -LiteralPath $FFmpeg -Destination (Join-Path $ffDir 'ffmpeg.exe')
foreach ($name in @('FFmpeg-LICENSE.txt','LAME-LICENSE.txt','FFmpeg-build.txt')) {
    $file = Join-Path $native $name
    if (-not (Test-Path -LiteralPath $file)) { throw "Falta $name; ejecuta build_ffmpeg.sh primero." }
    Copy-Item -LiteralPath $file -Destination $licenses
}
# Official FluidSynth release. Download occurs on the build machine only.
$assetName = 'fluidsynth-v2.6.3-win10-x64-cpp11.zip'
$assetUrl = "https://github.com/FluidSynth/fluidsynth/releases/download/v$fluidVersion/$assetName"
$expectedHash = '5522023a247de0e7d27c7678733d5abe7a591ef3b5fa400a520b8b50e0ae3791'
$fluidZip = Join-Path $native 'fluidsynth.zip'
Invoke-WebRequest -Uri $assetUrl -OutFile $fluidZip -UseBasicParsing -UserAgent 'DoMIDICOMP-Build/0.22'
$hash = (Get-FileHash -LiteralPath $fluidZip -Algorithm SHA256).Hash
if ($hash -ne $expectedHash) { throw 'SHA256 de FluidSynth incorrecto.' }
$fluidExtract = Join-Path $work 'fluid-extracted'
if (Test-Path -LiteralPath $fluidExtract) { Remove-Item -LiteralPath $fluidExtract -Recurse -Force }
Expand-Archive -LiteralPath $fluidZip -DestinationPath $fluidExtract
$dll = Get-ChildItem -LiteralPath $fluidExtract -Recurse -File -Filter 'libfluidsynth-3.dll' | Select-Object -First 1
if (-not $dll) { throw 'No se encontró libfluidsynth-3.dll.' }
# Only native runtime DLLs, not headers, .lib files, CLI programs or development tools.
Get-ChildItem -LiteralPath $dll.DirectoryName -File -Filter '*.dll' | Copy-Item -Destination $fluidDir
# App-local VC++ runtime from the official redistributable directory, if available.
# PyInstaller already includes the Python runtime; these files cover MSVC FluidSynth builds.
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (Test-Path -LiteralPath $vswhere) {
    $vs = & $vswhere -latest -products '*' -property installationPath | Select-Object -First 1
    if ($vs) {
        $redist = Join-Path $vs 'VC\Redist\MSVC'
        if (Test-Path -LiteralPath $redist) {
            $crt = Get-ChildItem -LiteralPath $redist -Directory | Sort-Object { try {[version]$_.Name} catch {[version]'0.0'} } -Descending | ForEach-Object { Join-Path $_.FullName 'x64\Microsoft.VC143.CRT' } | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
            if ($crt) { Get-ChildItem -LiteralPath $crt -Filter '*.dll' -File | ForEach-Object { if (-not (Test-Path -LiteralPath (Join-Path $fluidDir $_.Name))) { Copy-Item -LiteralPath $_.FullName -Destination $fluidDir } } }
        }
    }
}
$fluidNotices = Join-Path $licenses 'FluidSynth'
New-Item -ItemType Directory -Path $fluidNotices -Force | Out-Null
Get-ChildItem -LiteralPath $fluidExtract -Recurse -File | Where-Object { $_.Name -match 'license|licence|copying|copyright|notice|readme' } | ForEach-Object {
    $relative = $_.FullName.Substring($fluidExtract.Length).TrimStart('\')
    $dest = Join-Path $fluidNotices $relative
    New-Item -ItemType Directory -Path (Split-Path -Parent $dest) -Force | Out-Null
    Copy-Item -LiteralPath $_.FullName -Destination $dest
}
@("FluidSynth $fluidVersion",$assetUrl,"SHA256: $hash","Source: https://github.com/FluidSynth/fluidsynth/tree/v$fluidVersion") | Set-Content -LiteralPath (Join-Path $fluidNotices 'ORIGEN.txt') -Encoding UTF8
Copy-Item -LiteralPath (Join-Path $root 'app\assets\soundfonts\COPYRIGHT.txt'),(Join-Path $root 'app\assets\soundfonts\GPL-2.txt') -Destination $licenses
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'LICENCIAS.txt') -Destination $licenses
Copy-Item -LiteralPath (Join-Path $root 'ejemplos') -Destination $stage -Recurse
Copy-Item -LiteralPath (Join-Path $root 'docs\Manual.md') -Destination $stage
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'LEEME_USUARIO.txt') -Destination (Join-Path $stage 'LEEME.txt')
# Test the frozen program, including the bundled GM SF2, local DLLs and all audio formats.
foreach ($name in @('MIDI_COMPOSER_FLUIDSYNTH_DLL','DOMIDICOMP_FFMPEG','DOMIDICOMP_GM_SF2')) { Remove-Item "Env:$name" -ErrorAction SilentlyContinue }
Smoke $stage (Join-Path $work 'check-portable.json')
$installedBytes = Get-Bytes $stage
if ($installedBytes -ge 1000000000) { throw 'El programa supera el límite de 1 GB.' }
if ($installedBytes -gt 150000000) { Write-Warning 'Supera el objetivo de 150 MB, pero sigue por debajo del límite de 1 GB.' }
# Inno Setup reads only local files. No downloads, compilation or pip during setup.
Run $ISCC @("/DPublishDir=$stage", "/DReleaseDir=$release", (Join-Path $PSScriptRoot 'setup.iss'))
$setup = Join-Path $release 'DoMIDICOMP_v0.22_Setup_x64.exe'
if (-not (Test-Path -LiteralPath $setup)) { throw 'No se generó el instalador.' }
# Test installation to a path containing spaces, then run the installed application.
$testInstall = Join-Path $work 'Test Install Offline'
if (Test-Path -LiteralPath $testInstall) { Remove-Item -LiteralPath $testInstall -Recurse -Force }
$setupArgs = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS="" /DIR="' + $testInstall + '" /LOG="' + (Join-Path $work 'setup-test.log') + '"'
$p = Start-Process -FilePath $setup -ArgumentList $setupArgs -PassThru
if (-not $p.WaitForExit(180000)) { $p.Kill(); throw 'Tiempo agotado instalando.' }
$p.Refresh(); if ($p.ExitCode -ne 0) { throw "Instalador: código $($p.ExitCode)" }
Smoke $testInstall (Join-Path $work 'check-installed.json')
$actualInstalledBytes = Get-Bytes $testInstall
if ($actualInstalledBytes -ge 1000000000) { throw 'La instalación supera el límite de 1 GB.' }
$uninstaller = Get-ChildItem -LiteralPath (Join-Path $testInstall 'uninstall') -Filter 'unins*.exe' -File | Select-Object -First 1
if (-not $uninstaller) { throw 'No se encontró el desinstalador.' }
$p = Start-Process -FilePath $uninstaller.FullName -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -PassThru
if (-not $p.WaitForExit(120000)) { $p.Kill(); throw 'Tiempo agotado desinstalando.' }
$p.Refresh(); if ($p.ExitCode -ne 0 -or (Test-Path -LiteralPath (Join-Path $testInstall 'DoMIDICOMP.exe'))) { throw 'No se pudo desinstalar.' }
# Portable marker is not part of the installed edition. Keep user preferences on the USB.
$marker = Join-Path $stage 'portable.flag'
New-Item -ItemType File -Path $marker -Force | Out-Null
Smoke $stage (Join-Path $work 'check-portable-marker.json')
$portable = Join-Path $release 'DoMIDICOMP_v0.22_Portable_x64.zip'
Compress-Archive -LiteralPath $stage -DestinationPath $portable -CompressionLevel Optimal
Remove-Item -LiteralPath $marker
$testPortable = Join-Path $work 'Test Portable Offline'
if (Test-Path -LiteralPath $testPortable) { Remove-Item -LiteralPath $testPortable -Recurse -Force }
Expand-Archive -LiteralPath $portable -DestinationPath $testPortable
Smoke (Join-Path $testPortable 'DoMIDICOMP') (Join-Path $work 'check-portable-extracted.json')
foreach ($file in @($setup,$portable)) { if ((Get-Item -LiteralPath $file).Length -ge 1000000000) { throw 'Un paquete supera 1 GB.' } }
# Separate source archive for the audio build (not installed on end-user PCs).
foreach ($name in @('ffmpeg-7.1.6.tar.xz','lame-3.100.tar.gz','audio-sha256.txt')) { if (-not (Test-Path -LiteralPath (Join-Path $sources $name))) { throw "Falta la fuente correspondiente: $name" } }
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'build_ffmpeg.sh') -Destination $sources
Compress-Archive -Path (Join-Path $sources '*') -DestinationPath (Join-Path $release 'Fuentes_FFmpeg_LAME.zip') -CompressionLevel Optimal
$report = [ordered]@{version='0.22'; platform='Windows x64'; installed_bytes=$actualInstalledBytes; portable_unpacked_bytes=$installedBytes; installer_bytes=(Get-Item $setup).Length; portable_zip_bytes=(Get-Item $portable).Length; fluid_asset=$assetName; fluid_sha256=$hash; checks=@('editor and mixer: light/dark','portable EXE: WAV/MP3/FLAC','portable marker: WAV/MP3/FLAC','extracted portable ZIP: WAV/MP3/FLAC','Inno Setup install','installed EXE: WAV/MP3/FLAC','uninstall'); offline_design=$true; clean_offline_machine_verified=$false}
$report | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $release 'release-report.json') -Encoding UTF8
Get-ChildItem -LiteralPath $release -File | ForEach-Object { "{0}  {1}" -f (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash,$_.Name } | Set-Content -LiteralPath (Join-Path $release 'SHA256SUMS.txt') -Encoding ASCII
Write-Host "Paquetes generados en $release"
