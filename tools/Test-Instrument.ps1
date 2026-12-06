<#
.SYNOPSIS
    Resolves the ClockRes / GetSystemTimeAdjustment contradiction of 2.9.

.DESCRIPTION
    Microsoft documents three things that cannot all be true:

      1. SetSystemTimeAdjustment: lpTimeIncrement "is fixed by the system upon
         start and does not change during system operation and is completely
         independent of the system's internal clock interrupt resolution at any
         given time."
      2. Sysinternals ClockRes v2.1: "The answer lies in a simple function named
         GetSystemTimeAdjustment, and the ClockRes applet performs the function
         and shows you the result."
      3. Every practitioner observes clockres reporting a value that changes when
         the timer resolution changes.

    This script reads GetSystemTimeAdjustment, GetSystemTimeAdjustmentPrecise and
    NtQueryTimerResolution before, during and after a timer resolution request,
    and prints which of the three statements does not hold on this machine.

    Read-only apart from an in-process timer resolution request that is released
    before exit. No registry write, no BCD, no driver, no elevation. With
    -ClockResPath, ClockRes runs with -accepteula, which records the acceptance
    under HKCU\Software\Sysinternals the way every Sysinternals tool does.

.PARAMETER RequestHns
    Resolution to request during the test, in 100 ns units. Default 5000.

.PARAMETER ClockResPath
    Optional path to Sysinternals clockres.exe. If supplied, its output is
    captured at each stage too, which is what closes the question completely.
    13/10/2026: called with -accepteula -nobanner. Output that is the EULA, or
    that has no "Current timer interval" line, stops the script before anything
    is written (on 10/10 the clockres_output column held the EULA and was taken
    for a reading). The binary's path, size, version and SHA256 are written to
    clockres_provenance.txt next to -OutFile.

.EXAMPLE
    .\Test-Instrument.ps1
    .\Test-Instrument.ps1 -ClockResPath C:\Tools\clockres64.exe
#>

[CmdletBinding()]
param(
    [int]$RequestHns = 5000,
    [string]$ClockResPath,
    [string]$OutFile = ".\instrument.csv"
)

$ErrorActionPreference = 'Stop'

$Interop = @'
using System;
using System.Runtime.InteropServices;

public static class TI
{
    [DllImport("ntdll.dll")]
    public static extern int NtQueryTimerResolution(out uint Min, out uint Max, out uint Cur);

    [DllImport("ntdll.dll")]
    public static extern int NtSetTimerResolution(uint Requested, bool Set, out uint Actual);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool GetSystemTimeAdjustment(
        out uint lpTimeAdjustment, out uint lpTimeIncrement,
        [MarshalAs(UnmanagedType.Bool)] out bool lpTimeAdjustmentDisabled);

    // Windows 10 1607+. Absent on older builds; probed dynamically.
    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool GetSystemTimeAdjustmentPrecise(
        out ulong lpTimeAdjustment, out ulong lpTimeIncrement,
        [MarshalAs(UnmanagedType.Bool)] out bool lpTimeAdjustmentDisabled);
}
'@
if (-not ("TI" -as [type])) { Add-Type -TypeDefinition $Interop }

