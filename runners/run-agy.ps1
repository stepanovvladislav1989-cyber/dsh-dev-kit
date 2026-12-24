<#
.SYNOPSIS
    Универсальный автономный скрипт-сторож для запуска этапов фабрики через Antigravity CLI (agy) с защитой от зависаний.

.DESCRIPTION
    Запускается из папки любого существующего проекта без копирования файлов в проект.
    Вызывает agy -p в режиме потокового вывода (--output-format stream-json) и отслеживает живую работу по трём уровням:
      1) события потока (step_update и любые новые сообщения сбрасывают таймер тишины);
      2) реальная активность в фоне (работающие дочерние процессы или свежие изменения файлов проекта не дают оборвать живую операцию);
      3) общий аварийный потолок времени (--print-timeout и контроль со стороны сторожа).
    При зависании, превышении потолка или ошибке завершает дерево процессов и автоматически перезапускает задачу
    в чистой сессии (до MaxAttempts попыток) с инструкцией проверить текущее состояние файлов и продолжить с места остановки.

.EXAMPLE
    .\run-agy.ps1 ticket Т-003
.EXAMPLE
    .\run-agy.ps1 review -SilenceMinutes 7 -TimeoutMinutes 30 -FallbackModel "gemini-4-carbon"
.EXAMPLE
    .\run-agy.ps1 "Проверь расчёты в отчёте за март и исправь расхождения"
#>

[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$StageOrTask = "",

    [Parameter(Position = 1, ValueFromRemainingArguments = $true)]
    [string[]]$ExtraArgs = @(),

    [int]$SilenceMinutes = 5,
    [int]$TimeoutMinutes = 20,
    [int]$MaxAttempts = 3,
    [string]$Model = "",
    [string]$FallbackModel = "",
    [string]$Mode = "auto",
    [string]$WorkDir = "",
    [string]$LogDir = "",
    [string]$AgyCommand = "agy",

    # Технические параметры для точной настройки и автотестов (если > 0, перекрывают минуты)
    [int]$SilenceSeconds = 0,
    [int]$TimeoutSeconds = 0
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# --- Настройка кодировки вывода ---
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $OutputEncoding = [System.Text.Encoding]::UTF8
} catch {
    # В неинтерактивном хосте может быть недоступно — не критично
}

