"""
Тесты самого комплекта (не проекта): проверка документов check_docs.py из project-template,
связь бриф → ТР → задачи. Каждый тест собирает маленький проект во временной папке
и запускает на нём копию скрипта. Запуск из корня комплекта: python -m pytest tests
"""
import shutil
import subprocess
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "project-template"
SCRIPT = TEMPLATE / "scripts" / "check_docs.py"
RELEASE_SCRIPT = TEMPLATE / "scripts" / "check_operations.py"

BRIEF = "# Бриф\n\nБ-1. Хочу видеть акт сверки.\n\nБ-2. Копейки должны сходиться.\n"


def tr(num, status="открыто", source="Источник: допрос, тема 1"):
    lines = [f"### ТР-{num}. Требование {num}", "Что должно быть."]
    if source:
        lines.append(source)
    if status:
        lines.append(f"Статус: {status}")
    return "\n".join(lines) + "\n\n"


def ticket(num, field="ТР-01", extra=""):
    return f"# Т-{num}. Задача\n\n**Требования:** {field}  **Правила:** —\n{extra}"


def check(cwd, script):
    res = subprocess.run([sys.executable, str(script)], cwd=cwd,
                         capture_output=True, text=True, encoding="utf-8")
    return res.returncode, res.stdout


def run(tmp_path, requirements, tickets=None, brief=None):
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts" / "check_docs.py")
    docs = tmp_path / "docs"
    (docs / "tickets").mkdir(parents=True)
    (docs / "requirements.md").write_text("# Требования\n\n" + requirements, encoding="utf-8")
    if brief is not None:
        (docs / "brief.md").write_text(brief, encoding="utf-8")
    for name, text in (tickets or {}).items():
        (docs / "tickets" / name).write_text(text, encoding="utf-8")
    return check(tmp_path, tmp_path / "scripts" / "check_docs.py")


def test_chistyy_shablon_bez_oshibok_i_preduprezhdeniy():
    code, out = check(TEMPLATE, SCRIPT)
    assert code == 0, out
    assert "ошибок 0, предупреждений 0" in out


def test_vse_svyazano_proshlo(tmp_path):
    code, out = run(tmp_path, tr("01", source="Из брифа: «Хочу видеть акт сверки» (Б-1)")
                    + tr("02", source="Из брифа: «Копейки должны сходиться» (Б-2)"),
                    {"T-001.md": ticket("001", "ТР-01, ТР-02")}, BRIEF)
    assert code == 0, out
    assert "ошибок 0, предупреждений 0" in out


def test_tr_bez_zadachi_oshibka(tmp_path):
    code, out = run(tmp_path, tr("01") + tr("02"), {"T-001.md": ticket("001")})
    assert code == 1
    assert "ОШИБКА: На ТР-02 не ссылается ни одна задача" in out


def test_tr_tolko_v_ne_vkhodit_ne_schitaetsya(tmp_path):
    extra = "\n## Не входит в задачу\n\n- ТР-02 — позже\n"
    code, out = run(tmp_path, tr("01") + tr("02"), {"T-001.md": ticket("001", extra=extra)})
    assert code == 1
    assert "ОШИБКА: На ТР-02 не ссылается ни одна задача" in out


def test_tr_otlozheno_i_snyato_bez_zadachi_mozhno(tmp_path):
    code, out = run(tmp_path, tr("01") + tr("02", "отложено — во второй релиз") + tr("03", "снято — не нужно"),
                    {"T-001.md": ticket("001")})
    assert code == 0, out
    assert "ошибок 0, предупреждений 0" in out


def test_status_zhirnyy_s_bolshoy_bukvy(tmp_path):
    req = "### ТР-01. А\nИсточник: допрос\n**Статус:** Отложено — во второй релиз\n\n"
    code, out = run(tmp_path, req + tr("02"), {"T-001.md": ticket("001", "ТР-02")})
    assert code == 0, out
    assert "ошибок 0, предупреждений 0" in out


def test_otlozheno_bez_prichiny_preduprezhdenie(tmp_path):
    code, out = run(tmp_path, tr("01", "отложено"))
    assert code == 0, out
    assert "ТР-01: у статуса «отложено» нет причины" in out


def test_do_narezki_tr_bez_zadachi_ne_oshibka(tmp_path):
    code, out = run(tmp_path, tr("01"))
    assert code == 0, out


