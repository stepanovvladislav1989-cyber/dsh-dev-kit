"""
Проверка паспорта эксплуатации docs/operations.md перед меткой релиза.

Запуск из корня проекта: python scripts/check_operations.py
Код 0 и строка «Паспорт эксплуатации: ПРОШЛО» — паспорт готов.
Код 1 и строки «ОШИБКА: …» — что не так.

Проверяется:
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

Библиотеки — только стандартные.
"""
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


def find_errors(agents, operations):
    errors = []
    if not operations.exists():
        return ["нет docs/operations.md — паспорт эксплуатации не создан"]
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


def main():
    agents = ROOT / "AGENTS.md"
    if not agents.exists():
        agents = ROOT / "CLAUDE.md"
    errors = find_errors(agents, ROOT / OPERATIONS)
    for error in errors:
        print(f"ОШИБКА: {error}")
    if errors:
        print(f"Паспорт эксплуатации: НЕ ПРОШЛО (ошибок {len(errors)}).")
        sys.exit(1)
    print("Паспорт эксплуатации: ПРОШЛО")


if __name__ == "__main__":
    main()
