"""
Проверка перед меткой релиза: паспорт эксплуатации и отчёт приёмки человеком.

Запуск из корня проекта:
  python scripts/check_operations.py              — только паспорт docs/operations.md;
  python scripts/check_operations.py --release N  — паспорт и отчёт docs/acceptance/release-N.md.

Код 0 и строка «Паспорт эксплуатации: ПРОШЛО» (или «Проверка релиза N: ПРОШЛО») —
проверки пройдены. Код 1 и строки «ОШИБКА: …» — что не так.

Проверяется паспорт:
  1. docs/operations.md существует.
  2. На месте шесть разделов: Запуск, Данные и бэкап, Восстановление,
     Логи и ошибки, Откат релиза, Кто что делает при сбое.
  3. Не осталось маркеров [ЗАПОЛНИТЬ].
  4. В AGENTS.md указано «База данных: да» или «База данных: нет»
     (шаблонная строка «да / нет» не считается).
  5. Если база есть: есть команда бэкапа и место хранения (не «не требуется»),
     восстановление проверено (есть «Проверено: …», нет «не проверено»),
     рабочая база не затрагивается («Рабочая база не затрагивается: да»).
  6. Если базы нет: в «Данных и бэкапе» написано «Базы данных нет».
  7. Нет секретов (пароль, токен, ключ со значением) и путей с именем пользователя.

Проверяется отчёт приёмки (только с --release N):
  8. docs/acceptance/release-N.md существует.
  9. В первых двух строках отчёта стоит «🟢 принято».
  10. Раздел «## Приёмка человеком»: не меньше трёх сценариев; у каждого заполнены
      «что ожидал» и «что получил», решение «принято» или «не принято» и дата
      в виде дд.мм.гггг.
  11. Раздел «## Метрика ценности»: «Метрика: не измерено» или цифры в «До:» и «После:».
  12. Нет секретов и путей с именем пользователя (правила те же, что для паспорта).

Библиотеки — только стандартные.
"""
import argparse
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
OPERATIONS = "docs/operations.md"
SECTIONS = ("Запуск", "Данные и бэкап", "Восстановление", "Логи и ошибки", "Откат релиза",
            "Кто что делает при сбое")
FILLED = "[ЗАПОЛНИТЬ"
NOT_CHECKED = ("не проверен", "не проверял", "нет", "tbd")
DB_RE = re.compile(r"^\s*[-*]?\s*База данных\s*:\s*(да|нет)\s*[.,]?\s*$", re.I | re.M)
SECRET_RE = re.compile(
    r"(?i)^\s*[-*]?\s*(секретный\s+ключ|ключ\s+доступа|api\s+key|api\s+ключ|api[_-]?key|пароль|passwd|password|pwd|"
    r"токен|token|ключ|key|секрет|secret)\s*[:=]\s*(.*)$"
)
ENV_REF_RE = re.compile(r"^(\$|%|os\.environ|\[ЗАПОЛНИТЬ)")
USER_PATH_RE = re.compile(r"[A-Za-z]:\\Users\\[^\\\s]+|/(?:home|Users)/[^/\s]+")

ACCEPTANCE = "docs/acceptance"
EMPTY_CELLS = ("…", "—", "-")
DATE_RE = re.compile(r"^\d{2}\.\d{2}\.\d{4}$")
DECISIONS = ("принято", "не принято")


def section_text(text, title):
    """Текст раздела «## title» до следующего заголовка «## »; None — раздела нет."""
    m = re.search(rf"^##\s+{re.escape(title)}\s*$", text, re.M)
    if not m:
        return None
    rest = text[m.end():]
    nxt = re.search(r"^##\s+", rest, re.M)
    return rest[:nxt.start()] if nxt else rest


def field_value(section, name):
    """Значение строки «- Имя: значение» в разделе; None — строки нет."""
    for line in section.splitlines():
        clean = line.replace("**", "").strip().lstrip("-*").strip()
        if clean.lower().startswith(name.lower() + ":"):
            return clean[len(name) + 1:].strip()
    return None


def filled(value):
    """Поле заполнено: не пусто, не маркер и не «не требуется»."""
    if not value:
        return False
    return not value.startswith(FILLED) and not value.lower().startswith("не требуется")


def secret_errors(text):
    """Секреты и пути с именем пользователя — общее правило для паспорта и отчёта приёмки."""
    errors = []
    for num, line in enumerate(text.splitlines(), 1):
        secret = SECRET_RE.match(line)
        if secret:
            value = secret.group(2).strip()
            if value and not ENV_REF_RE.match(value):
                errors.append(f"похоже на секрет: {secret.group(1)} — "
                              f"храни ссылку на переменную окружения (строка {num})")
        if USER_PATH_RE.search(line):
            errors.append(f"путь с именем пользователя (строка {num}) — замени на относительный")
    return errors


