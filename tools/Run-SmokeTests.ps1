<#
.SYNOPSIS
    Mandatory Windows smoke test for every script in this folder. Run this FIRST.

.DESCRIPTION
    None of the PowerShell in this project has ever been executed by the machine
    that wrote it: the authoring environment is not Windows, so the scripts were
    checked structurally and no further. Structural checking finds unbalanced
    braces. It does not find a P/Invoke signature that marshals the wrong way, a
    type name that does not resolve, or a release path that never runs.

    This harness executes each script in its cheapest safe mode, captures a
    transcript, and reports PASS or FAIL per script. It also exercises the
    FAILURE paths deliberately, because a script that only works on the happy
    path is a script whose error handling has never run.

    ⛔ Until this produces a clean log on the target build, no PowerShell in this
    project may appear on camera and no result produced by it may be published.

.PARAMETER OutDir
    Where to write the transcript and the per-script logs.

.PARAMETER ClockResPath
    Optional path to clockres.exe. Without it the instrument test runs only its
    first half.

.EXAMPLE
    .\Run-SmokeTests.ps1 -OutDir .\smoke -ClockResPath C:\Tools\clockres64.exe

.NOTES
    Everything here runs in user mode. No registry write, no BCD change, no
    driver, no reboot. The timer resolution is raised and released within a
    few seconds and the exit value is compared against the entry value.
#>
[CmdletBinding()]
param(
    [string]$OutDir = ".\smoke",
    [string]$ClockResPath
)

$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$transcript = Join-Path $OutDir "smoke-$stamp.log"
Start-Transcript -Path $transcript -Force | Out-Null

$results = New-Object System.Collections.Generic.List[object]

function Test-Case {
    param([string]$Name, [string]$Expect, [scriptblock]$Body)
    Write-Host ""
    Write-Host ("=" * 78)
    Write-Host "  $Name"
    Write-Host "  expect: $Expect"
    Write-Host ("=" * 78)
    $ok = $false; $note = ""
    try {
        $note = & $Body
        $ok = $true
    } catch {
        $note = $_.Exception.Message
        $ok = ($Expect -eq 'throws')
    }
    if ($Expect -eq 'throws' -and $note -eq $null) { $ok = $false }
    $results.Add([pscustomobject]@{
        test = $Name; expect = $Expect
        result = $(if ($ok) { 'PASS' } else { 'FAIL' })
        note = ("$note" -replace '\s+', ' ').Trim()
    })
    Write-Host ("  -> {0}" -f $(if ($ok) { 'PASS' } else { 'FAIL' })) -ForegroundColor $(if ($ok) { 'Green' } else { 'Red' })
}

# --- environment --------------------------------------------------------------
Write-Host "PowerShell : $($PSVersionTable.PSVersion)  edition $($PSVersionTable.PSEdition)"
Write-Host "OS         : $([Environment]::OSVersion.VersionString)"
Write-Host "Build/UBR  : $((Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').CurrentBuild).$((Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').UBR)"
Write-Host "Elevated   : $(([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator))"
Write-Host ""

# --- 1. interop resolves and the naming trap is right -------------------------
Test-Case "ntdll P/Invoke resolves and NtQueryTimerResolution succeeds" "no throw" {
    if (-not ("Native.SmokeRes" -as [type])) {
        Add-Type -Namespace Native -Name SmokeRes -MemberDefinition @'
[DllImport("ntdll.dll", SetLastError = true)]
public static extern int NtQueryTimerResolution(ref uint MinimumResolution, ref uint MaximumResolution, ref uint CurrentResolution);
'@
    }
    [uint32]$mn = 0; [uint32]$mx = 0; [uint32]$cu = 0
    $st = [Native.SmokeRes]::NtQueryTimerResolution([ref]$mn, [ref]$mx, [ref]$cu)
    if ($st -ne 0) { throw ("NTSTATUS 0x{0:X8}" -f $st) }
    if ($mn -le $mx) { throw "NAMING TRAP BROKEN: MinimumResolution ($mn) should be the LONGER interval, larger than MaximumResolution ($mx)." }
    "coarsest=$mn finest=$mx current=$cu"
}

# --- 2. the type guard survives a second load in one session ------------------
Test-Case "Add-Type guard is idempotent within a session" "no throw" {
    if (-not ("Native.SmokeRes" -as [type])) { throw "guard failed to see an already-loaded type" }
    "guard matched the fully qualified name on the second pass"
}

# --- 3. sweep, tiny range -----------------------------------------------------
Test-Case "Sweep-TimerResolution.ps1, 3-point sweep" "no throw" {
    $out = Join-Path $OutDir "sweep-tiny.csv"
    & (Join-Path $here 'Sweep-TimerResolution.ps1') -Start 5000 -End 5002 -Step 1 -SettleMs 30 -OutFile $out *>&1 |
        Tee-Object -FilePath (Join-Path $OutDir 'sweep.log') | Out-Null
    if (-not (Test-Path $out)) { throw "no output file produced" }
    $rows = Import-Csv $out
    if ($rows.Count -lt 3) { throw "expected 3 rows, got $($rows.Count)" }
    foreach ($r in $rows) { if (-not $r.granted) { throw "row with empty granted value" } }
    "$($rows.Count) rows, granted values: $(($rows.granted -join ','))"
}

