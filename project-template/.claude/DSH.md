# Замки в DeepSeek Harness

Этот шаблон рассчитан на два инструмента: **DeepSeek Harness** (основной) и Claude Code (совместимость).

## DeepSeek Harness — ничего настраивать не нужно

Замки метода включает плагин `method-locks-v2` в профиле DSH (`cordis.patch.yml`). Он сам находит в проекте папку `.claude/hooks` и вызывает:

| Замок | Файл | Что держит |
|---|---|---|
| `protect_tests` | `.claude/hooks/protect_tests.py` | правку защищённых тестов, эталона, проверок приёмки и самих замков |
| `model_router` | `.claude/hooks/model_router.py` | слабую модель на ревью, приёмке, 💰-задаче и высокой сложности |
| `stop_red` | `.claude/hooks/stop_red.py` | завершение работы с красной проверкой или без отметки ревью |
| `session_context` | `.claude/hooks/session_context.py` | журнал текущей задачи при старте сессии |
| `guard` | `~/.dsh/hooks/guard.py` (глобальный) | пароли, опасные команды, разовые правки базы |

Проверка, что плагин включён: в профиле DSH (`C:\Users\ИМЯ\.dsh\profiles\desktop\cordis.patch.yml`) есть строка `method-locks-v2`.

## Claude Code — запасной путь

Файл `.claude/settings.json` описывает те же замки для Claude Code. Если он не нужен, файл можно удалить: DSH его не читает.

## Что важно знать про песочницу DSH

- Тесты, которым нужна временная папка вне проекта, в песочнице могут упасть с «отказано в доступе». Запускайте проверку вне песочницы.
- Отправка на GitHub — через `python "$HOME/.dsh/bin/git_auth.py" push`.
- Правила проекта — `AGENTS.md` (не `CLAUDE.md`); скрипты `check_docs.py` и `dashboard.py` понимают оба имени.
