<#
.SYNOPSIS
Compile a version's Inno Setup installer.

.DESCRIPTION
Looks for ISCC.exe in -Iscc, $env:ISCC_PATH, .tools\inno\ISCC.exe, or PATH.
With -BootstrapInno it downloads the official Inno Setup 7.1.0 x64 installer
from the jrsoftware GitHub release into .tools\cache and installs it
per-user into .tools\inno.

Release builds go to dist\; -TestBuild produces an un-elevated test installer
in test-output\ (used for isolated fake-install integration tests).

.EXAMPLE
  pwsh -File tools\build.ps1 -VersionDir versions\26H2-25993741 -BootstrapInno
  pwsh -File tools\build.ps1 -VersionDir versions\26H2-25993741 -TestBuild
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$VersionDir,
    [string]$Iscc,
    [switch]$TestBuild,
    [switch]$BootstrapInno
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$versionPath = (Resolve-Path $VersionDir).Path
$iss = Join-Path $versionPath "patch.iss"
if (-not (Test-Path -LiteralPath $iss)) { throw "patch.iss not found in $versionPath" }

if (-not $Iscc -and $env:ISCC_PATH) { $Iscc = $env:ISCC_PATH }
if (-not $Iscc) {
    $local = Join-Path $projectRoot ".tools\inno\ISCC.exe"
    if (Test-Path -LiteralPath $local) { $Iscc = $local }
}
if (-not $Iscc) {
    $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($cmd) { $Iscc = $cmd.Source }
}
if (-not $Iscc -and $BootstrapInno) {
    $toolsRoot = Join-Path $projectRoot ".tools"
    $cache = Join-Path $toolsRoot "cache"
    $innoDir = Join-Path $toolsRoot "inno"
    New-Item -ItemType Directory -Path $cache, $innoDir -Force | Out-Null
    $setup = Join-Path $cache "innosetup-7.1.0-x64.exe"
    if (-not (Test-Path -LiteralPath $setup)) {
        Write-Host "Downloading official Inno Setup 7.1.0 x64..."
        Invoke-WebRequest "https://github.com/jrsoftware/issrc/releases/download/is-7_1_0/innosetup-7.1.0-x64.exe" -OutFile $setup -UseBasicParsing
    }
    Write-Host "Installing Inno Setup compiler into $innoDir ..."
    $p = Start-Process -FilePath $setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/CURRENTUSER", "/DIR=`"$innoDir`"" -PassThru -Wait
    if ($p.ExitCode -ne 0) { throw "Inno Setup compiler install failed: $($p.ExitCode)" }
    $Iscc = Join-Path $innoDir "ISCC.exe"
}
if (-not $Iscc -or -not (Test-Path -LiteralPath $Iscc)) {
    throw "ISCC.exe not found. Install Inno Setup 7.1.0 and pass -Iscc <path>, set ISCC_PATH, or use -BootstrapInno."
}

$compileArgs = @()
if ($TestBuild) { $compileArgs += "/DTESTBUILD" }
$compileArgs += $iss
Write-Host "ISCC: $Iscc"
& $Iscc @compileArgs
if ($LASTEXITCODE -ne 0) { throw "ISCC failed with exit code $LASTEXITCODE" }

$outDir = if ($TestBuild) { Join-Path $projectRoot "test-output" } else { Join-Path $projectRoot "dist" }
if (Test-Path -LiteralPath $outDir) {
    Get-ChildItem -LiteralPath $outDir -Filter "*.exe" | ForEach-Object {
        $h = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        Write-Host "artifact: $($_.FullName)  $($_.Length) bytes  sha256=$h"
    }
}
