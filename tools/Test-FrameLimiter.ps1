<#
.SYNOPSIS
    Does the timer resolution value change frame pacing? Depends on HOW the frame
    limiter waits. This measures the three ways a limiter can wait, at several
    resolutions and frame rates, with nothing else in the way.

.DESCRIPTION
    A Sleep(1) sweep tells you where Sleep(1) stops needing an extra tick. It does
    not tell you whether a game paces better. That depends on the limiter:

      naive    while (now < deadline) Sleep(1)
               Overshoots by up to one whole Sleep. The only case where the
               resolution value can move frametimes directly.
      hybrid   Sleep(1) until a margin before the deadline, then spin
               The pattern of RTSS-style limiters. Precise at any resolution; a
               coarser Sleep only costs more spinning, measured as spin_us.
      hires    CreateWaitableTimerExW with CREATE_WAITABLE_TIMER_HIGH_RESOLUTION
               (Windows 10 1803 and later). Does not go through the global tick
               at all. The prediction is that the resolution value does not
               matter here.

    Each frame: simulated work (a spin of WorkFraction of the frame time, with
    +-10 percent jitter), then the wait. Deadlines advance on a fixed cadence and
    resynchronise if a frame is more than one frame late. The frame interval is
    measured with QueryPerformanceCounter.

    The process makes the timer request itself: a game that calls
    timeBeginPeriod, or any game when GlobalTimerResolutionRequests is active.
    Resolution 0 means no request, i.e. a game that asks for nothing, with the
    key off, on Windows 10 2004 or later.

    User mode only. No registry write, no BCD change, no driver.

    Analyse with analyze_precision_sweep.py --limiter.

.PARAMETER Load
    Label of the condition: idle, prime95, game, or any short word. Required.
.PARAMETER Resolutions
    Requests in 100 ns units. 0 = no request. Default 0,10000,5000,5070.
.PARAMETER Fps
    Target frame rates. Default 144,240.
.PARAMETER Strategies
    naive, hybrid, hires. Default all three.
.PARAMETER Frames
    Frames per combination. Default 1500.
.PARAMETER WorkFraction
    Share of the frame time spent in simulated work. Default 0.5.
.PARAMETER HybridMarginUs
    The hybrid strategy stops sleeping this long before the deadline. Default 2000.
.PARAMETER Priority
    Normal (default), High, or Realtime.
.PARAMETER Seed
    Seed of the order and of the work jitter. Default 20260925.
.PARAMETER OutDir
    Folder for <prefix>_raw.csv and <prefix>_meta.json.

.EXAMPLE
    .\Test-FrameLimiter.ps1 -Load idle -OutDir "..\output\07_precision"
#>
[CmdletBinding()]
param(
    [string]   $Load,
    [int[]]    $Resolutions    = @(0, 10000, 5000, 5070),
    [int[]]    $Fps            = @(144, 240),
    [string[]] $Strategies     = @('naive', 'hybrid', 'hires'),
    [int]      $Frames         = 1500,
    [double]   $WorkFraction   = 0.5,
    [int]      $HybridMarginUs = 2000,
    [ValidateSet('Normal', 'High', 'Realtime')]
    [string]   $Priority       = 'Normal',
    [int]      $Seed           = 20260925,
    [string]   $OutDir         = ".",
    [switch]   $AllowContaminated
)

$ErrorActionPreference = 'Stop'

if (-not $Load -or $Load -notmatch '^[A-Za-z0-9_-]{1,24}$') {
    throw "Give -Load: idle, prime95, game, or another short word (letters, digits, _ or -)."
}
foreach ($r in $Resolutions) { if ($r -lt 0 -or $r -gt 156250) { throw "Resolution $r out of range 0..156250." } }
foreach ($f in $Fps) { if ($f -lt 10 -or $f -gt 1000) { throw "Fps $f out of range 10..1000." } }
foreach ($s in $Strategies) { if ($s -notin @('naive', 'hybrid', 'hires')) { throw "Unknown strategy '$s'. Use naive, hybrid, hires." } }
if ($Frames -lt 50) { throw "Frames must be >= 50 (got $Frames)." }
if ($WorkFraction -lt 0 -or $WorkFraction -gt 0.9) { throw "WorkFraction must be 0..0.9 (got $WorkFraction)." }
if ($HybridMarginUs -lt 0) { throw "HybridMarginUs must be >= 0." }

