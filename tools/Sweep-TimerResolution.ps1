<#
.SYNOPSIS
    Timer-resolution sweep harness. Records REQUESTED and GRANTED for every step.

.DESCRIPTION
    The published sweeps in this space record only the value that was asked for.
    This one records what the kernel actually returned, which is the causal
    quantity, plus a query taken immediately BEFORE each set so contamination by
    another requester is measured rather than inferred.

    Everything runs in user mode. No registry write, no BCD change, no driver,
    no elevation required. The request is released before the next one is made.

.PARAMETER Start
    First requested resolution, in 100 ns units. Default 5000 (0.5 ms).

.PARAMETER End
    Last requested resolution, in 100 ns units. Default 6000 (0.6 ms).

.PARAMETER Step
    Increment in 100 ns units. Default 1.

.PARAMETER SettleMs
    Delay between set and query. Default 50 ms.

.PARAMETER ClampProbe
    Instead of sweeping, request a series of values BELOW KeMinimumIncrement and
    report what comes back. This is the experiment nobody has published: it is
    the only way to test whether the floor clamps the request or the grant.

.PARAMETER OutFile
    CSV (sweep) or text (clamp probe) output path.

.EXAMPLE
    .\Sweep-TimerResolution.ps1 -Start 5000 -End 6000 -Step 1 -OutFile lattice.csv
    .\Sweep-TimerResolution.ps1 -ClampProbe -OutFile clamp.txt

.NOTES
    Close Chrome, Discord, launchers and overlays first. They raise the timer
    resolution and will contaminate the sweep - this is the most likely cause of
    the 48 unexplained points in the widely-cited published dataset.
#>
[CmdletBinding()]
param(
    [int]    $Start      = 5000,
    [int]    $End        = 6000,
    [int]    $Step       = 1,
    [int]    $SettleMs   = 50,
    [switch] $ClampProbe,
    [switch] $AllowContaminated,
    [string] $OutFile    = "lattice.csv"
)

$ErrorActionPreference = 'Stop'

# --- parameter validation -----------------------------------------------------
# A sweep with Step <= 0 loops forever; a sweep with Start > End silently does
# nothing and produces an empty file that looks like a result.
if ($PSBoundParameters.ContainsKey('Step') -and $Step -le 0) { throw "Step must be > 0 (got $Step)." }
if ($PSBoundParameters.ContainsKey('Start') -and $PSBoundParameters.ContainsKey('End') -and $Start -gt $End) {
    throw "Start ($Start) must be <= End ($End)."
}
if ($PSBoundParameters.ContainsKey('Start') -and $Start -le 0) { throw "Start must be > 0 (got $Start)." }

# --- ntdll bindings -----------------------------------------------------------
# DEFECT FIXED 2026-08-10: the guard tested "TimerRes" while the type is added
# as Native.TimerRes, so it never matched and a second run in the same session
# threw. The guard must name the SAME fully qualified type that Add-Type creates.
if (-not ("Native.TimerRes" -as [type])) {
Add-Type -Namespace Native -Name TimerRes -MemberDefinition @'
[DllImport("ntdll.dll", SetLastError = true)]
public static extern int NtSetTimerResolution(uint DesiredResolution, bool SetResolution, ref uint CurrentResolution);

[DllImport("ntdll.dll", SetLastError = true)]
public static extern int NtQueryTimerResolution(ref uint MinimumResolution, ref uint MaximumResolution, ref uint CurrentResolution);
'@
}

function Get-Res {
    # NOTE THE NAMING TRAP: the parameter called MinimumResolution carries the
    # LONGEST interval (KeMaximumIncrement, typically 156250), and the one called
    # MaximumResolution carries the SHORTEST (KeMinimumIncrement, typically 5000).
    [uint32]$min = 0; [uint32]$max = 0; [uint32]$cur = 0
    $st = [Native.TimerRes]::NtQueryTimerResolution([ref]$min, [ref]$max, [ref]$cur)
    [pscustomobject]@{ Status = $st; Coarsest = $min; Finest = $max; Current = $cur }
}

