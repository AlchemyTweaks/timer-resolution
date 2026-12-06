<#
.SYNOPSIS
    Runs the decisive experiment of 2.8: does an ignored timer-resolution request
    leave the system-wide minimum, or only stop benefiting its own process?

.DESCRIPTION
    Three roles, three separate processes.

      REQUESTER  holds a known request                   (child PowerShell)
      SUBJECT    holds the same request, gets quarantined (child PowerShell)
      OBSERVER   never requests anything, only reads      (this process)

    The observer must never have called NtSetTimerResolution. This script does not.
    It only ever calls NtQueryTimerResolution, which is read-only.

    Everything is user mode and in-process. No registry write, no BCD, no driver,
    no elevation required. All state dies with the child processes.

    Windows 11 only. PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION is documented
    on the SetProcessInformation reference page; on Windows 10 the call may return
    ERROR_INVALID_PARAMETER. Use -AllowWindows10 to test that on purpose and record
    the result, which is itself an open question in R13 section 5.4.

.PARAMETER RequestHns
    The resolution both children request, in 100 ns units. Default 5000 = 0.5 ms.

.PARAMETER Repeats
    How many times to run the 7-step sequence. Default 3.

.PARAMETER OutFile
    CSV output path. Default .\quarantine.csv

.EXAMPLE
    .\Test-TimerQuarantine.ps1
    .\Test-TimerQuarantine.ps1 -RequestHns 10000 -Repeats 5 -OutFile q.csv
#>

[CmdletBinding()]
param(
    [int]$RequestHns = 5000,
    [int]$Repeats = 3,
    [string]$OutFile = ".\quarantine.csv",
    [switch]$AllowWindows10
)

$ErrorActionPreference = 'Stop'

# Every child this script starts is registered here and killed in the trap and
# in the final block. A REQUESTER left alive after an aborted run holds a raised
# resolution and silently contaminates every later measurement on this machine.
$script:SpawnedChildren = New-Object System.Collections.Generic.List[object]
function Register-Child($proc) { if ($proc) { [void]$script:SpawnedChildren.Add($proc) } }
function Stop-AllChildren {
    foreach ($c in $script:SpawnedChildren) {
        try { if ($c -and -not $c.HasExited) { $c.Kill(); [void]$c.WaitForExit(3000) } } catch { }
    }
    $script:SpawnedChildren.Clear()
}
trap { Stop-AllChildren; throw }

# ---------------------------------------------------------------- interop

$Interop = @'
using System;
using System.Runtime.InteropServices;

public static class TQ
{
    [DllImport("ntdll.dll")]
    public static extern int NtQueryTimerResolution(out uint Min, out uint Max, out uint Cur);

    [DllImport("ntdll.dll")]
    public static extern int NtSetTimerResolution(uint Requested, bool Set, out uint Actual);

    [StructLayout(LayoutKind.Sequential)]
    public struct PowerThrottlingState
    {
        public uint Version;
        public uint ControlMask;
        public uint StateMask;
    }

    public const uint CURRENT_VERSION = 1;
    public const uint IGNORE_TIMER_RESOLUTION = 0x4;
    public const uint PROCESS_SET_INFORMATION = 0x0200;
    public const uint PROCESS_SET_LIMITED_INFORMATION = 0x2000;
    public const uint PROCESS_QUERY_LIMITED_INFORMATION = 0x1000;

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr OpenProcess(uint access, bool inherit, int pid);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool CloseHandle(IntPtr h);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool SetProcessInformation(
        IntPtr h, int cls, ref PowerThrottlingState info, int size);

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool GetProcessInformation(
        IntPtr h, int cls, ref PowerThrottlingState info, int size);

    public const int ProcessPowerThrottling = 4;
}
'@

if (-not ("TQ" -as [type])) { Add-Type -TypeDefinition $Interop }

# ---------------------------------------------------------------- helpers

function Get-Granted {
    $min = 0; $max = 0; $cur = 0
    [void][TQ]::NtQueryTimerResolution([ref]$min, [ref]$max, [ref]$cur)
    return $cur
}