def test_zadacha_bez_tr_oshibka(tmp_path):
    code, out = run(tmp_path, tr("01"), {"T-001.md": ticket("001"), "T-002.md": ticket("002", "—")})
    assert code == 1
    assert "ОШИБКА: Задача Т-002 не ссылается ни на одно ТР" in out


def test_zadacha_bez_stroki_trebovaniya_oshibka(tmp_path):
    code, out = run(tmp_path, tr("01"), {"T-001.md": ticket("001"), "T-002.md": "# Т-002. Задача\n\nТекст.\n"})
    assert code == 1
    assert "ОШИБКА: Задача Т-002 не ссылается ни на одно ТР" in out


def test_tr_bez_istochnika_i_statusa_preduprezhdenie(tmp_path):
    code, out = run(tmp_path, tr("01", status="", source=""))
    assert code == 0, out
    assert "У ТР-01 нет строки «Из брифа: …» или «Источник: …»" in out
    assert "У ТР-01 нет строки «Статус: …»" in out


def test_status_sosednego_tr_ne_peretekaet(tmp_path):
    code, out = run(tmp_path, tr("01", status="") + tr("02", "отложено — позже") + tr("03"),
                    {"T-001.md": ticket("001", "ТР-03")})
    assert code == 1
    assert "У ТР-01 нет строки «Статус: …»" in out
    assert "ОШИБКА: На ТР-01 не ссылается ни одна задача" in out


def test_podzagolovok_vnutri_tr_ne_obryvaet_razdel(tmp_path):
    req = "### ТР-01. А\nЧто должно быть.\n\n#### Пример\n\nТекст.\n\nИсточник: допрос\nСтатус: открыто\n\n"
    code, out = run(tmp_path, req)
    assert code == 0, out
    assert "ошибок 0, предупреждений 0" in out


def test_status_sdelano_vruchnuyu_preduprezhdenie(tmp_path):
    code, out = run(tmp_path, tr("01", status="сделано"))
    assert code == 0, out
    assert "ТР-01: статус «сделано» не из списка: открыто, отложено, снято" in out


def test_abzac_brifa_bez_ssylki_preduprezhdenie(tmp_path):
    code, out = run(tmp_path, tr("01", source="Из брифа: «Хочу видеть акт сверки» (Б-1)"), brief=BRIEF)
    assert code == 0, out
    assert "Абзац брифа Б-2 не упомянут ни в одном документе" in out
    assert "Б-1 не упомянут" not in out


def test_ssylka_na_nesushchestvuyushchiy_abzac_oshibka(tmp_path):
    code, out = run(tmp_path, tr("01", source="Из брифа: «…» (Б-7)"), brief=BRIEF)
    assert code == 1
    assert "ОШИБКА: Б-7 упомянут, но такого абзаца в брифе нет" in out


def test_bez_brifa_nomera_b_ne_proveryayutsya(tmp_path):
    code, out = run(tmp_path, tr("01", source="Источник: допрос, склад в корпусе Б-2"))
    assert code == 0, out


def test_nomera_vnutri_brifa_ne_proveryayutsya(tmp_path):
    brief = "# Бриф\n\nБ-1. Как в старой программе, где правило ПР-99 и [ссылка](нет.md).\n"
    code, out = run(tmp_path, tr("01", source="Из брифа: «как в старой программе» (Б-1)"), brief=brief)
    assert code == 0, out
    assert "ошибок 0, предупреждений 0" in out


# --- Паспорт эксплуатации: проверка перед меткой релиза (Т-101) ---

AGENTS_DB_NO = "# Проект\n\n- База данных: нет\n"
AGENTS_DB_YES = "# Проект\n\n- База данных: да\n"

PASSPORT_DB_NO = """# Паспорт эксплуатации

## Запуск
- Команда: python app.py
- Ожидаемый результат: открывается главное окно

## Данные и бэкап
- База данных: Базы данных нет
- Где лежат данные: файлы в папке data
- Команда бэкапа: не требуется
- Где хранится бэкап: не требуется

## Восстановление
- Команда проверки восстановления: не требуется
- Проверено: не требуется
- Рабочая база не затрагивается: не требуется

## Логи и ошибки
- Где смотреть логи: logs/app.log
- Что считать сбоем: приложение не запускается
- Кому сообщать: пользователь

## Откат релиза
- Как откатить: вернуть предыдущий коммит
- Что проверить после отката: приложение запускается

## Кто что делает при сбое
| Роль | Что делает | Когда |
|---|---|---|
| Пользователь | сообщает о сбое | сразу |
"""