# --- Справка при пустом вызове ---
if ([string]::IsNullOrWhiteSpace($StageOrTask) -or $StageOrTask -in @("-h", "--help", "help", "/?")) {
    Write-Host ""
    Write-Host "Автономный запуск фабрики через Antigravity CLI (agy)" -ForegroundColor Cyan
    Write-Host "Использование:" -ForegroundColor White
    Write-Host "  fab <этап или задача> [уточнения] [параметры]"
    Write-Host ""
    Write-Host "Примеры:" -ForegroundColor White
    Write-Host "  fab ticket Т-003"
    Write-Host "  fab review"
    Write-Host "  fab release -TimeoutMinutes 45"
    Write-Host "  fab ticket Т-005 -SilenceMinutes 7 -FallbackModel gemini-4-carbon"
    Write-Host "  fab `"Обнови инструкцию запуска в README.md`""
    Write-Host ""
    Write-Host "Параметры:" -ForegroundColor White
    Write-Host "  -SilenceMinutes <N>    Лимит тишины в минутах (по умолчанию 5)"
    Write-Host "  -TimeoutMinutes <N>    Общий потолок времени в минутах (по умолчанию 20)"
    Write-Host "  -MaxAttempts <N>       Максимум попыток (по умолчанию 3)"
    Write-Host "  -Model <имя>           Основная модель"
    Write-Host "  -FallbackModel <имя>   Запасная модель для повторных попыток (2..N)"
    Write-Host "  -Mode <режим>          Режим agy: auto (по умолчанию), accept-edits, plan, default"
    Write-Host ""
    exit 0
}

# --- Валидация параметров ---
if ($MaxAttempts -lt 1) { $MaxAttempts = 1 }
$effectiveSilenceSec = if ($SilenceSeconds -gt 0) { $SilenceSeconds } else { [Math]::Max(10, $SilenceMinutes * 60) }
$effectiveTimeoutSec = if ($TimeoutSeconds -gt 0) { $TimeoutSeconds } else { [Math]::Max(30, $TimeoutMinutes * 60) }
$printTimeoutArg = if ($TimeoutSeconds -gt 0) { "${TimeoutSeconds}s" } else { "${TimeoutMinutes}m" }

if ([string]::IsNullOrWhiteSpace($WorkDir)) {
    $WorkDir = (Get-Location).Path
}
if (-not (Test-Path -LiteralPath $WorkDir -PathType Container)) {
    Write-Host "[ОШИБКА] Рабочая папка не найдена: $WorkDir" -ForegroundColor Red
    exit 2
}
$WorkDir = (Resolve-Path -LiteralPath $WorkDir).Path

$scriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
if ([string]::IsNullOrWhiteSpace($LogDir)) {
    $LogDir = Join-Path $scriptRoot "logs"
}
if (-not (Test-Path -LiteralPath $LogDir -PathType Container)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

# --- Проверка наличия agy ---
$resolvedCmd = Get-Command $AgyCommand -ErrorAction SilentlyContinue
if (-not $resolvedCmd -and $AgyCommand -eq "agy") {
    $fallbackAgy = Join-Path $env:LOCALAPPDATA "agy\bin\agy.exe"
    if (Test-Path -LiteralPath $fallbackAgy) {
        $resolvedCmd = Get-Command $fallbackAgy -ErrorAction SilentlyContinue
    }
}
if (-not $resolvedCmd) {
    Write-Host "[ОШИБКА] Команда '$AgyCommand' не найдена в системе." -ForegroundColor Red
    Write-Host "Установите Antigravity CLI (agy) и выполните вход в аккаунт, затем повторите запуск." -ForegroundColor Yellow
    Write-Host "Подробности: $(Join-Path $scriptRoot 'README.md')" -ForegroundColor Gray
    exit 127
}

# --- Подготовка имён файлов журналов ---
$knownStages = @("new-project", "design", "slice", "ticket", "review", "validate", "release", "spend")
$isKnownStage = $knownStages -contains $StageOrTask.ToLowerInvariant()

$projectName = (Split-Path -Leaf $WorkDir) -replace '[^a-zA-Z0-9а-яА-ЯёЁ_-]', '_'
$stageSlug = ($StageOrTask -replace '[^a-zA-Z0-9а-яА-ЯёЁ_-]', '_')
if ($stageSlug.Length -gt 32) { $stageSlug = $stageSlug.Substring(0, 32) }
$runStamp = Get-Date -Format "yyyyMMdd-HHmmss"
$baseLogName = "${runStamp}_${projectName}_${stageSlug}"
$summaryLogPath = Join-Path $LogDir "${baseLogName}.log"
$resultFilePath = Join-Path $LogDir "${baseLogName}_result.md"

function Write-RunLog {
    param(
        [string]$Message,
        [string]$Color = "Gray",
        [switch]$NoConsole
    )
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $line = "[$ts] $Message"
    Add-Content -LiteralPath $summaryLogPath -Value $line -Encoding UTF8
    if (-not $NoConsole) {
        Write-Host $line -ForegroundColor $Color
    }
}

# --- Формирование базовой инструкции ---
$extraText = ($ExtraArgs -join " ").Trim()
if ($isKnownStage) {
    $stageLower = $StageOrTask.ToLowerInvariant()
    $basePrompt = "Выполни этап фабрики '$stageLower' в текущей рабочей папке проекта."
    if (-not [string]::IsNullOrWhiteSpace($extraText)) {
        $basePrompt += " Уточнение/аргумент этапа: $extraText."
    }
    if ($stageLower -eq "ticket") {
        $basePrompt += " Режим автономного запуска: дополнительных проверок от пользователя на этапе анонса нет, не жди ответа на анонс — выполняй задачу до конца, останавливайся только по реальному стоп-листу."
    } else {
        $basePrompt += " Действуй автономно по правилам проекта и соответствующему скиллу, останавливайся только при настоящей блокировке из стоп-листа."
    }
} else {
    $basePrompt = $StageOrTask
    if (-not [string]::IsNullOrWhiteSpace($extraText)) {
        $basePrompt += " $extraText"
    }
    $basePrompt += " Работай автономно по правилам текущего проекта, останавливайся только при настоящей блокировке из стоп-листа."
}

function Build-AttemptPrompt {
    param(
        [int]$AttemptNumber,
        [string]$PreviousReason
    )
    if ($AttemptNumber -le 1) {
        return $basePrompt
    }
    $prefix = "ВНИМАНИЕ: Это автоматический перезапуск в чистой сессии (попытка $AttemptNumber из $MaxAttempts). Предыдущая попытка не завершилась успехом (причина: $PreviousReason). СНАЧАЛА проверь текущее состояние файлов в проекте, git status, git diff и журнал текущей задачи (раздел 'Где остановились'), чтобы НЕ дублировать уже выполненную работу. Продолжи незавершённую работу с места остановки до финального завершения. Исходная задача: "
    return ($prefix + $basePrompt)
}

# --- Вспомогательные функции проверки живой работы ---
function Get-ChildWorkProcesses {
    param([int]$RootPid)
    $result = @()
    try {
        $all = @(Get-CimInstance -ClassName Win32_Process -ErrorAction SilentlyContinue | Select-Object ProcessId, ParentProcessId, Name)
        if (-not $all -or $all.Count -eq 0) { return @() }
        $byParent = @{}
        foreach ($p in $all) {
            $ppid = [int]$p.ParentProcessId
            if (-not $byParent.ContainsKey($ppid)) {
                $byParent[$ppid] = New-Object System.Collections.ArrayList
            }
            [void]$byParent[$ppid].Add($p)
        }
        $queue = New-Object System.Collections.Queue
        $queue.Enqueue($RootPid)
        $visited = New-Object 'System.Collections.Generic.HashSet[int]'
        [void]$visited.Add($RootPid)

        # Служебные обёртки и сам agy не считаются "фоновой операцией" (ищем именно дочерние рабочие процессы вроде тестов/сборки)
        $wrapperNames = @("cmd.exe", "conhost.exe", "agy.exe", "powershell.exe", "pwsh.exe")

        while ($queue.Count -gt 0) {
            $curr = [int]$queue.Dequeue()
            if ($byParent.ContainsKey($curr)) {
                foreach ($child in $byParent[$curr]) {
                    $cid = [int]$child.ProcessId
                    if ($visited.Add($cid)) {
                        $queue.Enqueue($cid)
                        $cname = ([string]$child.Name).ToLowerInvariant()
                        # Если у обёртки powershell/cmd есть собственный дочерний процесс, либо это другой рабочий процесс
                        if ($wrapperNames -notcontains $cname) {
                            $result += "$($child.Name) (PID $cid)"
                        } elseif ($curr -ne $RootPid -and $cname -in @("powershell.exe", "pwsh.exe")) {
                            # Вложенный PowerShell (не корневая обёртка) может выполнять скрипт проекта
                            $result += "$($child.Name) (PID $cid)"
                        }
                    }
                }
            }
        }
    } catch {
        # Если WMI/CIM недоступен, не падаем — просто не мешаем основному таймеру
    }
    return $result
}

function Test-RecentWorkspaceActivity {
    param(
        [string]$Path,
        [datetime]$SinceTime
    )
    try {
        $items = Get-ChildItem -LiteralPath $Path -Recurse -File -ErrorAction SilentlyContinue |
            Where-Object {
                $_.LastWriteTime -gt $SinceTime -and
                $_.FullName -notmatch '[\\/]\.git[\\/]' -and
                $_.FullName -notmatch '[\\/]runners[\\/]logs[\\/]' -and
                $_.FullName -notmatch '[\\/]__pycache__[\\/]'
            } |
            Select-Object -First 3
        if ($items) {
            return @($items | ForEach-Object { $_.Name })
        }
    } catch {
        # Игнорируем недоступные подпапки
    }
    return @()
}

function Stop-ProcessTree {
    param([int]$ProcessId)
    try {
        & taskkill.exe /PID $ProcessId /T /F 2>&1 | Out-Null
    } catch {
        try {
            Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
        } catch {}
    }
}

function Escape-CmdArg {
    param([string]$Value)
    # Безопасная упаковка аргумента в двойные кавычки для Windows CreateProcess / cmd /c
    $singleLine = ($Value -replace "(`r`n|`n|`r)", " ").Trim()
    $escaped = $singleLine -replace '"', '\"'
    return "`"$escaped`""
}

