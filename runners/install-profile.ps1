<#
.SYNOPSIS
    Добавляет короткую команду 'fab' в профиль PowerShell для запуска этапов фабрики из любого проекта.
    При наличии битой строки conda.exe (если файл не существует) может аккуратно закомментировать её с бэкапом.
#>
[CmdletBinding()]
param(
    [string]$CommandName = "fab",
    [switch]$FixBrokenConda
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$runnerPath = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "run-agy.ps1"
if (-not (Test-Path -LiteralPath $runnerPath)) {
    throw "Не найден скрипт-сторож: $runnerPath"
}

$profilePath = $PROFILE
$profileDir = Split-Path -Parent $profilePath
if (-not (Test-Path -LiteralPath $profileDir)) {
    New-Item -ItemType Directory -Path $profileDir -Force | Out-Null
}

$existing = ""
if (Test-Path -LiteralPath $profilePath) {
    Copy-Item -LiteralPath $profilePath -Destination "$profilePath.bak" -Force
    $existing = Get-Content -LiteralPath $profilePath -Raw -Encoding UTF8
    if ($null -eq $existing) { $existing = "" }
}

# При запросе аккуратно комментируем битую строку conda.exe, если самого файла conda.exe нет на диске
if ($FixBrokenConda -and $existing -match '(?m)^(.*?conda\.exe.*?)$') {
    $lines = $existing -split "`r?`n"
    $newLines = foreach ($ln in $lines) {
        if ($ln -notmatch '^\s*#' -and $ln -match '["'']([^"'']+conda\.exe)["'']') {
            $condaPath = $Matches[1]
            if (-not (Test-Path -LiteralPath $condaPath)) {
                "# [отключено установщиком fab: файл не найден] $ln"
                continue
            }
        }
        $ln
    }
    $existing = ($newLines -join "`r`n")
}

$startMarker = "# >>> fab-runner >>>"
$endMarker = "# <<< fab-runner <<<"
$block = @"
$startMarker
function $CommandName {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$runnerPath" @args
}
$endMarker
"@

if ($existing -match [regex]::Escape($startMarker)) {
    $pattern = "(?s)" + [regex]::Escape($startMarker) + ".*?" + [regex]::Escape($endMarker)
    $updated = [regex]::Replace($existing, $pattern, $block)
} else {
    $sep = if ([string]::IsNullOrWhiteSpace($existing)) { "" } else { "`r`n`r`n" }
    $updated = $existing.TrimEnd() + $sep + $block + "`r`n"
}

Set-Content -LiteralPath $profilePath -Value $updated -Encoding UTF8
Write-Host "Готово! Команда '$CommandName' добавлена в профиль: $profilePath" -ForegroundColor Green
Write-Host "Откройте новый терминал VS Code и проверяйте: $CommandName --help" -ForegroundColor Gray
