# Замки проекта (универсальное подключение)

В папке `.claude/hooks/` лежат автоматические замки проекта. Они написаны на стандартном Python и не зависят от конкретного ИИ-агента.

| Замок | Файл | Что держит |
|---|---|---|
| `protect_tests` | `.claude/hooks/protect_tests.py` | правку существующих тестов-приёмки, эталона, принятых проверок приёмки и самих замков |
| `model_router` | `.claude/hooks/model_router.py` | слабую модель на ревью, приёмке, 💰-задаче и высокой сложности (Claude, Gemini/Antigravity, OpenAI/Codex, DeepSeek) |
| `stop_red` | `.claude/hooks/stop_red.py` | завершение работы с красной проверкой или без отметки ревью |
| `session_context` | `.claude/hooks/session_context.py` | подгрузку журнала текущей задачи и `docs/lessons.md` при старте сессии |

## Как подключаются в разных харнессах

- **Claude Code:** читает `.claude/settings.json` автоматически — донастройка не нужна.
- **DeepSeek Harness (DSH):** плагин `method-locks-v2` в профиле DSH автоматически вызывает скрипты из `.claude/hooks/`, а также `scripts/mark_reviewed.py` и `scripts/dashboard.py working` (файл `.claude/settings.json` DSH не читает).
- **Antigravity, Codex, Cursor, Windsurf, Copilot:** если харнесс не запускает хуки из `.claude/hooks/` автоматически, надёжность обеспечивают универсальные скрипты `python scripts/validate.py`, локальный `pre-commit` (проверяет тесты, документы, защищённые файлы и отметку ревью) и серверный CI (`.github/workflows/validate.yml`).
- **Имя файла правил:** скрипты `check_docs.py` и `dashboard.py` понимают оба имени — `AGENTS.md` (по умолчанию) и `CLAUDE.md`.