function Read-All {
    param([string]$Stage)

    $min = 0; $max = 0; $cur = 0
    [void][TI]::NtQueryTimerResolution([ref]$min, [ref]$max, [ref]$cur)

    $adj = 0; $inc = 0; $dis = $false
    $gstaOk = $false
    try { $gstaOk = [TI]::GetSystemTimeAdjustment([ref]$adj, [ref]$inc, [ref]$dis) } catch {}

    $padj = [uint64]0; $pinc = [uint64]0; $pdis = $false
    $preciseOk = $false
    try { $preciseOk = [TI]::GetSystemTimeAdjustmentPrecise([ref]$padj, [ref]$pinc, [ref]$pdis) } catch {}

    $clock = ''
    $clockMs = ''
    if ($ClockResPath -and -not (Test-Path $ClockResPath)) { throw "ClockRes not found: $ClockResPath" }
    if ($ClockResPath -and (Test-Path $ClockResPath)) {
        # -accepteula: without it the first run prints the Sysinternals EULA instead of a reading
        # (04_instrument/instrument.csv of 10/10/2026 holds exactly that text)
        try { $clock = ((& $ClockResPath -accepteula -nobanner 2>&1) -join ' | ') } catch { $clock = "failed: $_" }
        if ($clock -match '(?i)accept\s*EULA|LICENSE TERMS') {
            throw ("ClockRes printed the Sysinternals EULA, not a reading (stage $Stage). Run `"$ClockResPath -accepteula`" " +
                   "once, then this script again. Nothing was written.")
        }
        if ($clock -notmatch 'Current timer interval:\s*([0-9]+[.,]?[0-9]*)\s*ms') {
            throw ("ClockRes output has no 'Current timer interval' line (stage $Stage): '$clock'. Nothing was written.")
        }
        $clockMs = $Matches[1].Replace(',', '.')
        # Provenance is mandatory. "ClockRes says X" is not a claim about ClockRes
        # unless the exact binary that said it is identified.
        if (-not $script:ClockResProvenance) {
            $fi = Get-Item $ClockResPath
            $script:ClockResProvenance = [pscustomobject]@{
                path    = $fi.FullName
                bytes   = $fi.Length
                version = (Get-Item $ClockResPath).VersionInfo.FileVersion
                sha256  = (Get-FileHash -Algorithm SHA256 -Path $ClockResPath).Hash
            }
        }
    }

    [pscustomobject]@{
        stage                    = $Stage
        ntquery_current_hns      = $cur
        ntquery_min_hns          = $min
        ntquery_max_hns          = $max
        gsta_timeincrement_hns   = if ($gstaOk) { $inc } else { 'call failed' }
        gsta_timeadjustment      = if ($gstaOk) { $adj } else { '' }
        gsta_adjust_disabled     = if ($gstaOk) { $dis } else { '' }
        precise_timeincrement    = if ($preciseOk) { $pinc } else { 'unavailable' }
        clockres_output          = $clock
        clockres_current_ms      = $clockMs
    }
}

Write-Host ""
Write-Host "  Instrument validation (2.9)" -ForegroundColor Cyan
$b = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion')
Write-Host ("  build {0}.{1}   request under test: {2} hns" -f $b.CurrentBuildNumber, $b.UBR, $RequestHns)
if (-not $ClockResPath) {
    Write-Host "  note: -ClockResPath not supplied. The GetSystemTimeAdjustment question" -ForegroundColor DarkGray
    Write-Host "        is still answered, but the clockres half is not." -ForegroundColor DarkGray
}
Write-Host ""

$rows = @()
$rows += Read-All 'before'

$actual = 0
$st = [TI]::NtSetTimerResolution($RequestHns, $true, [ref]$actual)
if ($st -ne 0) {
    throw ("NtSetTimerResolution({0}, TRUE) failed with NTSTATUS 0x{1:X8}. " -f $RequestHns, $st) +
          "Stopping before any reading is taken: a reading after a failed request is not evidence."
}
try {
Write-Host ("  NtSetTimerResolution({0}) -> status 0x{1:X8}, granted {2} hns" -f $RequestHns, $st, $actual)
Write-Host ""

$rows += Read-All 'during'
} finally {
    # Released in finally: a throw between raise and release would otherwise
    # leave this machine at a raised resolution for the rest of the session.
    [uint32]$rel = 0
    $relSt = [TI]::NtSetTimerResolution($RequestHns, $false, [ref]$rel)
    if ($relSt -ne 0) {
        Write-Warning ("RELEASE FAILED: NTSTATUS 0x{0:X8}. The resolution may still be raised." -f $relSt)
    }
}
Start-Sleep -Milliseconds 400
$rows += Read-All 'after'

$rows | Format-Table stage, ntquery_current_hns, gsta_timeincrement_hns, precise_timeincrement -AutoSize
if ($ClockResPath) {
    $rows | Select-Object stage, clockres_current_ms, clockres_output | Format-List
    Write-Host "  clockres provenance (written next to the CSV):" -ForegroundColor Cyan
    $script:ClockResProvenance | Format-List
}

$rows | Export-Csv -Path $OutFile -NoTypeInformation -Encoding UTF8
Write-Host "  wrote $OutFile" -ForegroundColor Green
if ($ClockResPath) {
    $pdir = Split-Path -Parent $OutFile
    if (-not $pdir) { $pdir = '.' }
    $pfile = Join-Path $pdir 'clockres_provenance.txt'
    $p = $script:ClockResProvenance
    @("path $($p.path)", "bytes $($p.bytes)", "version $($p.version)", "sha256 $($p.sha256)",
      "recorded_utc $((Get-Date).ToUniversalTime().ToString('o'))", "csv $(Split-Path -Leaf $OutFile)") |
        Set-Content -Path $pfile -Encoding UTF8
    Write-Host "  wrote $pfile" -ForegroundColor Green
}
Write-Host ""

# ------------------------------------------------------------------ verdict
$before = $rows[0]; $during = $rows[1]

$ntMoved = $before.ntquery_current_hns -ne $during.ntquery_current_hns
$gstaMoved = ($before.gsta_timeincrement_hns -ne 'call failed') -and
             ($before.gsta_timeincrement_hns -ne $during.gsta_timeincrement_hns)

Write-Host "  VERDICT" -ForegroundColor Cyan

if (-not $ntMoved) {
    Write-Host "  The request did not change the current resolution. Nothing can be concluded." -ForegroundColor Yellow
    Write-Host "  Close every process that holds a timer request and run again." -ForegroundColor Yellow
    return
}

if ($gstaMoved) {
    Write-Host "  lpTimeIncrement TRACKS the timer resolution on this build." -ForegroundColor Green
    Write-Host ("     before {0} hns  ->  during {1} hns" -f $before.gsta_timeincrement_hns, $during.gsta_timeincrement_hns)
    Write-Host ""
    Write-Host "  Therefore the SetSystemTimeAdjustment documentation is wrong, or describes" -ForegroundColor Green
    Write-Host "  an earlier Windows. Its exact words are 'completely independent of the" -ForegroundColor Green
    Write-Host "  system's internal clock interrupt resolution at any given time'." -ForegroundColor Green
    Write-Host "  That is a publishable finding. Record the build and UBR with it." -ForegroundColor Green
}
else {
    Write-Host "  lpTimeIncrement DID NOT MOVE while the resolution changed." -ForegroundColor Green
    Write-Host ("     stayed at {0} hns while NtQueryTimerResolution went {1} -> {2}" -f `
        $before.gsta_timeincrement_hns, $before.ntquery_current_hns, $during.ntquery_current_hns)
    Write-Host ""
    Write-Host "  Therefore the documentation is right, and ClockRes v2.1 cannot be reading" -ForegroundColor Green
    Write-Host "  GetSystemTimeAdjustment the way its Sysinternals page describes." -ForegroundColor Green
    if ($ClockResPath) {
        Write-Host ("  ClockRes current interval: before {0} ms, during {1} ms, after {2} ms" -f `
            $rows[0].clockres_current_ms, $rows[1].clockres_current_ms, $rows[2].clockres_current_ms) -ForegroundColor Green
        Write-Host "  Compare it with ntquery_current_hns and gsta_timeincrement_hns above." -ForegroundColor Green
    } else {
        Write-Host "  Re-run with -ClockResPath to close the second half." -ForegroundColor Yellow
    }
}

Write-Host ""
Write-Host "  Either outcome is worth publishing. One corrects Microsoft's documentation," -ForegroundColor DarkGray
Write-Host "  the other corrects the tool the whole community uses for verification." -ForegroundColor DarkGray
Write-Host ""
