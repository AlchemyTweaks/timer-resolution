<#
.SYNOPSIS
    Many timer resolution values, one question: at which GRANTED resolution does
    Sleep(1) stop needing an extra tick, under the load you actually run?

.DESCRIPTION
    The community method (micro-adjust-benchmark.ps1, often under Prime95) runs
    MeasureSleep once per REQUESTED value, keeps the mean and picks the lowest.
    That has four known defects: the x axis is the request, not the grant; the
    mean hides the extra-tick samples that make a value bistable; there is no
    replication and the order is fixed; and one load is treated as all loads.

    This sweep fixes all four:
      - records the GRANTED value before and after every step
      - keeps every sample, so the analysis can use the tail and the extra-tick
        rate instead of the mean
      - randomised order, several passes, fixed seed
      - one run per load, labelled: idle, prime95, game

    Two phases are measured for every value:
      aligned  the call is made right after waking on a tick edge, exactly the
               situation of MeasureSleep and of a Sleep(1) loop. This is where
               0.500 and 0.507 differ.
      random   the call is made at a uniformly random point inside the tick. This
               is a thread that did some work first. The prediction is about
               1 ms plus half a tick for every value.

    The measuring process makes the request itself, so the result is what a
    program that calls timeBeginPeriod gets, and, with GlobalTimerResolutionRequests
    active, what every program gets.

    User mode only. No registry write, no BCD change, no driver. The request is
    released in a finally block and dies with the process in any case.

    Analyse with analyze_precision_sweep.py.

.PARAMETER Load
    Label of the condition: idle, prime95, game, or any short word. Required.
.PARAMETER Start
    First value of the dense grid, 100 ns units. Default 4990.
.PARAMETER End
    Last value of the dense grid. Default 5100.
.PARAMETER Step
    Step of the dense grid. Default 2.
.PARAMETER Anchors
    Extra values outside the grid. Default 5150,5200,5300,5500,6000,7500,10000.
    The reference "no request" (0) is always added.
.PARAMETER Samples
    Aligned samples per value per pass. Default 300.
.PARAMETER RandomSamples
    Random-phase samples per value per pass. Default 100.
.PARAMETER Passes
    Full passes, each in a new random order. Default 3.
.PARAMETER GapMs
    Sleep before each sample, which puts the next call on a tick edge. Default 5.