function Parse-StreamJsonLine {
    param([string]$Line)
    $info = [ordered]@{
        IsJson     = $false
        EventType  = ""
        Status     = ""
        Message    = ""
        TextChunk  = ""
        IsSuccess  = $false
        IsFailure  = $false
    }
    if ([string]::IsNullOrWhiteSpace($Line)) { return $info }
    $trimmed = $Line.Trim()
    if (-not ($trimmed.StartsWith("{") -and $trimmed.EndsWith("}"))) {
        return $info
    }
    try {
        $obj = $trimmed | ConvertFrom-Json -ErrorAction Stop
        $info.IsJson = $true

        $props = @($obj.PSObject.Properties.Name)
        if ($props -contains "event" -and $obj.event) { $info.EventType = [string]$obj.event }
        elseif ($props -contains "type" -and $obj.type) { $info.EventType = [string]$obj.type }

        # Формат agy CLI 1.6+: вложенные объекты step_update и result
        if ($props -contains "result" -and $obj.result -and -not ($obj.result -is [string])) {
            $rProps = @($obj.result.PSObject.Properties.Name)
            if ($rProps -contains "status" -and $obj.result.status) { $info.Status = [string]$obj.result.status }
            if ($rProps -contains "response" -and $obj.result.response -is [string]) { $info.TextChunk = $obj.result.response }
            if ($rProps -contains "error" -and $obj.result.error) { $info.Message = [string]$obj.result.error }
        }
        if ($props -contains "step_update" -and $obj.step_update -and -not ($obj.step_update -is [string])) {
            $sProps = @($obj.step_update.PSObject.Properties.Name)
            if ($sProps -contains "state" -and $obj.step_update.state) { $info.Status = [string]$obj.step_update.state }
            if ($sProps -contains "step_type" -and $obj.step_update.step_type) { $info.Message = [string]$obj.step_update.step_type }
            if ($sProps -contains "text_delta" -and $obj.step_update.text_delta -is [string] -and -not $info.TextChunk) {
                $info.TextChunk = $obj.step_update.text_delta
            }
        }

        # Плоский формат (совместимость)
        if (-not $info.Status) {
            if ($props -contains "status" -and $obj.status) { $info.Status = [string]$obj.status }
            elseif ($props -contains "state" -and $obj.state) { $info.Status = [string]$obj.state }
        }
        if (-not $info.Message -and $props -contains "message" -and $obj.message) {
            if ($obj.message -is [string]) {
                $info.Message = $obj.message
            } elseif ($obj.message.PSObject.Properties.Name -contains "content") {
                $info.Message = [string]$obj.message.content
            }
        }
        if (-not $info.TextChunk) {
            if ($props -contains "result" -and $obj.result -is [string]) {
                $info.TextChunk = $obj.result
            } elseif ($props -contains "delta" -and $obj.delta -is [string]) {
                $info.TextChunk = $obj.delta
            } elseif ($props -contains "text" -and $obj.text -is [string]) {
                $info.TextChunk = $obj.text
            } elseif ($props -contains "content" -and $obj.content -is [string]) {
                $info.TextChunk = $obj.content
            }
        }

        $statusUpper = $info.Status.ToUpperInvariant()
        $eventLower = $info.EventType.ToLowerInvariant()

        if ($statusUpper -eq "SUCCESS") {
            $info.IsSuccess = $true
        } elseif ($eventLower -eq "result" -and $statusUpper -notin @("ERROR", "FAILED", "FAILURE", "TIMEOUT", "CANCELLED")) {
            $isErr = ($props -contains "is_error" -and $obj.is_error -eq $true)
            if (-not $isErr) { $info.IsSuccess = $true }
        }

        if ($statusUpper -in @("ERROR", "FAILED", "FAILURE", "TIMEOUT", "CANCELLED") -or ($props -contains "is_error" -and $obj.is_error -eq $true)) {
            $info.IsFailure = $true
        }
    } catch {
        # Не валидный JSON — обработаем как обычный текст
    }
    return $info
}

