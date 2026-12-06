<#
.SYNOPSIS
    Which processes hold a timer resolution request right now, and with what value.

    Counts down 10 s (time to Alt+Tab into the game), runs powercfg /energy for 15 s,
    saves the full report and a one-line-per-request summary in ..\LOGS\requesters.
    Read only: requests nothing, writes no registry value.
#>
[CmdletBinding()]
param([string]$Label = '')

$ErrorActionPreference = 'Stop'

function Test-Admin {
    if ($env:ALCHEMY_TEST_POWERCFG) { return $true }
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return (New-Object Security.Principal.WindowsPrincipal($id)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-EnergyEntries([string]$raw) {
    # One element per <div class="log-entry">: its header ("Category:Title") and its name/value rows.
    $entries = @()
    $chunks = $raw -split '<div class="log-entry">'
    foreach ($c in $chunks) {
        $h = [regex]::Match($c, '(?s)<div class="log-entry-header">\s*(.*?)\s*</div>')
        if (-not $h.Success) { continue }
        $rows = [ordered]@{}
        foreach ($m in [regex]::Matches($c, '(?s)<td><span class="detail-name">\s*(.*?)\s*</span></td>\s*<td>\s*(.*?)\s*</td>')) {
            $k = [Net.WebUtility]::HtmlDecode($m.Groups[1].Value.Trim())
            if (-not $rows.Contains($k)) { $rows[$k] = [Net.WebUtility]::HtmlDecode($m.Groups[2].Value.Trim()) }
        }
        $entries += [pscustomobject]@{ Header = [Net.WebUtility]::HtmlDecode($h.Groups[1].Value.Trim()); Rows = $rows }
    }
    return $entries
}

if (-not (Test-Admin)) {
    $a = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    if ($Label) { $a += " -Label `"$Label`"" }
    Start-Process -FilePath (Get-Process -Id $PID).Path -Verb RunAs -ArgumentList $a
    return
}

try {
    Write-Host ''
    Write-Host '  ===== REQUESTERS: who is requesting a timer resolution =====' -ForegroundColor Cyan
    if (-not $Label) { $Label = [string](Read-Host '  Measurement name, Latin letters (e.g. cs2, fortnite, idle)') }
    $Label = ($Label.Trim() -replace '[^A-Za-z0-9_.-]', '_')
    if (-not $Label) { $Label = 'unnamed' }

    $root  = Split-Path -Parent $PSScriptRoot
    $dir   = Join-Path $root 'LOGS\requesters'
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $tmp   = Join-Path ([IO.Path]::GetTempPath()) ('alchemy_energy_' + $stamp + '.html')
    $html  = Join-Path $dir ($Label + '_' + $stamp + '.html')
    $txt   = Join-Path $dir ($Label + '_' + $stamp + '.txt')

    Write-Host '  Recording starts in 10 s and lasts 15 s. Alt+Tab to the game NOW and do not touch anything.' -ForegroundColor Yellow
    for ($i = 10; $i -ge 1; $i--) { Write-Host ('  ' + $i); Start-Sleep -Seconds 1 }
    try { [Console]::Beep(800, 200) } catch { }
    if ($env:ALCHEMY_TEST_POWERCFG) { Copy-Item -LiteralPath $env:ALCHEMY_TEST_POWERCFG -Destination $tmp -Force }
    else { & powercfg.exe /energy /duration 15 /output $tmp | Out-Null }
    try { [Console]::Beep(1200, 200) } catch { }
    if (-not (Test-Path -LiteralPath $tmp)) { throw ('powercfg did not write ' + $tmp) }
    Move-Item -LiteralPath $tmp -Destination $html -Force

    $raw = [IO.File]::ReadAllText($html, [Text.Encoding]::UTF8)
    $entries = @(Get-EnergyEntries $raw)
    $inv = [Globalization.CultureInfo]::InvariantCulture
    $out = New-Object System.Collections.Generic.List[string]
    $out.Add(('label ' + $Label + ', utc ' + (Get-Date).ToUniversalTime().ToString('o')))
    $cur = $entries | Where-Object { $_.Rows.Contains('Current Timer Resolution (100ns units)') } | Select-Object -First 1
    if ($cur) { $out.Add(('current timer resolution ' + $cur.Rows['Current Timer Resolution (100ns units)'] + ' hns')) }
    $req = @($entries | Where-Object { $_.Header -like '*Outstanding Timer Request*' })
    foreach ($e in $req) {
        $p = [string]$e.Rows['Requested Period']
        $v = 0
        $ms = ''
        if ([int]::TryParse($p, [ref]$v)) { $ms = ' (' + ($v / 10000.0).ToString($inv) + ' ms)' }
        $path = [string]$e.Rows['Requesting Process Path']
        $name = $(if ($path) { Split-Path -Leaf $path } else { '?' })
        $out.Add(('request ' + $p + ' hns' + $ms + ', pid ' + [string]$e.Rows['Requesting Process ID'] + ', ' + $name + ', ' + $path))
    }
    if (-not $req.Count) { $out.Add('no outstanding timer request in this window') }
    [IO.File]::WriteAllLines($txt, $out.ToArray(), (New-Object Text.UTF8Encoding($true)))

    Write-Host ''
    foreach ($l in $out) { Write-Host ('  ' + $l) -ForegroundColor $(if ($l -like 'request *') { 'Green' } else { 'Gray' }) }
    Write-Host ''
    Write-Host ('  Report : ' + $html)
    Write-Host ('  Summary: ' + $txt)
} catch {
    Write-Host ('  ERROR: ' + $_.Exception.Message) -ForegroundColor Red
}
if (-not $env:ALCHEMY_TEST_POWERCFG) { [void](Read-Host '  Enter to close') }
