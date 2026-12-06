<#
.SYNOPSIS
    Apply and revert the scenarios of the timer resolution benchmark. Nothing else.

      REGISTRY_STOCK.cmd / REGISTRY_KEY.cmd / REGISTRY_SHAM.cmd
          write the two kernel values of the scenario, verify, log, and say RESTART.
          STOCK is also the revert: both values removed, as the machine was.
      TIMER_0.500.cmd / TIMER_0.5146.cmd / TIMER_CUSTOM.cmd
          hold that timer resolution for as long as the window is open and log the
          GLOBAL value every 200 ms. Enter releases it. No window open = NONE.
      CHECK.cmd
          which registry scenario is active, whether this boot was a real restart
          after it was written, and what the timer is right now.

    Writes: only GlobalTimerResolutionRequests and SerializeTimerExpiration under
    HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\kernel. Everything it
    records goes to LOGS\.
#>
[CmdletBinding()]
param(
    [ValidateSet('registry', 'timer', 'check')][string]$Action = 'check',
    [string]$State = '',
    [string]$Ms = ''
)

$ErrorActionPreference = 'Stop'
$script:Here      = $PSScriptRoot
$script:Logs      = Join-Path $PSScriptRoot 'LOGS'
$script:Hold      = Join-Path $PSScriptRoot 'Hold-TimerResolution.ps1'
$script:KernelKey = 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\kernel'
$script:Inv       = [Globalization.CultureInfo]::InvariantCulture

function Say([string]$t, [string]$c = 'Gray') { Write-Host "  $t" -ForegroundColor $c }
function Good([string]$t) { Say $t 'Green' }
function Warn([string]$t) { Say $t 'Yellow' }
function Bad([string]$t)  { Say $t 'Red' }
function Now-Utc { return (Get-Date).ToUniversalTime().ToString('o') }
function Ensure-Dir([string]$p) { New-Item -ItemType Directory -Force -Path $p | Out-Null }
function Add-Line([string]$path, [string]$header, [string]$line) {
    if (-not (Test-Path -LiteralPath $path)) { [IO.File]::WriteAllText($path, $header + "`r`n", (New-Object Text.UTF8Encoding($true))) }
    [IO.File]::AppendAllText($path, $line + "`r`n", (New-Object Text.UTF8Encoding($false)))
}
function Csv([object[]]$v) { return (($v | ForEach-Object { $s = [string]$_; if ($s -match '[",]') { '"' + ($s -replace '"', '""') + '"' } else { $s } }) -join ',') }