function Set-Quarantine {
    param([int]$ProcessId, [bool]$Ignore)

    $access = [TQ]::PROCESS_QUERY_LIMITED_INFORMATION -bor
              [TQ]::PROCESS_SET_INFORMATION -bor
              [TQ]::PROCESS_SET_LIMITED_INFORMATION
    $h = [TQ]::OpenProcess($access, $false, $ProcessId)
    if ($h -eq [IntPtr]::Zero) {
        return [pscustomobject]@{ ok=$false; err=[Runtime.InteropServices.Marshal]::GetLastWin32Error()
                                  control=''; state='' }
    }
    try {
        $size = [Runtime.InteropServices.Marshal]::SizeOf([type][TQ+PowerThrottlingState])

        $desired = New-Object TQ+PowerThrottlingState
        $desired.Version     = [TQ]::CURRENT_VERSION
        $desired.ControlMask = [TQ]::IGNORE_TIMER_RESOLUTION
        $desired.StateMask   = if ($Ignore) { [TQ]::IGNORE_TIMER_RESOLUTION } else { 0 }

        $ok  = [TQ]::SetProcessInformation($h, [TQ]::ProcessPowerThrottling, [ref]$desired, $size)
        $err = if ($ok) { 0 } else { [Runtime.InteropServices.Marshal]::GetLastWin32Error() }

        # read back: never trust a write you did not verify
        $after = New-Object TQ+PowerThrottlingState
        $after.Version = [TQ]::CURRENT_VERSION
        $rb = [TQ]::GetProcessInformation($h, [TQ]::ProcessPowerThrottling, [ref]$after, $size)

        return [pscustomobject]@{
            ok      = $ok
            err     = $err
            control = if ($rb) { "0x{0:X}" -f $after.ControlMask } else { 'unreadable' }
            state   = if ($rb) { "0x{0:X}" -f $after.StateMask }   else { 'unreadable' }
        }
    }
    finally { [void][TQ]::CloseHandle($h) }
}

