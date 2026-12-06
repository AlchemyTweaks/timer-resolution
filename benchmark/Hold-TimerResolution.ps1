<#
.SYNOPSIS
    The resident requester of the benchmark's runtime conditions. Holds ONE timer
    resolution request (r5000 = 0.500 ms, r5070 = 0.507 ms) and logs the GLOBAL
    current for as long as it holds. With -MonitorOnly it requests nothing and
    only logs, which is the "none" condition.

.DESCRIPTION
    Every run of the benchmark needs granted_hns MEASURED over the capture
    window, never assumed from the request. This script is the one place that
    measurement comes from, in all three runtime conditions:

        none   .\Hold-TimerResolution.ps1 -MonitorOnly -LogFile <file>
        r5000  .\Hold-TimerResolution.ps1 -Hns 5000    -LogFile <file>
        r5070  .\Hold-TimerResolution.ps1 -Hns 5070    -LogFile <file>

    Run it in its OWN PowerShell window, start the workload, finish the
    capture, then press Enter in this window. It releases the request in a
    finally block (the kernel also drops it if the process dies) and prints
    what the global current was while it held. That value is granted_hns.

    Windows 11 may stop honouring the request of a process it considers
    invisible. This script opts out the documented way, SetProcessInformation
    with PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION in the ControlMask and
    0 in the StateMask, the same call SetTimerResolution.exe makes. Whether the
    opt-out held is not assumed either: the log shows it. If the global current
    changed during the capture, the run is not a clean run of its state.

    User mode only. No registry write, no BCD change, no driver.

.PARAMETER Hns
    The request in 100 ns units: 5000 for 0.500, 5070 for 0.507.

.PARAMETER MonitorOnly
    Request nothing. Log the global current only. The "none" condition.

.PARAMETER LogFile
    CSV written while running: utc,current_hns. Default hold.csv

.PARAMETER IntervalMs
    Sampling period of the global current. Default 1000.

.PARAMETER Seconds
    0 (default) runs until Enter. A positive value stops on its own.

.PARAMETER StopFile
    Unattended use. The hold ends as soon as this file exists. With it, Enter is
    not read, so the script also runs with no console. Run-Study.ps1 uses this.

.PARAMETER SummaryFile
    Unattended use. JSON written at the end: request, OUT parameter, opt-out,
    global before and after, and the count of every value the log saw.

.PARAMETER ParentPid
    Unattended use. The hold also ends if this process is gone, so a crashed
    caller never leaves a request behind.

.EXAMPLE
    .\Hold-TimerResolution.ps1 -Hns 5070 -LogFile "..\output\06_benchmark\hold_b01_S1.r5070_1.csv"
#>
[CmdletBinding()]
param(
    [int]    $Hns,
    [switch] $MonitorOnly,
    [string] $LogFile    = "hold.csv",
    [int]    $IntervalMs = 1000,
    [int]    $Seconds    = 0,
    [string] $StopFile    = "",
    [string] $SummaryFile = "",
    [int]    $ParentPid   = 0
)

$ErrorActionPreference = 'Stop'

# --- parameter validation -----------------------------------------------------
# No Mandatory attribute on purpose: a missing mandatory parameter makes
# PowerShell PROMPT, which hangs an unattended smoke test instead of failing it.
$hasHns = $PSBoundParameters.ContainsKey('Hns')
if ($hasHns -eq [bool]$MonitorOnly) { throw "Give exactly one of -Hns (5000 or 5070) or -MonitorOnly." }
if ($hasHns -and ($Hns -lt 1 -or $Hns -gt 156250)) { throw "Hns must be 1..156250 (got $Hns)." }
if ($IntervalMs -lt 100 -or $IntervalMs -gt 60000) { throw "IntervalMs must be 100..60000 (got $IntervalMs)." }
if ($Seconds -lt 0) { throw "Seconds must be >= 0 (got $Seconds)." }