if (-not ('ScenNative1' -as [type])) {
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class ScenNative1 {
    [DllImport("ntdll.dll")]
    static extern int NtQueryTimerResolution(out uint coarsest, out uint finest, out uint current);
    public static uint[] Query() {
        uint a, b, c;
        int st = NtQueryTimerResolution(out a, out b, out c);
        if (st != 0) throw new InvalidOperationException("NtQueryTimerResolution failed: 0x" + st.ToString("X8"));
        return new uint[] { a, b, c };
    }
}
'@
}
function Get-TimerNow { $r = [ScenNative1]::Query(); return [pscustomobject]@{ Coarsest = [int]$r[0]; Finest = [int]$r[1]; Current = [int]$r[2] } }
function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return (New-Object Security.Principal.WindowsPrincipal($id)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
function Get-LastBootUtc { return (Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToUniversalTime() }
function Get-BootType {
    # Kernel-Boot event 27: 0x0 full boot, 0x1 fast startup (hybrid), 0x2 resume from hibernation
    try {
        $e = Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = 'Microsoft-Windows-Kernel-Boot'; Id = 27 } -MaxEvents 1 -ErrorAction Stop
        if ($e.Message -match '0x([0-9a-fA-F]+)') { return [Convert]::ToInt32($Matches[1], 16) }
    } catch { }
    return $null
}
function Get-TimerKeys {
    $g = $null; $s = $null
    $k = Get-ItemProperty -LiteralPath $script:KernelKey -ErrorAction SilentlyContinue
    if ($k) {
        if ($k.PSObject.Properties['GlobalTimerResolutionRequests']) { $g = [int]$k.GlobalTimerResolutionRequests }
        if ($k.PSObject.Properties['SerializeTimerExpiration'])      { $s = [int]$k.SerializeTimerExpiration }
    }
    return [ordered]@{ GlobalTimerResolutionRequests = $g; SerializeTimerExpiration = $s }
}
function Set-TimerKeys($g, $s) {
    foreach ($pair in @(@('GlobalTimerResolutionRequests', $g), @('SerializeTimerExpiration', $s))) {
        if ($null -eq $pair[1]) { Remove-ItemProperty -LiteralPath $script:KernelKey -Name $pair[0] -ErrorAction SilentlyContinue }
        else { New-ItemProperty -LiteralPath $script:KernelKey -Name $pair[0] -PropertyType DWord -Value ([int]$pair[1]) -Force | Out-Null }
    }
}
function Get-StateKeys([string]$st) {
    switch ($st.ToUpper()) {
        'STOCK' { return [ordered]@{ GlobalTimerResolutionRequests = $null; SerializeTimerExpiration = $null } }
        'KEY'   { return [ordered]@{ GlobalTimerResolutionRequests = 1;     SerializeTimerExpiration = $null } }
        'SHAM'  { return [ordered]@{ GlobalTimerResolutionRequests = $null; SerializeTimerExpiration = 1 } }
    }
    throw "unknown scenario $st"
}
function Format-Keys($k) {
    $g = $(if ($null -ne $k.GlobalTimerResolutionRequests) { $k.GlobalTimerResolutionRequests } else { 'absent' })
    $s = $(if ($null -ne $k.SerializeTimerExpiration) { $k.SerializeTimerExpiration } else { 'absent' })
    return "GlobalTimerResolutionRequests=$g, SerializeTimerExpiration=$s"
}
function Get-ScenarioName($k) {
    $g = $k.GlobalTimerResolutionRequests; $s = $k.SerializeTimerExpiration
    if ($null -eq $g -and $null -eq $s) { return 'STOCK' }
    if ($g -eq 1 -and $null -eq $s) { return 'KEY' }
    if ($null -eq $g -and $s -eq 1) { return 'SHAM' }
    return 'OTHER'
}
function Get-LastRegistryWrite {
    $f = Join-Path $script:Logs 'registry_log.csv'
    if (-not (Test-Path -LiteralPath $f)) { return $null }
    $rows = @(Import-Csv -LiteralPath $f)
    if (-not $rows.Count) { return $null }
    return $rows[$rows.Count - 1]
}

function Invoke-Registry([string]$st) {
    Write-Host ''
    Write-Host "  ===== REGISTRY $($st.ToUpper()) =====" -ForegroundColor Cyan
    $before = Get-TimerKeys
    Say ('before : ' + (Format-Keys $before))
    $want = Get-StateKeys $st
    Set-TimerKeys $want.GlobalTimerResolutionRequests $want.SerializeTimerExpiration
    $now = Get-TimerKeys
    Add-Line (Join-Path $script:Logs 'registry_log.csv') 'utc,scenario,written,before' (Csv @((Now-Utc), $st.ToUpper(), (Format-Keys $now), (Format-Keys $before)))
    if (($null -ne $want.GlobalTimerResolutionRequests) -ne ($null -ne $now.GlobalTimerResolutionRequests) -or
        ($null -ne $want.SerializeTimerExpiration) -ne ($null -ne $now.SerializeTimerExpiration) -or
        "$($want.GlobalTimerResolutionRequests)" -ne "$($now.GlobalTimerResolutionRequests)" -or
        "$($want.SerializeTimerExpiration)" -ne "$($now.SerializeTimerExpiration)") {
        Bad ('The write did not stick: ' + (Format-Keys $now)); return
    }
    Good ('now : ' + (Format-Keys $now))
    Good 'RESTART now (not shut down). The kernel reads these values only at boot.'
    Say 'After login: run CHECK.cmd to confirm.'
}

function Invoke-Timer([string]$ms) {
    if (-not $ms) { $ms = [string](Read-Host '  Value in ms (e.g. 0.507)') }
    $ms = $ms.Trim().Replace(',', '.')
    $v = 0.0
    if (-not [double]::TryParse($ms, [Globalization.NumberStyles]::Float, $script:Inv, [ref]$v) -or $v -le 0 -or $v -gt 15.625) { Bad "Invalid value: $ms"; return }
    $hns = [int][math]::Round($v * 10000)
    Ensure-Dir (Join-Path $script:Logs 'timer')
    $tag = $ms.Replace('.', 'p')
    $log = Join-Path (Join-Path $script:Logs 'timer') ("timer_{0}_{1}.csv" -f $tag, (Get-Date -Format 'yyyyMMdd_HHmmss'))
    Write-Host ''
    Write-Host ("  ===== TIMER {0} ms ({1} hns) =====" -f $ms, $hns) -ForegroundColor Cyan
    Say "Held for as long as this window is open. Take your captures. Then press Enter HERE to release it."
    Say "Log: $log"
    & $script:Hold -Hns $hns -IntervalMs 200 -LogFile $log
    Say 'Enter closes the window. The log stays in LOGS\timer.'
}

function Invoke-Check {
    Write-Host ''
    Write-Host '  ===== CHECK =====' -ForegroundColor Cyan
    $k = Get-TimerKeys
    $sc = Get-ScenarioName $k
    $col = $(if ($sc -eq 'OTHER') { 'Red' } else { 'Green' })
    Write-Host ("  REGISTRY : {0}   ({1})" -f $sc, (Format-Keys $k)) -ForegroundColor $col
    $lb = Get-LastBootUtc
    $last = Get-LastRegistryWrite
    if ($last) {
        $w = [datetime]::Parse($last.utc, $script:Inv, [Globalization.DateTimeStyles]::RoundtripKind).ToUniversalTime()
        if ($lb -gt $w) { Good ("BOOT     : restart happened after the {0} write ({1} local)" -f $last.scenario, $lb.ToLocalTime().ToString('HH:mm:ss')) }
        else { Bad ("BOOT     : NO restart after the {0} write. The scenario is not in effect yet." -f $last.scenario) }
    } else { Say ("BOOT     : {0} local" -f $lb.ToLocalTime().ToString('yyyy-MM-dd HH:mm:ss')) }
    $bt = Get-BootType
    if ($null -eq $bt) { Warn 'BOOT TYPE: unknown (Kernel-Boot event 27 not found)' }
    elseif ($bt -eq 0) { Good 'BOOT TYPE: normal boot (0x0)' }
    else { Bad ("BOOT TYPE: 0x{0} = fast startup or resume. The kernel did NOT re-read the registry. RESTART, not shut down." -f $bt) }
    $t = Get-TimerNow
    $line = ("TIMER    : now {0} ms ({1} hns), floor {2} ms, default {3} ms" -f ($t.Current / 10000), $t.Current, ($t.Finest / 10000), ($t.Coarsest / 10000))
    if ($t.Current -eq $t.Coarsest) { Good $line; Good '           no process is requesting a timer resolution = NONE state' }
    else { Warn $line; Warn '           a process is holding a request (your TIMER window, the game, or something else). Not allowed in a NONE capture.' }
    Add-Line (Join-Path $script:Logs 'check_log.csv') 'utc,scenario,registry,last_boot_utc,boot_type,timer_current_hns' (Csv @((Now-Utc), $sc, (Format-Keys $k), $lb.ToString('o'), $bt, $t.Current))
}

if ($env:STUDY_TEST_HOOKS -and (Test-Path -LiteralPath $env:STUDY_TEST_HOOKS)) { . $env:STUDY_TEST_HOOKS }

if (-not (Test-Admin)) {
    $a = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Action $Action"
    if ($State) { $a += " -State $State" }
    if ($Ms) { $a += " -Ms $Ms" }
    Start-Process -FilePath (Get-Process -Id $PID).Path -Verb RunAs -ArgumentList $a
    return
}
Ensure-Dir $script:Logs
try {
    switch ($Action) {
        'registry' { Invoke-Registry $State }
        'timer'    { Invoke-Timer $Ms }
        'check'    { Invoke-Check }
    }
} catch {
    Bad ('ERROR: ' + $_.Exception.Message)
}
if (-not $env:STUDY_TEST_ANSWERS) { [void](Read-Host '  Enter to close') }