if (-not ("AlchemyFrameLimiter" -as [type])) {
Add-Type -TypeDefinition @'
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;

public static class AlchemyFrameLimiter {
    [DllImport("ntdll.dll")]
    static extern int NtSetTimerResolution(uint DesiredResolution,
        [MarshalAs(UnmanagedType.U1)] bool SetResolution, ref uint CurrentResolution);

    [DllImport("ntdll.dll")]
    static extern int NtQueryTimerResolution(ref uint MinimumResolution,
        ref uint MaximumResolution, ref uint CurrentResolution);

    [DllImport("kernel32.dll")]
    static extern void Sleep(uint dwMilliseconds);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern IntPtr CreateWaitableTimerExW(IntPtr lpTimerAttributes, string lpTimerName,
        uint dwFlags, uint dwDesiredAccess);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool SetWaitableTimer(IntPtr hTimer, ref long lpDueTime, int lPeriod,
        IntPtr pfnCompletionRoutine, IntPtr lpArgToCompletionRoutine,
        [MarshalAs(UnmanagedType.Bool)] bool fResume);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern uint WaitForSingleObject(IntPtr hHandle, uint dwMilliseconds);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CloseHandle(IntPtr hObject);

    [DllImport("kernel32.dll")]
    static extern IntPtr GetCurrentProcess();

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool SetPriorityClass(IntPtr hProcess, uint dwPriorityClass);

    [DllImport("kernel32.dll")]
    static extern uint GetPriorityClass(IntPtr hProcess);

    const uint CREATE_WAITABLE_TIMER_HIGH_RESOLUTION = 0x00000002;
    const uint TIMER_ALL_ACCESS = 0x001F0003;
    const uint INFINITE = 0xFFFFFFFF;

    public static int Set(uint hns, bool enable, out uint current) {
        current = 0;
        return NtSetTimerResolution(hns, enable, ref current);
    }

    public static int Query(out uint coarsest, out uint finest, out uint current) {
        coarsest = 0; finest = 0; current = 0;
        return NtQueryTimerResolution(ref coarsest, ref finest, ref current);
    }

    public static bool SetPriority(uint cls) { return SetPriorityClass(GetCurrentProcess(), cls); }
    public static uint GetPriority() { return GetPriorityClass(GetCurrentProcess()); }

    // True when the high-resolution waitable timer exists on this build.
    public static bool HiresAvailable() {
        IntPtr h = CreateWaitableTimerExW(IntPtr.Zero, null, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS);
        if (h == IntPtr.Zero) return false;
        CloseHandle(h);
        return true;
    }

    // strategy: 0 naive, 1 hybrid, 2 hires. Returns per-frame interval, spin
    // and wait in microseconds through the three output arrays.
    public static void Run(int frames, double targetUs, double workFrac, int strategy,
                           double marginUs, int seed,
                           double[] intervalUs, double[] spinUs, double[] waitUs) {
        long f = Stopwatch.Frequency;
        double toUs = 1e6 / f;
        long target = (long)(targetUs * f / 1e6);
        long margin = (long)(marginUs * f / 1e6);
        Random rng = new Random(seed);
        IntPtr timer = IntPtr.Zero;
        if (strategy == 2) {
            timer = CreateWaitableTimerExW(IntPtr.Zero, null, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS);
            if (timer == IntPtr.Zero) throw new InvalidOperationException("high-resolution waitable timer unavailable");
        }
        try {
            long prev = Stopwatch.GetTimestamp();
            long next = prev + target;
            for (int i = 0; i < frames; i++) {
                long workEnd = Stopwatch.GetTimestamp() + (long)(target * workFrac * (0.9 + 0.2 * rng.NextDouble()));
                while (Stopwatch.GetTimestamp() < workEnd) { }
                long waitStart = Stopwatch.GetTimestamp();
                long spin = 0;
                if (strategy == 0) {
                    while (Stopwatch.GetTimestamp() < next) Sleep(1);
                } else if (strategy == 1) {
                    while (next - Stopwatch.GetTimestamp() > margin) Sleep(1);
                    long s0 = Stopwatch.GetTimestamp();
                    while (Stopwatch.GetTimestamp() < next) { }
                    spin = Stopwatch.GetTimestamp() - s0;
                } else {
                    long rem = next - Stopwatch.GetTimestamp();
                    if (rem > 0) {
                        long due = -(long)(rem * 1e7 / f);          // relative, 100 ns units
                        if (due < 0) {
                            SetWaitableTimer(timer, ref due, 0, IntPtr.Zero, IntPtr.Zero, false);
                            WaitForSingleObject(timer, INFINITE);
                        }
                    }
                }
                long t = Stopwatch.GetTimestamp();
                intervalUs[i] = (t - prev) * toUs;
                spinUs[i] = spin * toUs;
                waitUs[i] = (t - waitStart) * toUs;
                prev = t;
                next += target;
                if (t - next > target) next = t + target;      // more than a frame late: resync
            }
        } finally {
            if (timer != IntPtr.Zero) CloseHandle(timer);
        }
    }
}
'@
}