# --- bindings -----------------------------------------------------------------
if (-not ("AlchemyTimerHold" -as [type])) {
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

public static class AlchemyTimerHold {
    [DllImport("ntdll.dll")]
    static extern int NtSetTimerResolution(uint DesiredResolution,
        [MarshalAs(UnmanagedType.U1)] bool SetResolution, ref uint CurrentResolution);

    [DllImport("ntdll.dll")]
    static extern int NtQueryTimerResolution(ref uint MinimumResolution,
        ref uint MaximumResolution, ref uint CurrentResolution);

    [StructLayout(LayoutKind.Sequential)]
    struct PROCESS_POWER_THROTTLING_STATE { public uint Version; public uint ControlMask; public uint StateMask; }

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool SetProcessInformation(IntPtr hProcess, int ProcessInformationClass,
        ref PROCESS_POWER_THROTTLING_STATE ProcessInformation, uint ProcessInformationSize);

    [DllImport("kernel32.dll")]
    static extern IntPtr GetCurrentProcess();

    public static int Set(uint hns, bool enable, out uint current) {
        current = 0;
        return NtSetTimerResolution(hns, enable, ref current);
    }

    public static int Query(out uint coarsest, out uint finest, out uint current) {
        // NAMING TRAP: MinimumResolution carries the LONGEST interval.
        coarsest = 0; finest = 0; current = 0;
        return NtQueryTimerResolution(ref coarsest, ref finest, ref current);
    }

    // ProcessPowerThrottling = 4, PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1,
    // PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION = 0x4. ControlMask set and
    // StateMask 0 means: always honour this process's timer resolution request.
    public static int AlwaysHonour() {
        PROCESS_POWER_THROTTLING_STATE s = new PROCESS_POWER_THROTTLING_STATE();
        s.Version = 1; s.ControlMask = 0x4; s.StateMask = 0;
        bool ok = SetProcessInformation(GetCurrentProcess(), 4, ref s,
            (uint)Marshal.SizeOf(typeof(PROCESS_POWER_THROTTLING_STATE)));
        return ok ? 0 : Marshal.GetLastWin32Error();
    }
}
'@
}

function Get-Current {
    [uint32]$co = 0; [uint32]$fi = 0; [uint32]$cu = 0
    $st = [AlchemyTimerHold]::Query([ref]$co, [ref]$fi, [ref]$cu)
    if ($st -ne 0) { throw ("NtQueryTimerResolution failed with NTSTATUS 0x{0:X8}" -f $st) }
    [pscustomobject]@{ Coarsest = $co; Finest = $fi; Current = $cu }
}

# --- request ------------------------------------------------------------------
$before = Get-Current
$optOut = "not applicable"
$outVal = "none"
if ($hasHns) {
    $e = [AlchemyTimerHold]::AlwaysHonour()
    # Error 87 is the expected answer before Windows 11: the flag is reported
    # Win11-only (R1, T3). Not fatal. The log is what shows whether the request held.
    $optOut = $(if ($e -eq 0) { "applied" }
                elseif ($e -eq 87) { "not supported on this build (87), expected before Windows 11" }
                else { "FAILED, Win32 error $e. Continuing; the log shows whether the request held" })
    [uint32]$ov = 0
    $st = [AlchemyTimerHold]::Set([uint32]$Hns, $true, [ref]$ov)
    if ($st -ne 0) { throw ("NtSetTimerResolution({0}, TRUE) failed with NTSTATUS 0x{1:X8}" -f $Hns, $st) }
    $outVal = $ov
}

