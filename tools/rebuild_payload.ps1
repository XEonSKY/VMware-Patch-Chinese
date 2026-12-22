<#
.SYNOPSIS
Rebase the vmwarebase.dll binary patch against a new official Workstation build.

.DESCRIPTION
1. Runs vmwarebase_patch.py to locate the locale branch and Darwin GOS tables
   in the supplied official vmwarebase.dll and writes a candidate patched DLL.
2. Encodes a new VCDIFF with the bundled xdelta3 3.1.0 (-S lzma).
3. Decodes it again and verifies the candidate SHA-256 before replacing the
   version's payload\vmwarebase.dll.vcdiff.

The source DLL must be an untouched official vmwarebase.dll. On a machine where
the patch is already installed, the original is usually vmwarebase.dll.bak or
can be restored from the official VMware installer / a backup.

.EXAMPLE
  pwsh -File tools\rebuild_payload.ps1 -VersionDir versions\26H2-25993741 `
       -OfficialDll "C:\Program Files\VMware\VMware Workstation\vmwarebase.dll.bak"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$VersionDir,
    [Parameter(Mandatory = $true)][string]$OfficialDll,
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$versionPath = (Resolve-Path $VersionDir).Path
$officialPath = (Resolve-Path $OfficialDll).Path
$xdelta = Join-Path $PSScriptRoot "bin\xdelta3_x86_64_win.exe"
$tool = Join-Path $PSScriptRoot "vmwarebase_patch.py"
if (-not (Test-Path -LiteralPath $xdelta)) { throw "xdelta3 binary not found: $xdelta" }
if (-not (Test-Path -LiteralPath $tool)) { throw "analyzer not found: $tool" }

$work = Join-Path $versionPath ".payload-work"
if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force }
New-Item -ItemType Directory -Path $work | Out-Null
$src = Join-Path $work "vmwarebase.dll"
$candidate = Join-Path $work "vmwarebase.dll.new"
$decoded = Join-Path $work "roundtrip\vmwarebase.dll"
$report = Join-Path $work "vmwarebase-patch-report.json"
Copy-Item -LiteralPath $officialPath -Destination $src

Write-Host "[1/4] Analyze and generate candidate with vmwarebase_patch.py"
& $Python $tool apply $src $candidate --json $report
if ($LASTEXITCODE -ne 0) { throw "vmwarebase_patch.py failed with exit code $LASTEXITCODE" }

Write-Host "[2/4] Encode VCDIFF (relative names embedded in header)"
Push-Location -LiteralPath $work
try {
    & $xdelta -v -e -f -S lzma -s "vmwarebase.dll" "vmwarebase.dll.new" "vmwarebase.dll.vcdiff"
    if ($LASTEXITCODE -ne 0) { throw "xdelta3 encode failed with exit code $LASTEXITCODE" }
} finally { Pop-Location }

Write-Host "[3/4] Decode a fresh copy to verify the payload"
New-Item -ItemType Directory -Path (Split-Path -Parent $decoded) | Out-Null
Copy-Item -LiteralPath $src -Destination $decoded
& $xdelta -d -f -s $decoded (Join-Path $work "vmwarebase.dll.vcdiff") (Join-Path $work "roundtrip\out.dll")
if ($LASTEXITCODE -ne 0) { throw "xdelta3 decode failed with exit code $LASTEXITCODE" }
$hashCandidate = (Get-FileHash -LiteralPath $candidate -Algorithm SHA256).Hash.ToLowerInvariant()
$hashDecoded = (Get-FileHash -LiteralPath (Join-Path $work "roundtrip\out.dll") -Algorithm SHA256).Hash.ToLowerInvariant()
if ($hashCandidate -ne $hashDecoded) { throw "Round-trip mismatch: candidate=$hashCandidate decoded=$hashDecoded" }

Write-Host "[4/4] Install payload into version directory"
$dest = Join-Path $versionPath "payload\vmwarebase.dll.vcdiff"
New-Item -ItemType Directory -Path (Split-Path -Parent $dest) -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $work "vmwarebase.dll.vcdiff") -Destination $dest -Force
Copy-Item -LiteralPath $report -Destination (Join-Path $versionPath "vmwarebase-patch-report.json") -Force
$vcdiffHash = (Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash.ToLowerInvariant()
Write-Host "OK  candidate sha256 = $hashCandidate"
Write-Host "OK  vcdiff   sha256 = $vcdiffHash ($((Get-Item -LiteralPath $dest).Length) bytes)"
Write-Host "Remember to update versions\<build>\version.json and patch.iss for the new build."