# --- Старт прогона ---
Write-RunLog "Старт автономного запуска: '$StageOrTask' $(if ($extraText) { "($extraText)" })" "Cyan"
Write-RunLog "Проект: $WorkDir" "Gray"
Write-RunLog "Настройки: тишина ${effectiveSilenceSec}с | потолок ${effectiveTimeoutSec}с | попыток до $MaxAttempts | режим $Mode$(if ($Model) { " | модель $Model" })$(if ($FallbackModel) { " | запасная $FallbackModel" })" "Gray"

$overallSuccess = $false
$lastFailureReason = ""
$finalAnswerText = ""

for ($attempt = 1; $attempt -le $MaxAttempts; $attempt++) {
    $attemptStart = Get-Date
    $attemptJsonlPath = Join-Path $LogDir "${baseLogName}_attempt${attempt}.jsonl"
    $attemptPrompt = Build-AttemptPrompt -AttemptNumber $attempt -PreviousReason $lastFailureReason

    $activeModel = $Model
    if ($attempt -gt 1 -and -not [string]::IsNullOrWhiteSpace($FallbackModel)) {
        $activeModel = $FallbackModel
    }

    Write-RunLog "=== Попытка $attempt из $MaxAttempts $(if ($activeModel) { "(модель: $activeModel)" } else { "(модель по умолчанию)" }) ===" "Yellow"

    # Собираем аргументы agy
    $agyArgsList = New-Object System.Collections.Generic.List[string]
    $agyArgsList.Add("-p")
    $agyArgsList.Add((Escape-CmdArg $attemptPrompt))
    $agyArgsList.Add("--output-format")
    $agyArgsList.Add("stream-json")
    $agyArgsList.Add("--print-timeout")
    $agyArgsList.Add($printTimeoutArg)
    if (-not [string]::IsNullOrWhiteSpace($Mode)) {
        $agyArgsList.Add("--mode")
        $agyArgsList.Add($Mode)
    }
    if (-not [string]::IsNullOrWhiteSpace($activeModel)) {
        $agyArgsList.Add("--model")
        $agyArgsList.Add((Escape-CmdArg $activeModel))
    }
    $agyArgsString = ($agyArgsList -join " ")

    # Формируем ProcessStartInfo с учётом особенностей Windows (cmd /c для .cmd/.bat или перенаправленных консольных утилит)
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.WorkingDirectory = $WorkDir
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.RedirectStandardInput = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8

    $cmdSource = $resolvedCmd.Source
    $cmdExt = [System.IO.Path]::GetExtension($cmdSource).ToLowerInvariant()

    if ($cmdExt -eq ".ps1") {
        # Удобно для локальных скриптов и автотестов
        $psi.FileName = "powershell.exe"
        $psi.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$cmdSource`" $agyArgsString"
    } else {
        # На Windows .exe/.cmd/.bat запускаем через cmd /c с UTF-8 (chcp 65001),
        # чтобы консольные потоки не зависали и кириллица не билась
        $psi.FileName = "cmd.exe"
        $psi.Arguments = "/d /c `"chcp 65001 >nul && `"$cmdSource`" $agyArgsString`""
    }

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi

    try {
        [void]$proc.Start()
        # Закрываем stdin сразу, чтобы процесс никогда не завис в ожидании ввода с клавиатуры
        $proc.StandardInput.Close()
    } catch {
        $lastFailureReason = "Не удалось запустить процесс agy: $($_.Exception.Message)"
        Write-RunLog "[ОШИБКА] $lastFailureReason" "Red"
        continue
    }

    $stdoutTask = $proc.StandardOutput.ReadLineAsync()
    $stderrTask = $proc.StandardError.ReadLineAsync()

    $lastEventTime = Get-Date
    $lastActivityCheckTime = Get-Date
    $lastHeartbeatConsole = Get-Date
    $eventCount = 0
    $sawSuccess = $false
    $sawFailure = $false
    $killedReason = ""
    $collectedText = New-Object System.Collections.Generic.List[string]
    $lastStatusMessage = ""
    $stderrLines = New-Object System.Collections.Generic.List[string]

    while ($true) {
        $gotOutput = $false

        if ($stdoutTask -and $stdoutTask.IsCompleted) {
            $line = $null
            try { $line = $stdoutTask.Result } catch { $line = $null }
            if ($null -ne $line) {
                $gotOutput = $true
                $lastEventTime = Get-Date
                $eventCount++
                Add-Content -LiteralPath $attemptJsonlPath -Value $line -Encoding UTF8

                $parsed = Parse-StreamJsonLine -Line $line
                if ($parsed.IsJson) {
                    if ($parsed.Message) { $lastStatusMessage = $parsed.Message }
                    if ($parsed.EventType -eq "result" -and $parsed.TextChunk) {
                        # Финальный result.response содержит полный итоговый ответ целиком — не дублируем с дельтами
                        $collectedText.Clear()
                        $collectedText.Add($parsed.TextChunk)
                    } elseif ($parsed.TextChunk) {
                        $collectedText.Add($parsed.TextChunk)
                    } elseif ($parsed.Message -and $parsed.IsSuccess) {
                        $collectedText.Add($parsed.Message)
                    }

                    if ($parsed.IsSuccess) { $sawSuccess = $true }
                    if ($parsed.IsFailure) { $sawFailure = $true }

                    if ($parsed.EventType -eq "step_update" -or $parsed.IsSuccess -or $parsed.IsFailure) {
                        $shortMsg = if ($parsed.Message) { $parsed.Message } else { $parsed.Status }
                        if ($shortMsg.Length -gt 120) { $shortMsg = $shortMsg.Substring(0, 120) + "..." }
                        Write-RunLog "  шаг [$($parsed.EventType)$(if ($parsed.Status) { "/$($parsed.Status)" })]: $shortMsg" "DarkCyan"
                        $lastHeartbeatConsole = Get-Date
                    }
                } else {
                    # Обычный текст в stdout тоже сохраняем на случай нестандартного вывода
                    if (-not [string]::IsNullOrWhiteSpace($line)) {
                        $collectedText.Add($line)
                    }
                }
                $stdoutTask = $proc.StandardOutput.ReadLineAsync()
            } else {
                $stdoutTask = $null
            }
        }

        if ($stderrTask -and $stderrTask.IsCompleted) {
            $errLine = $null
            try { $errLine = $stderrTask.Result } catch { $errLine = $null }
            if ($null -ne $errLine) {
                $gotOutput = $true
                if (-not [string]::IsNullOrWhiteSpace($errLine)) {
                    $stderrLines.Add($errLine)
                    Add-Content -LiteralPath $attemptJsonlPath -Value "[STDERR] $errLine" -Encoding UTF8
                }
                $stderrTask = $proc.StandardError.ReadLineAsync()
            } else {
                $stderrTask = $null
            }
        }

        if ($proc.HasExited -and $null -eq $stdoutTask -and $null -eq $stderrTask) {
            break
        }

        $now = Get-Date
        $totalElapsedSec = ($now - $attemptStart).TotalSeconds
        $silenceElapsedSec = ($now - $lastEventTime).TotalSeconds

        # 1. Аварийный общий потолок времени (+15с запас поверх --print-timeout)
        $hardLimitSec = $effectiveTimeoutSec + 15
        if ($totalElapsedSec -ge $hardLimitSec) {
            $killedReason = "Превышен общий потолок времени (${effectiveTimeoutSec}с)"
            Write-RunLog "[СТОП] $killedReason — принудительно завершаю процесс (PID $($proc.Id))." "Red"
            Stop-ProcessTree -ProcessId $proc.Id
            break
        }

        # 2. Проверка таймера тишины с защитой от обрыва реально выполняемой операции
        if ($silenceElapsedSec -ge $effectiveSilenceSec) {
            $childProcs = @(Get-ChildWorkProcesses -RootPid $proc.Id)
            $recentFiles = @(Test-RecentWorkspaceActivity -Path $WorkDir -SinceTime $lastEventTime)

            if ($childProcs.Count -gt 0 -or $recentFiles.Count -gt 0) {
                $activityDesc = @()
                if ($childProcs.Count -gt 0) { $activityDesc += "активные процессы: $(($childProcs | Select-Object -First 3) -join ', ')" }
                if ($recentFiles.Count -gt 0) { $activityDesc += "изменены файлы: $($recentFiles -join ', ')" }
                Write-RunLog "  тишина в потоке $([int]$silenceElapsedSec)с, но идёт живая работа ($($activityDesc -join '; ')) — продолжаю ждать." "DarkYellow"
                # Сдвигаем отметку тишины, чтобы снова проверить через половину интервала тишины (минимум 5с)
                $graceBack = [Math]::Min($effectiveSilenceSec - 5, [Math]::Floor($effectiveSilenceSec / 2))
                if ($graceBack -lt 0) { $graceBack = 0 }
                $lastEventTime = $now.AddSeconds(-$graceBack)
            } else {
                $killedReason = "Зависание: полная тишина $([int]$silenceElapsedSec)с (нет событий, фоновых процессов и изменений файлов)"
                Write-RunLog "[СТОП] $killedReason — принудительно завершаю процесс (PID $($proc.Id))." "Red"
                Stop-ProcessTree -ProcessId $proc.Id
                break
            }
        }

        # Периодический пульс в терминал раз в 60 секунд, чтобы было видно, что сторож жив
        if (($now - $lastHeartbeatConsole).TotalSeconds -ge 60) {
            Write-RunLog "  в работе: прошло $([int]$totalElapsedSec)с, событий: $eventCount, тишина: $([int]$silenceElapsedSec)с" "DarkGray"
            $lastHeartbeatConsole = $now
        }

        if (-not $gotOutput) {
            Start-Sleep -Milliseconds 250
        }
    }

    if (-not $proc.HasExited) {
        try { [void]$proc.WaitForExit(3000) } catch {}
    }

    $exitCode = if ($proc.HasExited) { $proc.ExitCode } else { -1 }
    $attemptDurationSec = [int]((Get-Date) - $attemptStart).TotalSeconds

    if ([string]::IsNullOrWhiteSpace($killedReason) -and $exitCode -eq 0 -and $sawSuccess -and -not $sawFailure) {
        $overallSuccess = $true
        $finalAnswerText = ($collectedText -join "`n").Trim()
        if ([string]::IsNullOrWhiteSpace($finalAnswerText) -and -not [string]::IsNullOrWhiteSpace($lastStatusMessage)) {
            $finalAnswerText = $lastStatusMessage
        }
        Write-RunLog "[ГОТОВО] Попытка $attempt завершилась статусом SUCCESS за ${attemptDurationSec}с (событий: $eventCount)." "Green"
        break
    }

    # Определяем причину неуспеха попытки
    if (-not [string]::IsNullOrWhiteSpace($killedReason)) {
        $lastFailureReason = $killedReason
    } elseif ($sawFailure) {
        $lastFailureReason = "Агент вернул статус ошибки (код выхода $exitCode): $lastStatusMessage"
    } elseif ($exitCode -ne 0) {
        $errSample = if ($stderrLines.Count -gt 0) { ($stderrLines | Select-Object -Last 2) -join " | " } else { "без подробностей в stderr" }
        $lastFailureReason = "Процесс завершился с кодом $exitCode ($errSample)"
    } else {
        $lastFailureReason = "Процесс завершился без финального статуса SUCCESS (код 0, событий: $eventCount)"
    }

    Write-RunLog "[НЕУДАЧА] Попытка $attempt из $MaxAttempts не завершена за ${attemptDurationSec}с: $lastFailureReason" "Yellow"

    if ($attempt -lt $MaxAttempts) {
        Write-RunLog "Перезапуск в чистой сессии через 3 секунды..." "Yellow"
        Start-Sleep -Seconds 3
    }
}