def find_errors(agents, operations, release=None):
    errors = []
    if not operations.exists():
        errors = ["нет docs/operations.md — паспорт эксплуатации не создан"]
        if release is not None:
            errors.extend(acceptance_errors(release))
        return errors
    text = operations.read_text(encoding="utf-8-sig")

    sections = {}
    for title in SECTIONS:
        sections[title] = section_text(text, title)
        if sections[title] is None:
            errors.append(f"нет раздела «{title}»")

    body = text[text.find("\n## ") + 1:] if "\n## " in text else text
    unfilled = body.count(FILLED)
    if unfilled:
        errors.append(f"не заполнены обязательные поля: {unfilled} (маркер [ЗАПОЛНИТЬ])")

    db = DB_RE.search(agents.read_text(encoding="utf-8-sig")) if agents.exists() else None
    if not db:
        errors.append("не указано «База данных: да» или «нет» — заполните признак в AGENTS.md")
    elif db.group(1).lower() == "да":
        data = sections.get("Данные и бэкап") or ""
        restore = sections.get("Восстановление") or ""
        db_value = (field_value(data, "База данных") or "").lower()
        if db_value.startswith(("базы данных нет", "нет")):
            errors.append("в «Данных и бэкапе» стоит «Базы данных нет», а в AGENTS.md база есть")
        if not filled(field_value(data, "Команда бэкапа")):
            errors.append("не заполнена команда бэкапа")
        if not filled(field_value(data, "Где хранится бэкап")):
            errors.append("не указано, где хранится бэкап")
        checked = field_value(restore, "Проверено") or ""
        if not filled(checked) or checked.lower().startswith(NOT_CHECKED):
            errors.append("восстановление не проверено — метку релиза не ставим")
        if not re.search(r"(?i)^\s*(?:[-*]\s*)?Рабочая база не затрагивается\s*:\s*да\b", restore, re.M):
            errors.append("не указано, что рабочая база не затрагивается")
    else:
        data = sections.get("Данные и бэкап") or ""
        db_value = field_value(data, "База данных") or ""
        if not db_value.lower().startswith(("базы данных нет", "нет")):
            errors.append("в «Данных и бэкапе» нет «Базы данных нет» — для проекта без базы так и напишите")

    errors.extend(secret_errors(text))
    if release is not None:
        errors.extend(acceptance_errors(release))
    return errors


def cell_empty(value):
    """Ячейка не заполнена: пусто, «…», «—», «-» или маркер [ЗАПОЛНИТЬ…]."""
    clean = value.strip()
    return not clean or clean in EMPTY_CELLS or clean.startswith(FILLED)


def table_rows(section):
    """Строки таблицы раздела без строки-шапки и разделителя."""
    rows = []
    for line in section.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if all(set(cell) <= set("-: ") for cell in cells):
            continue
        if cells and cells[0].lower() in ("№", "n", "no"):
            continue
        rows.append(cells)
    return rows


def acceptance_errors(release):
    """Проверка отчёта приёмки docs/acceptance/release-N.md."""
    path = ROOT / ACCEPTANCE / f"release-{release}.md"
    if not path.exists():
        return [f"нет отчёта приёмки {ACCEPTANCE}/release-{release}.md — "
                f"метку release-{release} не ставим"]
    text = path.read_text(encoding="utf-8-sig")
    errors = []

    head = "\n".join(text.splitlines()[:2])
    if "🟢 принято" not in head:
        errors.append(f"отчёт приёмки не «принято» — метку release-{release} не ставим")

    people = section_text(text, "Приёмка человеком")
    if people is None:
        errors.append("нет раздела «Приёмка человеком» — нужны три сценария ручной проверки")
    else:
        rows = table_rows(people)
        if len(rows) < 3:
            errors.append(f"три сценария ручной проверки обязательны — в отчёте {len(rows)}")
        for index, cells in enumerate(rows, 1):
            cells += [""] * (6 - len(cells))
            number = cells[0].strip() or str(index)
            if cell_empty(cells[2]):
                errors.append(f"сценарий {number}: не заполнено «что ожидал»")
            if cell_empty(cells[3]):
                errors.append(f"сценарий {number}: не заполнено «что получил»")
            decision = cells[4].strip().lower()
            if decision not in DECISIONS:
                errors.append(f"сценарий {number}: нет решения — «принято» или «не принято»")
            elif decision == "не принято":
                errors.append(f"сценарий {number}: не принято — сначала исправляем, "
                              f"потом метка release-{release}")
            if not DATE_RE.match(cells[5].strip()):
                errors.append(f"сценарий {number}: нет даты в виде дд.мм.гггг")

    metric = section_text(text, "Метрика ценности")
    if metric is None:
        errors.append("нет раздела «Метрика ценности» — «Метрика: не измерено» "
                      "или цифры «До:» и «После:»")
    else:
        value = field_value(metric, "Метрика") or ""
        if not value.lower().startswith("не измерено"):
            before = field_value(metric, "До") or ""
            after = field_value(metric, "После") or ""
            if not (re.search(r"\d", before) and re.search(r"\d", after)):
                errors.append("метрика ценности не заполнена — нужны цифры «До:» и «После:» "
                              "или «Метрика: не измерено»")

    errors.extend(secret_errors(text))
    return errors


def main():
    parser = argparse.ArgumentParser(
        description="Проверка паспорта эксплуатации и отчёта приёмки перед меткой релиза.")
    parser.add_argument("--release", type=int, metavar="N",
                        help="номер релиза: дополнительно проверить docs/acceptance/release-N.md")
    args = parser.parse_args()

    agents = ROOT / "AGENTS.md"
    if not agents.exists():
        agents = ROOT / "CLAUDE.md"
    errors = find_errors(agents, ROOT / OPERATIONS, args.release)
    for error in errors:
        print(f"ОШИБКА: {error}")
    if errors:
        title = "Паспорт эксплуатации" if args.release is None else f"Проверка релиза {args.release}"
        print(f"{title}: НЕ ПРОШЛО (ошибок {len(errors)}).")
        sys.exit(1)
    if args.release is None:
        print("Паспорт эксплуатации: ПРОШЛО")
    else:
        print(f"Проверка релиза {args.release}: ПРОШЛО — паспорт и приёмка в порядке")


if __name__ == "__main__":
    main()