# --- 4. FAILURE PATHS. These must throw. --------------------------------------
Test-Case "Sweep rejects Step = 0" "throws" {
    & (Join-Path $here 'Sweep-TimerResolution.ps1') -Start 5000 -End 5002 -Step 0 -OutFile (Join-Path $OutDir 'never.csv') *>&1 | Out-Null
    $null
}
Test-Case "Sweep rejects Start > End" "throws" {
    & (Join-Path $here 'Sweep-TimerResolution.ps1') -Start 6000 -End 5000 -Step 1 -OutFile (Join-Path $OutDir 'never.csv') *>&1 | Out-Null
    $null
}

# --- 5. clamp probe -----------------------------------------------------------
Test-Case "Sweep-TimerResolution.ps1 -ClampProbe" "no throw" {
    $out = Join-Path $OutDir "clamp.txt"
    & (Join-Path $here 'Sweep-TimerResolution.ps1') -ClampProbe -SettleMs 30 -OutFile $out *>&1 | Out-Null
    if (-not (Test-Path $out)) { throw "no clamp output" }
    $txt = Get-Content $out -Raw
    foreach ($col in 'requested','status','queryPre','outVal','queryDur','queryPost','relStatus') {
        if ($txt -notmatch [regex]::Escape($col)) { throw "clamp output is missing the '$col' column" }
    }
    "all five recorded quantities present"
}

# --- 6. snapshot --------------------------------------------------------------
Test-Case "Collect-SystemSnapshot.ps1" "no throw" {
    $out = Join-Path $OutDir "snapshot.json"
    & (Join-Path $here 'Collect-SystemSnapshot.ps1') -OutFile $out *>&1 | Out-Null
    if (-not (Test-Path $out)) { throw "no snapshot produced" }
    $j = Get-Content $out -Raw | ConvertFrom-Json
    "keys: $((($j.PSObject.Properties.Name) -join ',').Substring(0,[Math]::Min(120,(($j.PSObject.Properties.Name) -join ',').Length)))"
}

# --- 7. instrument test -------------------------------------------------------
Test-Case "Test-Instrument.ps1" "no throw" {
    # 13/10/2026: on 10/10 this case passed while ClockRes printed its EULA. With -ClockResPath it
    # now passes only if every stage has a parsed ClockRes reading.
    $csv = Join-Path $OutDir 'instrument_smoke.csv'
    $args = @{ OutFile = $csv }
    if ($ClockResPath) { $args['ClockResPath'] = $ClockResPath }
    & (Join-Path $here 'Test-Instrument.ps1') @args *>&1 |
        Tee-Object -FilePath (Join-Path $OutDir 'instrument.log') | Out-Null
    if (-not (Test-Path $csv)) { throw "Test-Instrument wrote no $csv (see instrument.log)" }
    if (-not $ClockResPath) { return "ran WITHOUT clockres: the second half of AF032 is still open" }
    $rows = @(Import-Csv $csv)
    $ms = @($rows | ForEach-Object { $_.clockres_current_ms })
    if ($rows.Count -ne 3 -or @($ms | Where-Object { $_ -notmatch '^[0-9]+(\.[0-9]+)?$' }).Count) {
        throw "ClockRes output did not parse in every stage: '$($ms -join "', '")'"
    }
    "clockres parsed: current $($ms -join ' / ') ms (before / during / after)"
}

# --- 8. kernel value reader ---------------------------------------------------
Test-Case "Verify-KernelValues.ps1" "no throw" {
    & (Join-Path $here 'Verify-KernelValues.ps1') *>&1 |
        Tee-Object -FilePath (Join-Path $OutDir 'kernelvalues.log') | Out-Null
    "completed"
}

# --- 8b. the resident requester of the benchmark's runtime conditions ---------
Test-Case "Hold-TimerResolution.ps1 -Hns 5070, 2 s" "no throw" {
    $out = Join-Path $OutDir "hold_smoke.csv"
    & (Join-Path $here 'Hold-TimerResolution.ps1') -Hns 5070 -Seconds 2 -IntervalMs 250 -LogFile $out *>&1 |
        Tee-Object -FilePath (Join-Path $OutDir 'hold.log') | Out-Null
    if (-not (Test-Path $out)) { throw "no log written" }
    $rows = @(Import-Csv $out)
    if ($rows.Count -lt 3) { throw "expected at least 3 samples, got $($rows.Count)" }
    $held = @($rows | ForEach-Object { [int]$_.current_hns } | Sort-Object -Unique)
    if (@($held | Where-Object { $_ -gt 5070 }).Count -gt 0) {
        throw "the global current rose ABOVE the request while holding ($($held -join ',')): the request was not honoured"
    }
    "samples=$($rows.Count) global_while_held=$($held -join ',')"
}