function Start-Holder {
    param([int]$Hns)
    # A child that requests and holds, until told to release via its stdin.
    # The code goes in -EncodedCommand. Fed through stdin with -Command -, a
    # multi-line script waits for a terminating blank line and never runs.
    $code = @"
`$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class H {
  [DllImport("ntdll.dll")] public static extern int NtSetTimerResolution(uint r, bool s, out uint a);
}
'@
`$a = 0
`$st = [H]::NtSetTimerResolution($Hns, `$true, [ref]`$a)
if (`$st -ne 0) { Write-Output "FAILED `$st"; exit 1 }
Write-Output "HOLDING `$a"
while (`$true) {
  `$line = [Console]::In.ReadLine()
  if (`$null -eq `$line -or `$line -eq 'RELEASE') { break }
}
[void][H]::NtSetTimerResolution($Hns, `$false, [ref]`$a)
Write-Output 'RELEASED'
"@
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = (Get-Process -Id $PID).Path
    $psi.Arguments = "-NoProfile -NonInteractive -EncodedCommand " +
                     [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($code))
    $psi.RedirectStandardInput  = $true
    $psi.RedirectStandardOutput = $true
    $psi.UseShellExecute = $false
    $p = [Diagnostics.Process]::Start($psi)
    Register-Child $p
    # Wait for HOLDING, at most 30 s. A child that never holds makes every later
    # step meaningless, so the run stops instead of recording it.
    $line = $null
    $deadline = [DateTime]::UtcNow.AddSeconds(30)
    while ([DateTime]::UtcNow -lt $deadline) {
        $t = $p.StandardOutput.ReadLineAsync()
        $ms = [int][Math]::Max(1, ($deadline - [DateTime]::UtcNow).TotalMilliseconds)
        if (-not $t.Wait($ms)) { break }
        $line = $t.Result
        if ($null -eq $line -or $line -match '^HOLDING') { break }
    }
    if ($line -notmatch '^HOLDING') {
        try { $p.Kill() } catch { }
        throw "A holder child did not report HOLDING within 30 s. Nothing after this point would be valid."
    }
    Start-Sleep -Milliseconds 250
    return $p
}

function Stop-Holder {
    param($Proc)
    try {
        $Proc.StandardInput.WriteLine('RELEASE')
        $Proc.StandardInput.Flush()
        if (-not $Proc.WaitForExit(3000)) { $Proc.Kill() }
    } catch { try { $Proc.Kill() } catch {} }
    Start-Sleep -Milliseconds 250
}

# ---------------------------------------------------------------- preflight

$os = Get-CimInstance Win32_OperatingSystem
$build = [int](Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').CurrentBuildNumber
$ubr   = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').UBR
$isWin11 = $build -ge 22000

Write-Host ""
Write-Host "  Timer quarantine probe" -ForegroundColor Cyan
Write-Host "  $($os.Caption)  build $build.$ubr"
Write-Host ""

if (-not $isWin11 -and -not $AllowWindows10) {
    Write-Host "  Build $build is not Windows 11." -ForegroundColor Yellow
    Write-Host "  PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION may return ERROR_INVALID_PARAMETER."
    Write-Host "  Re-run with -AllowWindows10 to test that deliberately and record the error code."
    Write-Host "  That result answers R13 section 5.4 and is worth having."
    return
}

# Contamination check. Any of these raises the timer and invalidates the run.
$noisy = 'chrome|msedge|firefox|brave|opera|vivaldi|Discord|Spotify|steam|EpicGames|' +
         'Battle\.net|RiotClient|obs64|obs32|Teams|nvcontainer|iCUE|lghub'
$found = Get-Process | Where-Object { $_.ProcessName -match $noisy } |
         Select-Object -ExpandProperty ProcessName -Unique
if ($found) {
    Write-Host "  STOP. These processes raise timer resolution and will contaminate the run:" -ForegroundColor Red
    $found | ForEach-Object { Write-Host "     $_" -ForegroundColor Red }
    Write-Host ""
    Write-Host "  Close them and run again. Do not interpret a contaminated run." -ForegroundColor Red
    return
}

$min = 0; $max = 0; $cur = 0
[void][TQ]::NtQueryTimerResolution([ref]$min, [ref]$max, [ref]$cur)
Write-Host ("  bounds: coarsest {0} hns, finest {1} hns, current {2} hns" -f $min, $max, $cur)
Write-Host ("  request under test: {0} hns ({1} ms)" -f $RequestHns, ($RequestHns / 10000))
Write-Host ""

$rows = New-Object Collections.Generic.List[object]
$defaultHns = Get-Granted

# ---------------------------------------------------------------- sequence

function Add-Row {
    param([int]$Rep, [int]$Step, [string]$Label,
          [string]$ReqHold, [string]$SubHold, [string]$Quar,
          [int]$Granted, $Policy)
    $script:rows.Add([pscustomobject]@{
        repeat                = $Rep
        step                  = $Step
        label                 = $Label
        requester_holding     = $ReqHold
        subject_holding       = $SubHold
        subject_quarantined   = $Quar
        observer_granted_hns  = $Granted
        observer_granted_ms   = [math]::Round($Granted / 10000, 4)
        setinfo_ok            = if ($Policy) { $Policy.ok }      else { '' }
        setinfo_lasterror     = if ($Policy) { $Policy.err }     else { '' }
        readback_controlmask  = if ($Policy) { $Policy.control } else { '' }
        readback_statemask    = if ($Policy) { $Policy.state }   else { '' }
        build                 = "$build.$ubr"
    })
    $ms = [math]::Round($Granted / 10000, 4)
    Write-Host ("   {0}.{1}  {2,-34} granted {3,7} hns  ({4} ms)" -f $Rep, $Step, $Label, $Granted, $ms)
}

for ($rep = 1; $rep -le $Repeats; $rep++) {
    Write-Host "  --- repeat $rep of $Repeats ---" -ForegroundColor DarkGray

    Add-Row $rep 1 'baseline, nobody requesting' 'no' 'no' 'no' (Get-Granted) $null

    $requester = Start-Holder -Hns $RequestHns
    Add-Row $rep 2 'REQUESTER holding' 'yes' 'no' 'no' (Get-Granted) $null

    $subject = Start-Holder -Hns $RequestHns
    Add-Row $rep 3 'SUBJECT holding too' 'yes' 'yes' 'no' (Get-Granted) $null

    $pol = Set-Quarantine -ProcessId $subject.Id -Ignore $true
    if (-not $pol.ok) {
        Write-Host ("   SetProcessInformation failed, error {0}. Recording and stopping this repeat." -f $pol.err) -ForegroundColor Yellow
        Add-Row $rep 4 'quarantine FAILED' 'yes' 'yes' 'failed' (Get-Granted) $pol
        Stop-Holder $subject; Stop-Holder $requester
        continue
    }
    Start-Sleep -Milliseconds 500
    Add-Row $rep 4 'SUBJECT quarantined' 'yes' 'yes' 'yes' (Get-Granted) $pol

    # ---- THE DECISIVE STEP ----
    Stop-Holder $requester
    Start-Sleep -Milliseconds 500
    Add-Row $rep 5 '>>> only quarantined SUBJECT <<<' 'no' 'yes' 'yes' (Get-Granted) $null

    # ---- positive control: documented "remembers and honors" ----
    $pol2 = Set-Quarantine -ProcessId $subject.Id -Ignore $false
    Start-Sleep -Milliseconds 500
    Add-Row $rep 6 'quarantine lifted (control)' 'no' 'yes' 'no' (Get-Granted) $pol2

    Stop-Holder $subject
    Add-Row $rep 7 'all released' 'no' 'no' 'no' (Get-Granted) $null
}

# ---------------------------------------------------------------- verdict

$rows | Export-Csv -Path $OutFile -NoTypeInformation -Encoding UTF8
Write-Host ""
Write-Host "  wrote $OutFile" -ForegroundColor Green
Write-Host ""

$step5 = $rows | Where-Object { $_.step -eq 5 }
$step6 = $rows | Where-Object { $_.step -eq 6 }

if (-not $step5) { Write-Host "  No usable step 5. Nothing can be concluded." -ForegroundColor Yellow; return }

$s5 = @($step5.observer_granted_hns | Sort-Object -Unique)
$s6 = @($step6.observer_granted_hns | Sort-Object -Unique)

Write-Host "  VERDICT" -ForegroundColor Cyan
Write-Host ("  default granted        : {0} hns" -f $defaultHns)
Write-Host ("  step 5 (quarantined)   : {0}" -f ($s5 -join ', '))
Write-Host ("  step 6 (control)       : {0}" -f ($s6 -join ', '))
Write-Host ""

if ($s5.Count -gt 1) {
    Write-Host "  UNSTABLE across repeats. A third requester exists, or a heuristic intervened." -ForegroundColor Yellow
    Write-Host "  Do not state anything. Rebuild the environment and repeat." -ForegroundColor Yellow
}
elseif ($s6.Count -eq 1 -and [int]$s6[0] -ne $RequestHns -and [math]::Abs([int]$s6[0] - $RequestHns) -gt ($RequestHns * 0.1)) {
    Write-Host "  POSITIVE CONTROL FAILED. Step 6 did not restore the request." -ForegroundColor Red
    Write-Host "  Either the documented 'remembers and honors' behaviour does not hold on this" -ForegroundColor Red
    Write-Host "  build, or the instrument is broken. Find out which before interpreting step 5." -ForegroundColor Red
}
elseif ([int]$s5[0] -ge ($defaultHns * 0.9)) {
    Write-Host "  READING A. The ignored request left the system-wide minimum." -ForegroundColor Green
    Write-Host "  Consequences:" -ForegroundColor Green
    Write-Host "    - quarantine genuinely lowers the clock interrupt rate. Measure it (2.8 section 5)."
    Write-Host "    - it can also make an opted-in game COARSER. Measure that too (2.8 section 6)."
}
else {
    Write-Host "  READING B. Only the process's own timers are affected." -ForegroundColor Green
    Write-Host "  Consequence: the quarantine does NOT reduce the global interrupt rate by this path."
    Write-Host "  Any power-saving claim built on that path is unsupported, including your own."
}

Write-Host ""
Write-Host "  This measures what the mechanism does. It does not measure whether any game" -ForegroundColor DarkGray
Write-Host "  runs better. That is a separate experiment, in 2.1 and 2.2." -ForegroundColor DarkGray
Write-Host ""

# Belt and braces: whatever path the script exits by, no child survives it.
Stop-AllChildren