# --- Сохранение итогового файла ---
$resultHeader = @(
    "# Итог автономного запуска"
    ""
    "- **Дата:** $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
    "- **Проект:** $WorkDir"
    "- **Этап / задача:** $StageOrTask $(if ($extraText) { "($extraText)" })"
    "- **Статус:** $(if ($overallSuccess) { 'SUCCESS (готово)' } else { 'FAILED (не завершено)' })"
    "- **Журнал попыток:** $summaryLogPath"
    ""
    "## Ответ агента"
    ""
)

if ($overallSuccess) {
    $body = if (-not [string]::IsNullOrWhiteSpace($finalAnswerText)) { $finalAnswerText } else { "(Финальный статус SUCCESS получен без текстового сообщения.)" }
} else {
    $body = "Автономный запуск не завершился успехом за $MaxAttempts попыток.`nПоследняя причина: $lastFailureReason"
}

($resultHeader -join "`n") + $body | Set-Content -LiteralPath $resultFilePath -Encoding UTF8

Write-Host ""
if ($overallSuccess) {
    Write-Host "ГОТОВО: задача выполнена успешно." -ForegroundColor Green
    Write-Host "Итоговый ответ: $resultFilePath" -ForegroundColor Gray
    Write-Host "Журнал попыток: $summaryLogPath" -ForegroundColor Gray
    exit 0
} else {
    Write-Host "СТОП: не удалось завершить за $MaxAttempts попыток." -ForegroundColor Red
    Write-Host "Последняя причина: $lastFailureReason" -ForegroundColor Yellow
    Write-Host "Журнал попыток: $summaryLogPath" -ForegroundColor Gray
    Write-Host "Отчёт: $resultFilePath" -ForegroundColor Gray
    exit 1
}
