<#
.SYNOPSIS
    Capture every environment variable that makes a timer measurement comparable.

.DESCRIPTION
    Without this file, no result transfers between machines and no reviewer can
    reproduce anything. Run it once per machine, and again whenever the build,
    firmware, driver set or VBS state changes.

    Read-only. Nothing is written to the registry or BCD.
    Some fields need an elevated shell; without it they are recorded as
    "requires elevation" rather than silently omitted.

.PARAMETER OutFile
    JSON output path. Default snapshot.json

.EXAMPLE
    .\Collect-SystemSnapshot.ps1 -OutFile snapshot.json
#>
[CmdletBinding()]
param([string]$OutFile = "snapshot.json")

$ErrorActionPreference = 'Continue'

function Try-Get([scriptblock]$b, $fallback = "unavailable") {
    try { $v = & $b; if ($null -eq $v -or "$v" -eq "") { return $fallback } return $v }
    catch { return "error: $($_.Exception.Message)" }
}

$elevated = ([Security.Principal.WindowsPrincipal] `
    [Security.Principal.WindowsIdentity]::GetCurrent()
).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if (-not ("TimerRes2" -as [type])) {
Add-Type -Namespace Native -Name TimerRes2 -MemberDefinition @'
[DllImport("ntdll.dll")]
public static extern int NtQueryTimerResolution(ref uint MinimumResolution, ref uint MaximumResolution, ref uint CurrentResolution);
'@
}
[uint32]$tmin = 0; [uint32]$tmax = 0; [uint32]$tcur = 0
[Native.TimerRes2]::NtQueryTimerResolution([ref]$tmin, [ref]$tmax, [ref]$tcur) | Out-Null

$cs   = Try-Get { Get-CimInstance Win32_ComputerSystem }
$cpu  = Try-Get { Get-CimInstance Win32_Processor | Select-Object -First 1 }
$bios = Try-Get { Get-CimInstance Win32_BIOS }
$bb   = Try-Get { Get-CimInstance Win32_BaseBoard }
$os   = Try-Get { Get-CimInstance Win32_OperatingSystem }
$dg   = Try-Get { Get-CimInstance -ClassName Win32_DeviceGuard -Namespace root\Microsoft\Windows\DeviceGuard }

$snapshot = [ordered]@{
    generated_utc = (Get-Date).ToUniversalTime().ToString("o")
    generator     = "Collect-SystemSnapshot.ps1"
    elevated      = $elevated

    machine = [ordered]@{
        manufacturer  = Try-Get { $cs.Manufacturer }
        model         = Try-Get { $cs.Model }
        motherboard   = Try-Get { "$($bb.Manufacturer) $($bb.Product)" }
        bios_version  = Try-Get { $bios.SMBIOSBIOSVersion }
        bios_date     = Try-Get { $bios.ReleaseDate }
        is_virtual    = Try-Get { $cs.Model -match "Virtual|VMware|VirtualBox|KVM|Hyper-V" }
    }

    cpu = [ordered]@{
        name              = Try-Get { $cpu.Name }
        cores             = Try-Get { $cpu.NumberOfCores }
        logical           = Try-Get { $cpu.NumberOfLogicalProcessors }
        max_clock_mhz     = Try-Get { $cpu.MaxClockSpeed }
        microcode         = Try-Get { (Get-ItemProperty 'HKLM:\HARDWARE\DESCRIPTION\System\CentralProcessor\0').'Update Revision' -join '' }
    }

    os = [ordered]@{
        caption        = Try-Get { $os.Caption }
        version        = Try-Get { $os.Version }
        build          = Try-Get { (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').CurrentBuildNumber }
        ubr            = Try-Get { (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').UBR }
        display_version= Try-Get { (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').DisplayVersion }
        install_date   = Try-Get { $os.InstallDate }
        last_boot      = Try-Get { $os.LastBootUpTime }
        hotfixes       = Try-Get { (Get-HotFix | Sort-Object InstalledOn -Descending | Select-Object -First 5).HotFixID }
    }

    # THE confound. Record it on every machine, every time.
    virtualization = [ordered]@{
        vbs_status              = Try-Get { switch ($dg.VirtualizationBasedSecurityStatus) { 0 {"disabled"} 1 {"enabled, not running"} 2 {"enabled and RUNNING"} default {"unknown"} } }
        security_services_running = Try-Get { $dg.SecurityServicesRunning -join ',' }
        hypervisor_present      = Try-Get { $cs.HypervisorPresent }
    }

    timer = [ordered]@{
        coarsest_hns = $tmin      # KeMaximumIncrement - the LONGEST interval
        finest_hns   = $tmax      # KeMinimumIncrement - the SHORTEST interval
        current_hns  = $tcur
        coarsest_ms  = [math]::Round($tmin/10000,6)
        finest_ms    = [math]::Round($tmax/10000,6)
        current_ms   = [math]::Round($tcur/10000,6)
        note         = "param 1 is called MinimumResolution but carries the coarsest interval"
        current_note = ("current_hns is the GLOBAL current as NtQueryTimerResolution reports it. " +
                        "From Windows 10 2004 onward this is NOT necessarily what a process that " +
                        "never calls timeBeginPeriod experiences. Judge that with MeasureSleep " +
                        "in a non-requesting process, never from this number.")
    }

    # The persistent timer state variables, READ rather than assumed. A benchmark
    # state that says GlobalTimerResolutionRequests=1 must be verified per boot:
    # a leftover value from another tool or optimiser silently contaminates S0.
    # "absent" means the value is not set; the kernel then uses its default (0).
    # On Windows 10 2004 through 22H2 (19041-19045) the kernel global that reads
    # this value is reported ABSENT (valleyofdoom, IDA and WinDbg, T2), so a
    # value of 1 there is written but never read. Confirm with WinDbg:
    #   dd nt!KiGlobalTimerResolutionRequests L1
    timer_registry = [ordered]@{
        GlobalTimerResolutionRequests = Try-Get { (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\kernel' -ErrorAction Stop).GlobalTimerResolutionRequests } "absent"
        SerializeTimerExpiration      = Try-Get { (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\kernel' -ErrorAction Stop).SerializeTimerExpiration } "absent"
        build_reads_global_key        = "unverified on this build until: dd nt!KiGlobalTimerResolutionRequests L1"
    }

    qpc = [ordered]@{
        frequency_hz = Try-Get { [System.Diagnostics.Stopwatch]::Frequency }
        is_high_res  = Try-Get { [System.Diagnostics.Stopwatch]::IsHighResolution }
    }

    bcd = Try-Get {
        if ($elevated) { (& bcdedit /enum "{current}") -join "`n" } else { "requires elevation" }
    }

    power = [ordered]@{
        active_scheme = Try-Get { (& powercfg /getactivescheme) -join ' ' }
    }

    # processes that are known to raise the timer resolution
    known_requesters_running = Try-Get {
        (Get-Process -ErrorAction SilentlyContinue |
            Where-Object { $_.ProcessName -match 'chrome|msedge|firefox|Discord|Spotify|steam|EpicGames|RiotClient|obs64|nvcontainer' } |
            Select-Object -ExpandProperty ProcessName -Unique) -join ','
    } "none detected"
}

$snapshot | ConvertTo-Json -Depth 6 | Set-Content -Path $OutFile -Encoding UTF8

Write-Host ""
Write-Host "  CPU        : $($snapshot.cpu.name)"
Write-Host "  OS         : $($snapshot.os.caption) $($snapshot.os.display_version) build $($snapshot.os.build).$($snapshot.os.ubr)"
Write-Host "  VBS        : $($snapshot.virtualization.vbs_status)"
Write-Host "  hypervisor : $($snapshot.virtualization.hypervisor_present)"
Write-Host "  timer      : coarsest $tmin / finest $tmax / current $tcur hns"
Write-Host "  requesters : $($snapshot.known_requesters_running)"
if (-not $elevated) { Write-Warning "not elevated - BCD not captured. Re-run as admin for a complete snapshot." }
if ($snapshot.known_requesters_running -ne "none detected") {
    Write-Warning "processes known to raise timer resolution are running. Close them before measuring."
}
Write-Host ""
Write-Host "  written: $OutFile"