.PARAMETER Priority
    Normal (default, a game thread), High, or Realtime (MeasureSleep's class).
.PARAMETER Seed
    Seed of the order and of the random phase. Default 20260925.
.PARAMETER OutDir
    Folder for <prefix>_raw.csv and <prefix>_meta.json. Default current folder.
.PARAMETER AllowContaminated
    Continue even if another process already holds a raised resolution at start.
    Only meaningful for -Load game, where the game itself may hold one.

.EXAMPLE
    .\Sweep-SleepPrecision.ps1 -Load idle    -OutDir "..\output\07_precision"
    .\Sweep-SleepPrecision.ps1 -Load prime95 -OutDir "..\output\07_precision"
    .\Sweep-SleepPrecision.ps1 -Load game    -OutDir "..\output\07_precision" -AllowContaminated
#>
[CmdletBinding()]
param(
    [string]   $Load,
    [int]      $Start         = 4990,
    [int]      $End           = 5100,
    [int]      $Step          = 2,
    [int[]]    $Anchors       = @(5150, 5200, 5300, 5500, 6000, 7500, 10000),
    [int]      $Samples       = 300,
    [int]      $RandomSamples = 100,
    [int]      $Passes        = 3,
    [int]      $GapMs         = 5,
    [ValidateSet('Normal', 'High', 'Realtime')]
    [string]   $Priority      = 'Normal',
    [int]      $Seed          = 20260925,
    [string]   $OutDir        = ".",
    [switch]   $AllowContaminated
)

$ErrorActionPreference = 'Stop'

# --- parameter validation -----------------------------------------------------
# No Mandatory attribute: a missing mandatory parameter makes PowerShell PROMPT,
# which hangs an unattended smoke test instead of failing it.
if (-not $Load -or $Load -notmatch '^[A-Za-z0-9_-]{1,24}$') {
    throw "Give -Load: idle, prime95, game, or another short word (letters, digits, _ or -)."
}
if ($Step -le 0)                    { throw "Step must be > 0 (got $Step)." }
if ($Start -lt 1 -or $Start -gt $End) { throw "Need 1 <= Start <= End (got $Start, $End)." }
if ($End -gt 156250)                { throw "End must be <= 156250 (got $End)." }
if ($Samples -lt 10 -or $RandomSamples -lt 0 -or $Passes -lt 1) { throw "Need Samples >= 10, RandomSamples >= 0, Passes >= 1." }
if ($GapMs -lt 1 -or $GapMs -gt 1000) { throw "GapMs must be 1..1000 (got $GapMs)." }
foreach ($a in $Anchors) { if ($a -lt 1 -or $a -gt 156250) { throw "Anchor $a out of range 1..156250." } }

# --- bindings -----------------------------------------------------------------
if (-not ("AlchemySleepSweep" -as [type])) {
Add-Type -TypeDefinition @'
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;

public static class AlchemySleepSweep {
    [DllImport("ntdll.dll")]
    static extern int NtSetTimerResolution(uint DesiredResolution,
        [MarshalAs(UnmanagedType.U1)] bool SetResolution, ref uint CurrentResolution);

    [DllImport("ntdll.dll")]
    static extern int NtQueryTimerResolution(ref uint MinimumResolution,
        ref uint MaximumResolution, ref uint CurrentResolution);

    [DllImport("kernel32.dll")]
    static extern void Sleep(uint dwMilliseconds);

    [DllImport("kernel32.dll")]
    static extern IntPtr GetCurrentProcess();

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool SetPriorityClass(IntPtr hProcess, uint dwPriorityClass);

    [DllImport("kernel32.dll")]
    static extern uint GetPriorityClass(IntPtr hProcess);

    public static int Set(uint hns, bool enable, out uint current) {
        current = 0;
        return NtSetTimerResolution(hns, enable, ref current);
    }

    public static int Query(out uint coarsest, out uint finest, out uint current) {
        // NAMING TRAP: MinimumResolution carries the LONGEST interval.
        coarsest = 0; finest = 0; current = 0;
        return NtQueryTimerResolution(ref coarsest, ref finest, ref current);
    }

    public static bool SetPriority(uint cls) { return SetPriorityClass(GetCurrentProcess(), cls); }
    public static uint GetPriority() { return GetPriorityClass(GetCurrentProcess()); }

    // n Sleep(1) durations in microseconds. Each sample starts by sleeping
    // gapMs, which returns on a tick edge. With randomPhase the thread then
    // spins a uniformly random fraction of one tick (tickHns) before the call.
    // Compiled, not interpreted: an interpreter between the wake and the call
    // would add tens of microseconds and move the very edge being measured.
    public static double[] Measure(int n, int gapMs, bool randomPhase, uint tickHns, int seed) {
        double[] res = new double[n];
        Random rng = new Random(seed);
        double toUs = 1e6 / Stopwatch.Frequency;
        long tickTicks = (long)(tickHns * 1e-7 * Stopwatch.Frequency);
        Sleep(1);                                   // first call lands mid-tick: discard
        for (int i = 0; i < n; i++) {
            Sleep((uint)gapMs);                     // wake on a tick edge
            if (randomPhase) {
                long until = Stopwatch.GetTimestamp() + (long)(rng.NextDouble() * tickTicks);
                while (Stopwatch.GetTimestamp() < until) { }
            }
            long t0 = Stopwatch.GetTimestamp();
            Sleep(1);
            long t1 = Stopwatch.GetTimestamp();
            res[i] = (t1 - t0) * toUs;
        }
        return res;
    }
}
'@
}

function Get-Timer {
    [uint32]$co = 0; [uint32]$fi = 0; [uint32]$cu = 0
    $st = [AlchemySleepSweep]::Query([ref]$co, [ref]$fi, [ref]$cu)
    if ($st -ne 0) { throw ("NtQueryTimerResolution failed with NTSTATUS 0x{0:X8}" -f $st) }
    [pscustomobject]@{ Coarsest = $co; Finest = $fi; Current = $cu }
}

function Try-Get([scriptblock]$b, $fallback = "unavailable") {
    try { $v = & $b; if ($null -eq $v -or "$v" -eq "") { return $fallback } return $v }
    catch { return "error: $($_.Exception.Message)" }
}

# --- values and order ---------------------------------------------------------
$grid = New-Object System.Collections.Generic.List[int]
for ($v = $Start; $v -le $End; $v += $Step) { $grid.Add($v) }
foreach ($a in $Anchors) { if (-not $grid.Contains($a)) { $grid.Add($a) } }
$grid.Add(0)                                        # 0 = no request, the reference
$values = @($grid | Sort-Object -Unique)

# --- preflight ----------------------------------------------------------------
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$entry = Get-Timer
if ($entry.Current -lt $entry.Coarsest) {
    $msg = "Another process already holds a raised resolution ($($entry.Current) hns, " +
           "coarsest $($entry.Coarsest)). Every value at or above it measures THEIR request."
    if (-not $AllowContaminated) {
        throw ($msg + " Close browsers, Discord, overlays and launchers, or pass -AllowContaminated " +
               "for -Load game, where the game itself may hold one.")
    }
    Write-Warning $msg
}

$inv = [System.Globalization.CultureInfo]::InvariantCulture
$classes = @{ Normal = 0x20; High = 0x80; Realtime = 0x100 }
$priorityBefore = [AlchemySleepSweep]::GetPriority()
$stamp  = (Get-Date).ToString("yyyyMMdd-HHmmss")
$prefix = "precision_{0}_{1}_{2}" -f $Load, $Priority.ToLower(), $stamp
$raw    = Join-Path $OutDir "${prefix}_raw.csv"
$meta   = Join-Path $OutDir "${prefix}_meta.json"
$kernel = 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\kernel'

$info = [ordered]@{
    generator         = "Sweep-SleepPrecision.ps1"
    started_utc       = (Get-Date).ToUniversalTime().ToString("o")
    load              = $Load
    priority_request  = $Priority
    build             = Try-Get { $cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'; "$($cv.CurrentBuildNumber).$($cv.UBR)" }
    cpu               = Try-Get { (Get-CimInstance Win32_Processor | Select-Object -First 1).Name }
    cpu_load_start    = Try-Get { (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average }
    power_scheme      = Try-Get { (& powercfg /getactivescheme) -join ' ' }
    global_key        = Try-Get { (Get-ItemProperty $kernel -ErrorAction Stop).GlobalTimerResolutionRequests } "absent"
    qpc_hz            = [System.Diagnostics.Stopwatch]::Frequency
    coarsest_hns      = $entry.Coarsest
    finest_hns        = $entry.Finest
    entry_current_hns = $entry.Current
    gap_ms            = $GapMs
    samples_aligned   = $Samples
    samples_random    = $RandomSamples
    passes            = $Passes
    seed              = $Seed
    values_hns        = $values
}

"pass,order,requested_hns,granted_pre_hns,granted_post_hns,phase,sample,duration_us" |
    Set-Content -Path $raw -Encoding UTF8

$sw = [Diagnostics.Stopwatch]::StartNew()
$held = $null
try {
    if (-not [AlchemySleepSweep]::SetPriority([uint32]$classes[$Priority])) {
        Write-Warning "SetPriorityClass($Priority) refused. Realtime needs an elevated shell."
    }
    $info.priority_class_achieved = ('0x{0:X}' -f [AlchemySleepSweep]::GetPriority())

    Write-Host ""
    Write-Host ("  load {0}, priority {1}, {2} values x {3} passes, {4}+{5} samples each" -f `
                $Load, $Priority, $values.Count, $Passes, $Samples, $RandomSamples)
    Write-Host ("  entry current {0} hns, key {1}" -f $entry.Current, $info.global_key)
    Write-Host ""

    for ($p = 1; $p -le $Passes; $p++) {
        $rng   = New-Object System.Random ($Seed + $p)
        $order = @($values | Sort-Object { $rng.Next() })
        $k = 0
        foreach ($v in $order) {
            $k++
            if ($v -gt 0) {
                [uint32]$ov = 0
                $st = [AlchemySleepSweep]::Set([uint32]$v, $true, [ref]$ov)
                if ($st -ne 0) { throw ("NtSetTimerResolution({0}, TRUE) failed with NTSTATUS 0x{1:X8}" -f $v, $st) }
                $held = $v
            }
            Start-Sleep -Milliseconds 50
            $pre = (Get-Timer).Current
            $seedV = $Seed + 1000 * $p + $k
            $al = [AlchemySleepSweep]::Measure($Samples, $GapMs, $false, [uint32]$pre, $seedV)
            $rd = @()
            if ($RandomSamples -gt 0) {
                $rd = [AlchemySleepSweep]::Measure($RandomSamples, $GapMs, $true, [uint32]$pre, $seedV + 7)
            }
            $post = (Get-Timer).Current
            if ($v -gt 0) {
                [uint32]$rv = 0
                [void][AlchemySleepSweep]::Set([uint32]$v, $false, [ref]$rv)
                $held = $null
            }

            # InvariantCulture, not -f: on a Greek or German system -f writes 1013,457
            # and the comma splits the CSV column.
            $lines = New-Object System.Collections.Generic.List[string]
            for ($i = 0; $i -lt $al.Length; $i++) {
                $lines.Add([string]::Format($inv, "{0},{1},{2},{3},{4},aligned,{5},{6:F3}", $p, $k, $v, $pre, $post, $i, $al[$i]))
            }
            for ($i = 0; $i -lt $rd.Length; $i++) {
                $lines.Add([string]::Format($inv, "{0},{1},{2},{3},{4},random,{5},{6:F3}", $p, $k, $v, $pre, $post, $i, $rd[$i]))
            }
            [System.IO.File]::AppendAllLines((Resolve-Path $raw).Path, $lines)

            $sorted = @($al | Sort-Object)
            $med = $sorted[[int][math]::Floor(($sorted.Count - 1) / 2)]
            $p99 = $sorted[[int][math]::Floor(0.99 * ($sorted.Count - 1))]
            $flag = $(if ($pre -ne $post) { "  GRANT CHANGED $pre->$post" } else { "" })
            Write-Host ("  pass {0} {1,3}/{2}  req {3,6}  granted {4,6}  aligned p50 {5,9:F1} us  p99 {6,9:F1} us{7}" -f `
                        $p, $k, $order.Count, $v, $pre, $med, $p99, $flag)
        }
    }
}
finally {
    if ($null -ne $held) {
        [uint32]$rv = 0
        [void][AlchemySleepSweep]::Set([uint32]$held, $false, [ref]$rv)
    }
    [void][AlchemySleepSweep]::SetPriority([uint32]$priorityBefore)
    $info.finished_utc   = (Get-Date).ToUniversalTime().ToString("o")
    $info.minutes        = [math]::Round($sw.Elapsed.TotalMinutes, 2)
    $info.cpu_load_end   = Try-Get { (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average }
    $info.exit_current_hns = (Get-Timer).Current
    $info | ConvertTo-Json -Depth 4 | Set-Content -Path $meta -Encoding UTF8
    Write-Host ""
    Write-Host "  raw  : $raw"
    Write-Host "  meta : $meta"
    Write-Host ("  took {0} min. Exit current {1} hns." -f $info.minutes, $info.exit_current_hns)
    if ($Load -eq 'prime95' -and "$($info.cpu_load_end)" -match '^\d' -and [double]$info.cpu_load_end -lt 90) {
        Write-Warning "cpu load at the end was $($info.cpu_load_end)%: Prime95 was probably not running on every thread."
    }
    Write-Host ""
}