$counts = @{}
$n = 0
try {
    "utc,current_hns" | Set-Content -Path $LogFile -Encoding UTF8
    Write-Host ""
    if ($hasHns) {
        Write-Host ("  requested         : {0} hns ({1} ms)" -f $Hns, ($Hns / 10000))
        Write-Host ("  OUT parameter     : {0} hns" -f $outVal)
        Write-Host ("  occlusion opt-out : {0}" -f $optOut)
    } else {
        Write-Host  "  MONITOR ONLY      : nothing requested, the 'none' condition"
    }
    Write-Host ("  global before     : {0} hns" -f $before.Current)
    Write-Host ("  global now        : {0} hns" -f (Get-Current).Current)
    Write-Host ("  logging to        : {0}" -f $LogFile)
    Write-Host ""
    if ($Seconds -gt 0) { Write-Host "  running for $Seconds s" }
    elseif ($StopFile) { Write-Host "  RUNNING until $StopFile exists." }
    else { Write-Host "  RUNNING. Start the workload, finish the capture, then press Enter HERE." }

    $startedUtc = (Get-Date).ToUniversalTime()
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($true) {
        $c = (Get-Current).Current
        $n++
        if ($counts.ContainsKey($c)) { $counts[$c]++ } else { $counts[$c] = 1 }
        ("{0},{1}" -f (Get-Date).ToUniversalTime().ToString("o"), $c) | Add-Content -Path $LogFile -Encoding UTF8
        if ($Seconds -gt 0 -and $sw.Elapsed.TotalSeconds -ge $Seconds) { break }
        if ($StopFile -and (Test-Path -LiteralPath $StopFile)) { break }
        if ($ParentPid -gt 0 -and -not (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue)) { break }
        if ($Seconds -eq 0 -and -not $StopFile -and [Console]::KeyAvailable) {
            if ([Console]::ReadKey($true).Key -eq 'Enter') { break }
        }
        Start-Sleep -Milliseconds $IntervalMs
    }
}
finally {
    if ($hasHns) {
        [uint32]$rv = 0
        $rs = [AlchemyTimerHold]::Set([uint32]$Hns, $false, [ref]$rv)
        if ($rs -ne 0) {
            Write-Warning ("RELEASE FAILED: NTSTATUS 0x{0:X8}. Close this window; the kernel drops the request when the process exits." -f $rs)
        }
    }
    $after = Get-Current
    $seen = @($counts.Keys | Sort-Object)
    Write-Host ""
    Write-Host ("  samples           : {0}" -f $n)
    Write-Host ("  global while run  : {0}" -f (($seen | ForEach-Object { "$_ x$($counts[$_])" }) -join ', '))
    if ($seen.Count -eq 1) {
        Write-Host ("  granted_hns       : {0}" -f $seen[0]) -ForegroundColor Green
    } elseif ($seen.Count -gt 1) {
        Write-Warning "the global current CHANGED while running. Check the log against the capture window; if it changed inside it, this is not a clean run of the state."
    }
    Write-Host ("  global after      : {0} hns (before: {1})" -f $after.Current, $before.Current)
    if ($hasHns -and $after.Current -lt $before.Current) {
        Write-Warning "after release the global current is FINER than before the hold: another process raised it meanwhile, or the release failed. revert_verified = false until it is explained."
    }
    Write-Host ""
    if ($SummaryFile) {
        $cnt = [ordered]@{}
        foreach ($k in $seen) { $cnt["$k"] = $counts[$k] }
        [ordered]@{
            requested_hns  = $(if ($hasHns) { $Hns } else { $null })
            monitor_only   = [bool]$MonitorOnly
            out_param_hns  = $(if ($hasHns) { $outVal } else { $null })
            optout         = $optOut
            release_status = $(if ($hasHns) { "0x{0:X8}" -f $rs } else { $null })
            coarsest_hns   = $before.Coarsest
            finest_hns     = $before.Finest
            before_hns     = $before.Current
            after_hns      = $after.Current
            samples        = $n
            counts         = $cnt
            started_utc    = $(if ($startedUtc) { $startedUtc.ToString("o") } else { $null })
            ended_utc      = (Get-Date).ToUniversalTime().ToString("o")
            log_file       = $LogFile
        } | ConvertTo-Json -Depth 4 | Set-Content -Path $SummaryFile -Encoding UTF8
    }
}
