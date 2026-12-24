"""Тесты скрипта-сторожа runners/run-agy.ps1 на имитации поведения agy."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNNER_PS1 = REPO_ROOT / "runners" / "run-agy.ps1"


def _run_watchdog(
    mock_script: Path,
    work_dir: Path,
    log_dir: Path,
    extra_args: list[str],
) -> subprocess.CompletedProcess:
    cmd = [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(RUNNER_PS1),
        "-WorkDir",
        str(work_dir),
        "-LogDir",
        str(log_dir),
        "-AgyCommand",
        str(mock_script),
        *extra_args,
    ]
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8-sig",
        errors="replace",
        timeout=60,
    )


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell runner is for Windows")
def test_ps1_files_have_utf8_bom():
    """Windows PowerShell 5.1 требует UTF-8 BOM для скриптов с кириллицей."""
    for ps1 in (RUNNER_PS1, REPO_ROOT / "runners" / "install-profile.ps1"):
        assert ps1.read_bytes().startswith(b"\xef\xbb\xbf"), f"Нет UTF-8 BOM в {ps1.name}"


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell runner is for Windows")
def test_success_stream_json(tmp_path: Path):
    """Живой поток step_update + финальный SUCCESS завершается кодом 0 и сохраняет отчёт."""
    work_dir = tmp_path / "demo_project"
    work_dir.mkdir()
    log_dir = tmp_path / "logs"

    mock_ps1 = tmp_path / "mock_agy_ok.ps1"
    mock_ps1.write_text(
        """
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Write-Output '{"event":"step_update","status":"RUNNING","message":"Читаю файлы проекта"}'
Start-Sleep -Milliseconds 300
Write-Output '{"event":"step_update","status":"SUCCESS","message":"Задача выполнена без замечаний"}'
exit 0
""",
        encoding="utf-8-sig",
    )

    res = _run_watchdog(
        mock_ps1,
        work_dir,
        log_dir,
        ["ticket", "Т-001", "-SilenceSeconds", "5", "-TimeoutSeconds", "20", "-MaxAttempts", "2"],
    )
    assert res.returncode == 0, res.stdout + "\n" + res.stderr
    result_files = list(log_dir.glob("*_result.md"))
    assert len(result_files) == 1
    content = result_files[0].read_text(encoding="utf-8")
    assert "SUCCESS" in content
    assert "Задача выполнена без замечаний" in content


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell runner is for Windows")
def test_silence_hang_triggers_retry_with_fallback_model(tmp_path: Path):
    """Зависание в тишине обрывается, на 2-й попытке передаётся запасная модель и инструкция продолжения."""
    work_dir = tmp_path / "demo_project"
    work_dir.mkdir()
    log_dir = tmp_path / "logs"
    state_file = tmp_path / "attempt_counter.txt"
    args_dump = tmp_path / "attempt2_args.txt"

    mock_ps1 = tmp_path / "mock_agy_hang_then_ok.ps1"
    mock_ps1.write_text(
        f"""
$counterFile = '{state_file}'
$argsDump = '{args_dump}'
$n = 0
if (Test-Path $counterFile) {{ $n = [int](Get-Content $counterFile -Raw) }}
$n++
Set-Content -Path $counterFile -Value $n

if ($n -eq 1) {{
    Write-Output '{{"event":"step_update","status":"RUNNING","message":"Думаю..."}}'
    Start-Sleep -Seconds 30
    exit 0
}} else {{
    ($args -join ' ') | Set-Content -Path $argsDump -Encoding UTF8
    Write-Output '{{"event":"step_update","status":"SUCCESS","message":"Продолжил и завершил"}}'
    exit 0
}}
""",
        encoding="utf-8-sig",
    )

    res = _run_watchdog(
        mock_ps1,
        work_dir,
        log_dir,
        [
            "review",
            "-SilenceSeconds",
            "2",
            "-TimeoutSeconds",
            "25",
            "-MaxAttempts",
            "2",
            "-FallbackModel",
            "backup-model-x",
        ],
    )
    assert res.returncode == 0, res.stdout + "\n" + res.stderr
    assert state_file.read_text(encoding="utf-8").strip() == "2"
    attempt2_args = args_dump.read_text(encoding="utf-8")
    assert "backup-model-x" in attempt2_args
    assert "попытка 2 из 2" in attempt2_args
    assert "git status" in attempt2_args


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell runner is for Windows")
def test_live_background_operation_not_killed_by_silence_timer(tmp_path: Path):
    """Если поток молчит, но идёт реальная работа (изменение файла в проекте), сторож не обрывает попытку."""
    work_dir = tmp_path / "demo_project"
    work_dir.mkdir()
    log_dir = tmp_path / "logs"
    counter_file = tmp_path / "runs.txt"

    mock_ps1 = tmp_path / "mock_agy_live_work.ps1"
    mock_ps1.write_text(
        f"""
$cFile = '{counter_file}'
$n = if (Test-Path $cFile) {{ [int](Get-Content $cFile -Raw) }} else {{ 0 }}
$n++
Set-Content -Path $cFile -Value $n

Write-Output '{{"event":"step_update","status":"RUNNING","message":"Запустил долгие тесты"}}'
Start-Sleep -Seconds 1
# Имитируем реальную запись файла в рабочей папке проекта во время тишины в потоке
Set-Content -Path '{work_dir / "progress.tmp"}' -Value 'step1'
Start-Sleep -Seconds 2
Set-Content -Path '{work_dir / "progress.tmp"}' -Value 'step2'
Start-Sleep -Seconds 1
Write-Output '{{"event":"step_update","status":"SUCCESS","message":"Долгая операция завершилась с первой попытки"}}'
exit 0
""",
        encoding="utf-8-sig",
    )

    res = _run_watchdog(
        mock_ps1,
        work_dir,
        log_dir,
        ["validate", "-SilenceSeconds", "2", "-TimeoutSeconds", "20", "-MaxAttempts", "2"],
    )
    assert res.returncode == 0, res.stdout + "\n" + res.stderr
    # Убеждаемся, что сторож НЕ оборвал живую работу — хватило 1 попытки!
    assert counter_file.read_text(encoding="utf-8").strip() == "1"


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell runner is for Windows")
def test_exhausted_attempts_returns_nonzero(tmp_path: Path):
    """Если все попытки завершились без SUCCESS, сторож возвращает код 1 и пишет отчёт."""
    work_dir = tmp_path / "demo_project"
    work_dir.mkdir()
    log_dir = tmp_path / "logs"

    mock_ps1 = tmp_path / "mock_agy_fail.ps1"
    mock_ps1.write_text(
        """
Write-Output '{"event":"step_update","status":"RUNNING","message":"Что-то пошло не так"}'
exit 1
""",
        encoding="utf-8-sig",
    )

    res = _run_watchdog(
        mock_ps1,
        work_dir,
        log_dir,
        ["design", "-SilenceSeconds", "3", "-TimeoutSeconds", "15", "-MaxAttempts", "2"],
    )
    assert res.returncode == 1
    result_files = list(log_dir.glob("*_result.md"))
    assert len(result_files) == 1
    assert "FAILED" in result_files[0].read_text(encoding="utf-8")