function Set-Res([uint32]$desired, [bool]$enable) {
    [uint32]$cur = 0
    $st = [Native.TimerRes]::NtSetTimerResolution($desired, $enable, [ref]$cur)
    [pscustomobject]@{ Status = $st; Current = $cur }
}

function Assert-Status($result, [string]$what) {
    # NTSTATUS is signed here. Anything other than STATUS_SUCCESS is a failure and
    # must stop the run: a silently failed request produces a row that looks like a
    # measurement and is not one.
    if ($result.Status -ne 0) {
        throw ("{0} failed with NTSTATUS 0x{1:X8}. Win32 LastError {2}." -f `
               $what, $result.Status, [Runtime.InteropServices.Marshal]::GetLastWin32Error())
    }
    return $result
}

function Invoke-WithRequest {
    # Every raise is paired with a release in a finally block. Without this, a
    # throw part-way through a sweep leaves the system resolution raised and
    # silently contaminates whatever the machine does next.
    param([uint32]$Desired, [scriptblock]$Body)
    $set = Set-Res $Desired $true
    try {
        Assert-Status $set "NtSetTimerResolution($Desired, TRUE)" | Out-Null
        & $Body $set
    } finally {
        $rel = Set-Res $Desired $false
        if ($rel.Status -ne 0) {
            Write-Warning ("RELEASE FAILED for {0}: NTSTATUS 0x{1:X8}. The system resolution may still be raised." -f $Desired, $rel.Status)
        }
    }
}

# --- preflight ----------------------------------------------------------------
$b = Get-Res
if ($b.Status -ne 0) { throw "NtQueryTimerResolution failed with 0x{0:X8}" -f $b.Status }

Write-Host ""
Write-Host "  coarsest supported : $($b.Coarsest) hns  ($([math]::Round($b.Coarsest/10000,4)) ms)"
Write-Host "  finest supported   : $($b.Finest) hns  ($([math]::Round($b.Finest/10000,4)) ms)   <- KeMinimumIncrement"
Write-Host "  current on entry   : $($b.Current) hns  ($([math]::Round($b.Current/10000,4)) ms)"
Write-Host ""

if ($b.Current -lt $b.Coarsest) {
    $msg = @(
      "CONTAMINATED BASELINE: another process is already holding a raised timer",
      "resolution ($($b.Current) hns, coarsest supported is $($b.Coarsest)).",
      "Every row of this sweep would be the MINIMUM of your request and theirs.",
      "Close Chrome, Discord, overlays and launchers and run again.",
      "If you intend to sweep in this state deliberately, pass -AllowContaminated;",
      "the entry value is recorded in the output either way."
    ) -join [Environment]::NewLine
    if (-not $AllowContaminated) { throw $msg }
    Write-Warning $msg
    Write-Warning "-AllowContaminated was given. Continuing under a contaminated baseline."
}

# --- clamp probe --------------------------------------------------------------
if ($ClampProbe) {
    $lines = @()
    $lines += "clamp probe - what does a request BELOW KeMinimumIncrement return?"
    $lines += "generated by Sweep-TimerResolution.ps1"
    $lines += ""
    $lines += "KeMaximumIncrement (coarsest) : $($b.Coarsest)"
    $lines += "KeMinimumIncrement (finest)   : $($b.Finest)"
    $lines += "current on entry              : $($b.Current)"
    $lines += ""
    # Five distinct quantities, recorded separately. Collapsing them is how the
    # OUT parameter of NtSetTimerResolution gets confused with the queried global
    # current, which are not the same thing and can legitimately differ.
    $lines += "{0,10} {1,12} {2,10} {3,10} {4,10} {5,12} {6,12}" -f `
              "requested", "status", "queryPre", "outVal", "queryDur", "queryPost", "relStatus"

    foreach ($r in @(1, 10, 100, 500, 1000, 2500, 4000, 4882, 4960, 4999, 5000)) {
        $pre = Assert-Status (Get-Res) "NtQueryTimerResolution (pre)"
        $s = Set-Res ([uint32]$r) $true
        try {
            Start-Sleep -Milliseconds $SettleMs
            $dur = Get-Res
        } finally {
            $rel = Set-Res ([uint32]$r) $false
        }
        Start-Sleep -Milliseconds $SettleMs
        $post = Get-Res
        $lines += "{0,10} 0x{1:X8} {2,10} {3,10} {4,10} {5,12} 0x{6:X8}" -f `
                  $r, $s.Status, $pre.Current, $s.Current, $dur.Current, $post.Current, $rel.Status
    }

    $lines += ""
    $lines += "READ THIS: if every row returns the same value, the floor clamps the"
    $lines += "REQUEST and the grant follows from that clamped value. If the returned"
    $lines += "values track the requested ones below the floor, the floor does not"
    $lines += "clamp the request and a load-bearing claim in the research is wrong."
    $lines | Set-Content -Path $OutFile -Encoding UTF8
    $lines | Write-Host
    Write-Host ""
    Write-Host "  written: $OutFile"
    return
}

# --- sweep --------------------------------------------------------------------
$rows  = New-Object System.Collections.Generic.List[object]
$total = [math]::Floor(($End - $Start) / $Step) + 1
$i     = 0

for ($req = $Start; $req -le $End; $req += $Step) {
    $i++
    if ($i % 50 -eq 0) { Write-Progress -Activity "sweeping" -Status "$i / $total" -PercentComplete (100 * $i / $total) }

    $before = (Get-Res).Current           # measured, not inferred
    $set    = Set-Res ([uint32]$req) $true
    try {
        if ($set.Status -ne 0) {
            throw ("NtSetTimerResolution({0}, TRUE) failed with NTSTATUS 0x{1:X8}. " -f $req, $set.Status) +
                  "Stopping: a failed request would otherwise be written as if it were a measurement."
        }
        Start-Sleep -Milliseconds $SettleMs
        $after = Get-Res
        if ($after.Status -ne 0) { throw "NtQueryTimerResolution failed with 0x{0:X8}" -f $after.Status }
    } finally {
        # Released in finally so a throw above cannot leave the resolution raised.
        $rel = Set-Res ([uint32]$req) $false
        if ($rel.Status -ne 0) {
            Write-Warning ("RELEASE FAILED at requested={0}: NTSTATUS 0x{1:X8}." -f $req, $rel.Status)
        }
    }
    Start-Sleep -Milliseconds $SettleMs
    $post = Get-Res

    $rows.Add([pscustomobject]@{
        requested       = $req
        granted         = $after.Current
        before_set      = $before
        set_status      = "0x{0:X8}" -f $set.Status
        set_out_param   = $set.Current
        after_release   = $post.Current
        release_status  = "0x{0:X8}" -f $rel.Status
        coarsest        = $after.Coarsest
        finest          = $after.Finest
    })
}
Write-Progress -Activity "sweeping" -Completed

$rows | Export-Csv -Path $OutFile -NoTypeInformation -Encoding UTF8

# --- summary ------------------------------------------------------------------
$distinct = $rows.granted | Sort-Object -Unique
$below    = $distinct | Where-Object { $_ -lt $b.Finest }
$over     = $rows | Where-Object { $_.granted -gt $_.requested }

Write-Host ""
Write-Host "  samples                 : $($rows.Count)"
Write-Host "  distinct granted values : $($distinct.Count)"
Write-Host "  range                   : $($distinct[0]) - $($distinct[-1]) hns"
if ($below)  { Write-Host "  below KeMinimumIncrement: $($below -join ', ')" }
if ($over)   { Write-Host "  !! granted > requested in $($over.Count) rows - THIS REFUTES THE MODEL, publish it" -ForegroundColor Yellow }
else         { Write-Host "  granted <= requested    : all rows" }
Write-Host ""
Write-Host "  written: $OutFile"
Write-Host "  next   : python quantization_lattice.py $OutFile"
Write-Host ""

$exit = Get-Res
if ($exit.Current -ne $b.Current) {
    Write-Warning "resolution on exit ($($exit.Current)) differs from entry ($($b.Current)). Another process may hold a request: check with NtQueryTimerResolution (Hold-TimerResolution.ps1 -MonitorOnly -Seconds 5), not clockres (unvalidated, 2.9)."
}