function Get-Timer {
    [uint32]$co = 0; [uint32]$fi = 0; [uint32]$cu = 0
    $st = [AlchemyFrameLimiter]::Query([ref]$co, [ref]$fi, [ref]$cu)
    if ($st -ne 0) { throw ("NtQueryTimerResolution failed with NTSTATUS 0x{0:X8}" -f $st) }
    [pscustomobject]@{ Coarsest = $co; Finest = $fi; Current = $cu }
}

function Try-Get([scriptblock]$b, $fallback = "unavailable") {
    try { $v = & $b; if ($null -eq $v -or "$v" -eq "") { return $fallback } return $v }
    catch { return "error: $($_.Exception.Message)" }
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$entry = Get-Timer
if ($entry.Current -lt $entry.Coarsest) {
    $msg = "Another process already holds a raised resolution ($($entry.Current) hns). The 'no request' row would measure THEIR request."
    if (-not $AllowContaminated) { throw ($msg + " Close it, or pass -AllowContaminated for -Load game.") }
    Write-Warning $msg
}

$hires = [AlchemyFrameLimiter]::HiresAvailable()
$codes = @{ naive = 0; hybrid = 1; hires = 2 }
$plan = New-Object System.Collections.Generic.List[object]
foreach ($r in $Resolutions) { foreach ($f in $Fps) { foreach ($s in $Strategies) {
    if ($s -eq 'hires' -and -not $hires) { continue }
    $plan.Add([pscustomobject]@{ Res = $r; Fps = $f; Strategy = $s })
} } }
$rng = New-Object System.Random ($Seed)
$plan = @($plan | Sort-Object { $rng.Next() })

$inv = [System.Globalization.CultureInfo]::InvariantCulture
$classes = @{ Normal = 0x20; High = 0x80; Realtime = 0x100 }
$priorityBefore = [AlchemyFrameLimiter]::GetPriority()
$stamp  = (Get-Date).ToString("yyyyMMdd-HHmmss")
$prefix = "limiter_{0}_{1}_{2}" -f $Load, $Priority.ToLower(), $stamp
$raw    = Join-Path $OutDir "${prefix}_raw.csv"
$meta   = Join-Path $OutDir "${prefix}_meta.json"

$info = [ordered]@{
    generator        = "Test-FrameLimiter.ps1"
    started_utc      = (Get-Date).ToUniversalTime().ToString("o")
    load             = $Load
    priority_request = $Priority
    build            = Try-Get { $cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'; "$($cv.CurrentBuildNumber).$($cv.UBR)" }
    cpu_load_start   = Try-Get { (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average }
    qpc_hz           = [System.Diagnostics.Stopwatch]::Frequency
    hires_available  = $hires
    entry_current_hns = $entry.Current
    frames           = $Frames
    work_fraction    = $WorkFraction
    hybrid_margin_us = $HybridMarginUs
    seed             = $Seed
}

"order,strategy,fps,requested_hns,granted_hns,frame,interval_us,spin_us,wait_us" |
    Set-Content -Path $raw -Encoding UTF8

$held = $null
$sw = [Diagnostics.Stopwatch]::StartNew()
try {
    if (-not [AlchemyFrameLimiter]::SetPriority([uint32]$classes[$Priority])) {
        Write-Warning "SetPriorityClass($Priority) refused."
    }
    $info.priority_class_achieved = ('0x{0:X}' -f [AlchemyFrameLimiter]::GetPriority())
    if (-not $hires) { Write-Warning "high-resolution waitable timer not available on this build: 'hires' skipped." }
    Write-Host ""
    Write-Host ("  load {0}, {1} combinations x {2} frames" -f $Load, $plan.Count, $Frames)
    Write-Host ""
    $k = 0
    foreach ($c in $plan) {
        $k++
        if ($c.Res -gt 0) {
            [uint32]$ov = 0
            $st = [AlchemyFrameLimiter]::Set([uint32]$c.Res, $true, [ref]$ov)
            if ($st -ne 0) { throw ("NtSetTimerResolution({0}, TRUE) failed with NTSTATUS 0x{1:X8}" -f $c.Res, $st) }
            $held = $c.Res
        }
        Start-Sleep -Milliseconds 50
        $g = (Get-Timer).Current
        $iv = New-Object double[] $Frames
        $sp = New-Object double[] $Frames
        $wt = New-Object double[] $Frames
        [AlchemyFrameLimiter]::Run($Frames, 1e6 / $c.Fps, $WorkFraction, $codes[$c.Strategy],
                                   $HybridMarginUs, $Seed + $k, $iv, $sp, $wt)
        if ($c.Res -gt 0) {
            [uint32]$rv = 0
            [void][AlchemyFrameLimiter]::Set([uint32]$c.Res, $false, [ref]$rv)
            $held = $null
        }
        $lines = New-Object System.Collections.Generic.List[string]
        for ($i = 0; $i -lt $Frames; $i++) {
            # InvariantCulture, not -f: a decimal comma would split the CSV column
            $lines.Add([string]::Format($inv, "{0},{1},{2},{3},{4},{5},{6:F3},{7:F3},{8:F3}", $k, $c.Strategy, $c.Fps, $c.Res, $g, $i, $iv[$i], $sp[$i], $wt[$i]))
        }
        [System.IO.File]::AppendAllLines((Resolve-Path $raw).Path, $lines)
        $target = 1e6 / $c.Fps
        $err = @($iv | ForEach-Object { [math]::Abs($_ - $target) } | Sort-Object)
        $p99 = $err[[int][math]::Floor(0.99 * ($err.Count - 1))]
        Write-Host ("  {0,2}/{1}  {2,-6} {3,4} fps  req {4,6}  granted {5,6}  p99 |error| {6,8:F1} us" -f `
                    $k, $plan.Count, $c.Strategy, $c.Fps, $c.Res, $g, $p99)
    }
}
finally {
    if ($null -ne $held) {
        [uint32]$rv = 0
        [void][AlchemyFrameLimiter]::Set([uint32]$held, $false, [ref]$rv)
    }
    [void][AlchemyFrameLimiter]::SetPriority([uint32]$priorityBefore)
    $info.finished_utc = (Get-Date).ToUniversalTime().ToString("o")
    $info.minutes      = [math]::Round($sw.Elapsed.TotalMinutes, 2)
    $info.cpu_load_end = Try-Get { (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average }
    $info.exit_current_hns = (Get-Timer).Current
    $info | ConvertTo-Json -Depth 4 | Set-Content -Path $meta -Encoding UTF8
    Write-Host ""
    Write-Host "  raw  : $raw"
    Write-Host "  meta : $meta"
    Write-Host ("  took {0} min. Exit current {1} hns." -f $info.minutes, $info.exit_current_hns)
    Write-Host ""
}
