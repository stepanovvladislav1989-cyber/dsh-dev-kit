#!/usr/bin/env python3
"""Расходы DeepSeek Harness из журнала плагина dsh-cost-meter.

Печатает сегодняшнюю стоимость по сессиям и моделям в долларах.
Читает только файл журнала, ничего не меняет. Ошибка журнала не роняет работу:
печатает предупреждение и выходит с кодом 0.

Использование:
    python spend.py            # сегодня
    python spend.py 2026-11-30 # конкретный день (ГГГГ-ММ-ДД)
    python spend.py --total    # вся история из журнала
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

LEDGER = Path(os.environ.get("DSH_HOME", Path.home() / ".dsh")) / "storages" / "cost-meter" / "ledger.json"


def money(value: float) -> str:
    return f"${value:,.4f}".replace(",", " ")


def load() -> dict:
    with LEDGER.open(encoding="utf-8") as handle:
        return json.load(handle)


def print_day(day: dict, title: str) -> None:
    if not day:
        print(f"{title}: записей нет")
        return
    print(f"{title}: {money(day.get('cost', 0))} · вызовов {day.get('calls', 0)}")
    for session in day.get("sessions", []):
        total = money(session.get("cost", 0))
        models = ", ".join(sorted(session.get("byProviderModel", {}))) or "—"
        calls = session.get("calls", 0)
        print(f"  {session.get('id', '?')}: {total} · вызовов {calls} · {models}")


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # Windows по умолчанию печатает в cp1251
        except (AttributeError, ValueError):
            pass
    try:
        ledger = load()
        days = ledger.get("days", {})
        if not isinstance(days, dict):
            raise ValueError("журнал без раздела days")
    except FileNotFoundError:
        print(f"Журнал расходов не найден: {LEDGER}")
        print("Плагин dsh-cost-meter ещё не записал ни одного вызова.")
        return 0
    except (OSError, ValueError, AttributeError, TypeError) as error:
        print(f"Журнал расходов не читается: {error}")
        return 0

    try:
        report(days, argv)
    except (AttributeError, TypeError, ValueError) as error:
        # Формат журнала изменился у нового плагина — не роняем работу агента.
        print(f"Журнал расходов в неожиданном формате: {error}")
    return 0


def report(days: dict, argv: list[str]) -> None:
    if "--total" in argv:
        total = sum(float(day.get("cost", 0) or 0) for day in days.values())
        calls = sum(int(day.get("calls", 0) or 0) for day in days.values())
        print(f"Всего за {len(days)} дн.: {money(total)} · вызовов {calls}")
        return

    wanted = next((arg for arg in argv if arg[:1].isdigit()), None)
    if wanted:
        print_day(days.get(wanted, {}), wanted)
        return

    today = datetime.now().strftime("%Y-%m-%d")
    print_day(days.get(today, {}), f"Сегодня ({today})")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