Test-Case "Hold-TimerResolution.ps1 -MonitorOnly, 1 s" "no throw" {
    $out = Join-Path $OutDir "monitor_smoke.csv"
    & (Join-Path $here 'Hold-TimerResolution.ps1') -MonitorOnly -Seconds 1 -IntervalMs 250 -LogFile $out *>&1 | Out-Null
    $rows = @(Import-Csv $out)
    if ($rows.Count -lt 2) { throw "expected at least 2 samples, got $($rows.Count)" }
    "samples=$($rows.Count)"
}

Test-Case "Hold rejects a call with neither -Hns nor -MonitorOnly" "throws" {
    & (Join-Path $here 'Hold-TimerResolution.ps1') -Seconds 1 -LogFile (Join-Path $OutDir 'never.csv') *>&1 | Out-Null
}

# --- 8c. the precision sweep and the frame limiter test, tiny runs -------------
Test-Case "Sweep-SleepPrecision.ps1, 3 values + anchor + reference, 1 pass" "no throw" {
    & (Join-Path $here 'Sweep-SleepPrecision.ps1') -Load smoke -Start 5000 -End 5004 -Step 2 -Anchors 10000 `
        -Samples 20 -RandomSamples 5 -Passes 1 -OutDir $OutDir *>&1 |
        Tee-Object -FilePath (Join-Path $OutDir 'precision.log') | Out-Null
    $raw = @(Get-ChildItem -Path $OutDir -Filter 'precision_smoke_*_raw.csv' | Sort-Object LastWriteTime)[-1]
    if (-not $raw) { throw "no raw csv written" }
    $rows = @(Import-Csv $raw.FullName)
    if ($rows.Count -ne 125) { throw "expected 125 rows (5 values x 25 samples), got $($rows.Count)" }
    if (-not (Test-Path ($raw.FullName -replace '_raw\.csv$', '_meta.json'))) { throw "no meta json" }
    "rows=$($rows.Count) granted=$((@($rows | Select-Object -ExpandProperty granted_pre_hns -Unique)) -join ',')"
}

Test-Case "Sweep-SleepPrecision rejects a call without -Load" "throws" {
    & (Join-Path $here 'Sweep-SleepPrecision.ps1') -Samples 20 -OutDir $OutDir *>&1 | Out-Null
}

Test-Case "Test-FrameLimiter.ps1, 2 resolutions x 3 strategies, 60 frames" "no throw" {
    & (Join-Path $here 'Test-FrameLimiter.ps1') -Load smoke -Resolutions 0,5070 -Fps 240 -Frames 60 -OutDir $OutDir *>&1 |
        Tee-Object -FilePath (Join-Path $OutDir 'limiter.log') | Out-Null
    $raw = @(Get-ChildItem -Path $OutDir -Filter 'limiter_smoke_*_raw.csv' | Sort-Object LastWriteTime)[-1]
    if (-not $raw) { throw "no raw csv written" }
    $rows = @(Import-Csv $raw.FullName)
    $combos = @($rows | Select-Object strategy, requested_hns -Unique).Count
    if ($rows.Count -lt 240) { throw "expected at least 240 rows, got $($rows.Count)" }
    "rows=$($rows.Count) combinations=$combos"
}

Test-Case "Test-FrameLimiter rejects a call without -Load" "throws" {
    & (Join-Path $here 'Test-FrameLimiter.ps1') -Frames 60 -OutDir $OutDir *>&1 | Out-Null
}

# --- 9. resolution restored ---------------------------------------------------
Test-Case "timer resolution restored to its entry value" "no throw" {
    [uint32]$mn = 0; [uint32]$mx = 0; [uint32]$cu = 0
    [void][Native.SmokeRes]::NtQueryTimerResolution([ref]$mn, [ref]$mx, [ref]$cu)
    if ($cu -lt $mn) {
        throw "resolution is still RAISED at $cu hns (coarsest is $mn). Some script did not release. This is the defect the finally blocks exist to prevent."
    }
    "current=$cu, coarsest=${mn}: nothing left raised"
}

# --- verdict ------------------------------------------------------------------
Write-Host ""
Write-Host ("=" * 78)
$results | Format-Table -AutoSize
$fail = @($results | Where-Object result -eq 'FAIL').Count
$results | Export-Csv -NoTypeInformation -Encoding UTF8 -Path (Join-Path $OutDir "smoke-results-$stamp.csv")
Write-Host ""
if ($fail -eq 0) {
    Write-Host "  SMOKE TEST PASSED. $($results.Count)/$($results.Count) cases." -ForegroundColor Green
    Write-Host "  Gate S13 is now satisfiable for these scripts on THIS build only." -ForegroundColor Green
} else {
    Write-Host "  SMOKE TEST FAILED: $fail of $($results.Count) cases." -ForegroundColor Red
    Write-Host "  Nothing from these scripts goes on camera until this is clean." -ForegroundColor Red
}
Write-Host "  transcript: $transcript"
Stop-Transcript | Out-Null
exit $fail