PASSPORT_DB_YES = """# Паспорт эксплуатации

## Запуск
- Команда: python app.py
- Ожидаемый результат: открывается главное окно

## Данные и бэкап
- База данных: есть, PostgreSQL 16
- Где лежат данные: база app на сервере
- Команда бэкапа: python scripts/backup.py
- Где хранится бэкап: backups/

## Восстановление
- Команда проверки восстановления: python scripts/restore_check.py
- Проверено: 05.12.2026, 10 из 10 записей
- Рабочая база не затрагивается: да

## Логи и ошибки
- Где смотреть логи: logs/app.log
- Что считать сбоем: приложение не запускается
- Кому сообщать: пользователь

## Откат релиза
- Как откатить: вернуть предыдущий коммит
- Что проверить после отката: приложение запускается

## Кто что делает при сбое
| Роль | Что делает | Когда |
|---|---|---|
| Пользователь | сообщает о сбое | сразу |
"""


def run_release(tmp_path, agents=AGENTS_DB_NO, operations=PASSPORT_DB_NO, release=None, acceptance=None):
    (tmp_path / "scripts").mkdir()
    shutil.copy(RELEASE_SCRIPT, tmp_path / "scripts" / "check_operations.py")
    (tmp_path / "AGENTS.md").write_text(agents, encoding="utf-8")
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "requirements.md").write_text("# Требования\n", encoding="utf-8")
    if operations is not None:
        (docs / "operations.md").write_text(operations, encoding="utf-8")
    if acceptance is not None:
        (docs / "acceptance").mkdir(exist_ok=True)
        (docs / "acceptance" / f"release-{release or 1}.md").write_text(acceptance, encoding="utf-8")
    cmd = [sys.executable, str(tmp_path / "scripts" / "check_operations.py")]
    if release is not None:
        cmd += ["--release", str(release)]
    res = subprocess.run(
        cmd, cwd=tmp_path, capture_output=True, text=True, encoding="utf-8",
    )
    return res.returncode, res.stdout


def test_release_bez_pasporta_oshibka(tmp_path):
    code, out = run_release(tmp_path, operations=None)
    assert code == 1
    assert "нет docs/operations.md" in out


def test_release_pustoy_pasport_oshibka(tmp_path):
    code, out = run_release(tmp_path, operations=PASSPORT_DB_NO.replace("python app.py", "[ЗАПОЛНИТЬ]"))
    assert code == 1
    assert "не заполнены обязательные поля" in out


def test_release_bez_bazy_prohodit(tmp_path):
    code, out = run_release(tmp_path)
    assert code == 0, out


def test_release_s_bazoy_prohodit(tmp_path):
    code, out = run_release(tmp_path, agents=AGENTS_DB_YES, operations=PASSPORT_DB_YES)
    assert code == 0, out


def test_release_s_bazoy_bez_vosstanovleniya_oshibka(tmp_path):
    ops = PASSPORT_DB_YES.replace("Проверено: 05.12.2026, 10 из 10 записей", "Проверено: не проверено")
    code, out = run_release(tmp_path, agents=AGENTS_DB_YES, operations=ops)
    assert code == 1
    assert "восстановление не проверено" in out


def test_release_s_bazoy_bez_bekapa_oshibka(tmp_path):
    ops = PASSPORT_DB_YES.replace("Команда бэкапа: python scripts/backup.py", "Команда бэкапа: не требуется")
    code, out = run_release(tmp_path, agents=AGENTS_DB_YES, operations=ops)
    assert code == 1
    assert "не заполнена команда бэкапа" in out


def test_release_bez_stroki_bazy_oshibka(tmp_path):
    code, out = run_release(tmp_path, agents="# Проект\n")
    assert code == 1
    assert "не указано «База данных" in out


def test_release_parol_v_pasporte_oshibka(tmp_path):
    ops = PASSPORT_DB_NO + "\nПароль: hunter2\n"
    code, out = run_release(tmp_path, operations=ops)
    assert code == 1
    assert "похоже на секрет" in out


