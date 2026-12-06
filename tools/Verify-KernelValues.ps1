<#
.SYNOPSIS
    Verify whether the Windows kernel can possibly read a given registry value name.

.DESCRIPTION
    The kernel builds registry value names as UTF-16 string literals inside
    ntoskrnl.exe. If a name is NOT present in the binary's string table, the
    string was not found by this extractor in this binary. That is weak negative evidence only.

    Absence is WEAK NEGATIVE EVIDENCE ONLY - the name may be built dynamically or live in another component. Presence is necessary-but-not-sufficient (the string could
    belong to something else), so presence is reported as "candidate" and should
    be followed up with a symbol check and a boot trace.

    Companion to the Alchemy Tweaks Timer Resolution video.

.NOTES
    Requires Sysinternals strings64.exe on PATH or in the same folder.
    Download: https://learn.microsoft.com/sysinternals/downloads/strings

.EXAMPLE
    .\Verify-KernelValues.ps1
    .\Verify-KernelValues.ps1 -Names 'MyCustomValue','AnotherOne'
    .\Verify-KernelValues.ps1 -Binary C:\Windows\System32\ntoskrnl.exe -Csv out.csv
#>

[CmdletBinding()]
param(
    [string[]] $Names = @(
        # --- timer-related claims ---
        'GlobalTimerResolutionRequests',
        'SerializeTimerExpiration',
        'MaxDynamicTickDuration',
        'MinDynamicTickDuration',
        'MaxDynamicTickDurationSize',
        'DisableDynamicTick',
        # --- interrupt steering claims ---
        'InterruptSteeringFlags',
        'InterruptSteeringDisabled',
        'IntSteer',
        # --- positive controls: the kernel definitely reads these ---
        'ObCaseInsensitive',
        'DpcWatchdogPeriod',
        'DisablePagingExecutive'
    ),
    [string] $Binary = "$env:SystemRoot\System32\ntoskrnl.exe",
    [string] $Csv
)

$ErrorActionPreference = 'Stop'

# --- locate strings64 ---
$strings = Get-Command strings64.exe -ErrorAction SilentlyContinue
if (-not $strings) {
    $local = Join-Path $PSScriptRoot 'strings64.exe'
    if (Test-Path $local) { $strings = $local } else {
        Write-Error "strings64.exe not found. Put it on PATH or beside this script. https://learn.microsoft.com/sysinternals/downloads/strings"
    }
} else { $strings = $strings.Source }

if (-not (Test-Path $Binary)) { Write-Error "Binary not found: $Binary" }

$build = (Get-Item $Binary).VersionInfo.ProductVersion
Write-Host ""
Write-Host "  Binary : $Binary"      -ForegroundColor Gray
Write-Host "  Version: $build"       -ForegroundColor Gray
Write-Host "  OS     : $([Environment]::OSVersion.Version) / $((Get-CimInstance Win32_OperatingSystem).Caption)" -ForegroundColor Gray
Write-Host ""

# --- dump strings once (-u unicode, -n 4 minimum length), accept EULA silently ---
Write-Host "  Dumping UTF-16 strings (this takes a moment)..." -ForegroundColor DarkGray
$dump = & $strings -accepteula -nobanner -u -n 4 $Binary 2>$null

if (-not $dump) { Write-Error "strings64 returned nothing. Run elevated, or check the binary path." }
Write-Host "  $($dump.Count) strings extracted." -ForegroundColor DarkGray
Write-Host ""

# --- test each name ---
$results = foreach ($n in $Names) {
    $hit = $dump | Where-Object { $_ -like "*$n*" } | Select-Object -First 3
    [pscustomobject]@{
        Name    = $n
        Present = [bool]$hit
        Verdict = if ($hit) { 'CANDIDATE - string exists' } else { 'ABSENT - string not found (weak negative evidence only)' }
        Context = ($hit -join ' | ')
    }
}

# --- report ---
$w = ($Names | Measure-Object -Property Length -Maximum).Maximum + 2
foreach ($r in $results) {
    $col = if ($r.Present) { 'Yellow' } else { 'Red' }
    $mark = if ($r.Present) { '[ FOUND ]' } else { '[ABSENT ]' }
    Write-Host ("  {0} {1}" -f $mark, $r.Name.PadRight($w)) -ForegroundColor $col -NoNewline
    Write-Host $r.Verdict -ForegroundColor DarkGray
}

Write-Host ""
Write-Host "  ── INTERPRETATION ─────────────────────────────────────────────" -ForegroundColor Cyan
Write-Host "  ABSENT    : NOT conclusive. Positive proof comes from CmControlVector"  -ForegroundColor Gray
Write-Host "              literals; no literal means no read by that name."     -ForegroundColor Gray
Write-Host "  CANDIDATE : NOT proof. The string may belong to another"          -ForegroundColor Gray
Write-Host "              subsystem. Follow up with:"                           -ForegroundColor Gray
Write-Host "                WinDbg on a live kernel dump  ->  x nt!*<partial>*" -ForegroundColor DarkCyan
Write-Host "                Procmon boot log, filter Session Manager\kernel"    -ForegroundColor DarkCyan
Write-Host ""
Write-Host "  ⚠  POSITIVE CONTROL: the last three names above are values the"   -ForegroundColor Yellow
Write-Host "     kernel definitely reads. If THEY come back ABSENT, your"       -ForegroundColor Yellow
Write-Host "     instrument is broken - not the claim. Never trust a negative"  -ForegroundColor Yellow
Write-Host "     result from an unvalidated instrument."                        -ForegroundColor Yellow
Write-Host ""

if ($Csv) {
    $results | Select-Object Name,Present,Verdict,Context |
        Export-Csv -Path $Csv -NoTypeInformation -Encoding UTF8
    Write-Host "  Saved: $Csv" -ForegroundColor Green
    Write-Host ""
}

$results