def test_release_put_s_imenem_oshibka(tmp_path):
    ops = PASSPORT_DB_NO + "\nC:\\Users\\Иван\\project\n"
    code, out = run_release(tmp_path, operations=ops)
    assert code == 1
    assert "путь с именем пользователя" in out


def test_release_net_razdela_oshibka(tmp_path):
    ops = PASSPORT_DB_NO.replace("## Откат релиза", "## Другое")
    code, out = run_release(tmp_path, operations=ops)
    assert code == 1
    assert "нет раздела «Откат релиза»" in out


def test_release_klyuch_v_pasporte_oshibka(tmp_path):
    ops = PASSPORT_DB_NO + "\nКлюч: abc123\n"
    code, out = run_release(tmp_path, operations=ops)
    assert code == 1
    assert "похоже на секрет" in out


def test_release_provereno_net_oshibka(tmp_path):
    ops = PASSPORT_DB_YES.replace("Проверено: 05.12.2026, 10 из 10 записей", "Проверено: нет")
    code, out = run_release(tmp_path, agents=AGENTS_DB_YES, operations=ops)
    assert code == 1
    assert "восстановление не проверено" in out


def test_release_podskazka_ne_lomaet_zapolnennyy_pasport(tmp_path):
    ops = PASSPORT_DB_YES.replace(
        "## Восстановление\n",
        "## Восстановление\n\nЕсли не проверяли — «не проверено».\n",
    )
    code, out = run_release(tmp_path, agents=AGENTS_DB_YES, operations=ops)
    assert code == 0, out


def test_release_instrukciya_s_markerom_ne_meshaet(tmp_path):
    ops = PASSPORT_DB_NO.replace(
        "# Паспорт эксплуатации\n",
        "# Паспорт эксплуатации\n\nПоля с маркером [ЗАПОЛНИТЬ] обязательны.\n",
    )
    code, out = run_release(tmp_path, operations=ops)
    assert code == 0, out


def test_release_podskazka_bazy_ne_lomaet(tmp_path):
    ops = PASSPORT_DB_YES.replace(
        "- База данных: есть, PostgreSQL 16",
        "- База данных: есть, PostgreSQL 16 — «Базы данных нет» или «есть»",
    )
    code, out = run_release(tmp_path, agents=AGENTS_DB_YES, operations=ops)
    assert code == 0, out


def test_release_api_key_v_pasporte_oshibka(tmp_path):
    ops = PASSPORT_DB_NO + "\nAPI key: abc123\n"
    code, out = run_release(tmp_path, operations=ops)
    assert code == 1
    assert "похоже на секрет" in out


# --- Приёмка человеком и метрика ценности (Т-102) ---

ACCEPTANCE_OK = """# Приёмка релиза 1 — подтверждено 3 из 3
**Дата:** 05.12.2026 · **Итог:** 🟢 принято — все подтверждены | **Проверял:** acceptor

## Не подтверждено и не удалось проверить

нет

## По каждому требованию

| ТР | Итог | Что запускал | Что ожидал и откуда | Что увидел | Файл проверки |
|---|---|---|---|---|---|
| ТР-01. Акт сверки | ✅ подтверждено | запуск на данных за ноябрь | сальдо 1 250,00 | 1 250,00 | tests/blind/release-1/test_tr01.py |

## Приёмка человеком

Заполняет пользователь после ручной проверки на реальных данных.

| № | Что проверял | Что ожидал | Что получил | Решение | Дата |
|---|---|---|---|---|---|
| 1 | запуск на своих данных | окно открывается | окно открылось | принято | 05.12.2026 |
| 2 | акт сверки за ноябрь | сальдо 1 250,00 | 1 250,00 | принято | 05.12.2026 |
| 3 | выгрузка в Excel | файл открывается | файл открылся | принято | 05.12.2026 |

## Метрика ценности

- Метрика: время на один акт, минут
- До: 40
- После: 5
"""


def test_shablon_priyomki_soderzhit_blok_cheloveka():
    text = (TEMPLATE / "docs" / "acceptance" / "_template.md").read_text(encoding="utf-8")
    assert "## Приёмка человеком" in text
    assert "## Метрика ценности" in text
    assert "Что ожидал" in text and "Что получил" in text
    assert "Решение" in text and "Дата" in text


def test_release_priyomka_chelovekom_zapolnena_prohodit(tmp_path):
    code, out = run_release(tmp_path, release=1, acceptance=ACCEPTANCE_OK)
    assert code == 0, out


def test_release_priyomka_bez_otchyota_oshibka(tmp_path):
    code, out = run_release(tmp_path, release=1)
    assert code == 1
    assert "нет отчёта приёмки" in out


def test_release_priyomka_bez_scenariev_oshibka(tmp_path):
    report = ACCEPTANCE_OK.replace(
        "| 3 | выгрузка в Excel | файл открывается | файл открылся | принято | 05.12.2026 |\n", ""
    )
    code, out = run_release(tmp_path, release=1, acceptance=report)
    assert code == 1
    assert "три сценария" in out


def test_release_priyomka_bez_daty_oshibka(tmp_path):
    report = ACCEPTANCE_OK.replace(
        "| 3 | выгрузка в Excel | файл открывается | файл открылся | принято | 05.12.2026 |",
        "| 3 | выгрузка в Excel | файл открывается | файл открылся | принято |  |",
    )
    code, out = run_release(tmp_path, release=1, acceptance=report)
    assert code == 1
    assert "нет даты" in out


def test_release_priyomka_bez_resheniya_oshibka(tmp_path):
    report = ACCEPTANCE_OK.replace(
        "| 2 | акт сверки за ноябрь | сальдо 1 250,00 | 1 250,00 | принято | 05.12.2026 |",
        "| 2 | акт сверки за ноябрь | сальдо 1 250,00 | 1 250,00 |  | 05.12.2026 |",
    )
    code, out = run_release(tmp_path, release=1, acceptance=report)
    assert code == 1
    assert "нет решения" in out


def test_release_priyomka_ne_prinyato_oshibka(tmp_path):
    report = ACCEPTANCE_OK.replace(
        "| 3 | выгрузка в Excel | файл открывается | файл открылся | принято | 05.12.2026 |",
        "| 3 | выгрузка в Excel | файл открывается | файл не открылся | не принято | 05.12.2026 |",
    )
    code, out = run_release(tmp_path, release=1, acceptance=report)
    assert code == 1
    assert "не принято" in out


def test_release_priyomka_bez_metriki_oshibka(tmp_path):
    report = ACCEPTANCE_OK.split("## Метрика ценности")[0]
    code, out = run_release(tmp_path, release=1, acceptance=report)
    assert code == 1
    assert "Метрика ценности" in out


def test_release_priyomka_metrika_ne_izmereno_prohodit(tmp_path):
    report = ACCEPTANCE_OK.replace(
        "- Метрика: время на один акт, минут\n- До: 40\n- После: 5\n",
        "- Метрика: не измерено\n",
    )
    code, out = run_release(tmp_path, release=1, acceptance=report)
    assert code == 0, out


def test_release_priyomka_metrika_bez_cifry_oshibka(tmp_path):
    report = ACCEPTANCE_OK.replace("- До: 40\n- После: 5\n", "- До: много\n- После: мало\n")
    code, out = run_release(tmp_path, release=1, acceptance=report)
    assert code == 1
    assert "метрика ценности не заполнена" in out


def test_release_priyomka_sekret_v_otchyote_oshibka(tmp_path):
    code, out = run_release(tmp_path, release=1, acceptance=ACCEPTANCE_OK + "\nПароль: hunter2\n")
    assert code == 1
    assert "похоже на секрет" in out


def test_release_priyomka_put_s_imenem_oshibka(tmp_path):
    code, out = run_release(tmp_path, release=1, acceptance=ACCEPTANCE_OK + "\nC:\\Users\\Иван\\report\n")
    assert code == 1
    assert "путь с именем пользователя" in out


def test_release_priyomka_otchyot_ne_prinyat_oshibka(tmp_path):
    report = ACCEPTANCE_OK.replace("🟢 принято — все подтверждены", "🟡 не принято — пунктов ниже: 1")
    code, out = run_release(tmp_path, release=1, acceptance=report)
    assert code == 1
    assert "не «принято»" in out


def test_release_bez_nomera_releza_priyomku_ne_chekaet(tmp_path):
    report = "# Приёмка релиза 1\n\nЕщё не заполнено.\n"
    code, out = run_release(tmp_path, acceptance=report)
    assert code == 0, out
