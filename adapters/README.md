# Адаптеры харнессов

Ядро фабрики (`global/` и `project-template/`) не привязано к конкретному ИИ-агенту. Этот каталог — единственное место, где описаны настройки конкретных харнессов (оболочек запуска агентов).

## Таблица моделей по ролям

В ядре фабрики используются только два уровня: **сильная модель** (проверка плана и тестов до кода, ревью, слепая приёмка, 💰-код, высокая сложность) и **быстрая модель** (обычный код через `implementer` по готовому плану).

| Харнесс | Сильная модель | Быстрая модель | Адаптер |
|---|---|---|---|
| **Antigravity** (IDE / `agy` CLI) | `pro` (Gemini Pro / Neon) | `flash` (Gemini Flash) | [antigravity.md](antigravity.md) |
| **Claude Code** | `opus` / `fable` | `sonnet` (низкая сложность — `haiku`) | [claude-code.md](claude-code.md) |
| **Codex (OpenAI)** | `o3` / `gpt-5-pro` / `gpt-5` (high) | `gpt-5-mini` / `o4-mini` | [codex.md](codex.md) |
| **DeepSeek Harness (DSH)** | `deepseek-v4-pro` | `deepseek-flash` | [dsh/README.md](dsh/README.md) |
| **Cursor / Windsurf / Copilot** | Сильная reasoning-модель IDE | Быстрая модель IDE | [cursor-copilot.md](cursor-copilot.md) |

## Как работает замок выбора модели (`model_router.py`)

Замок [model_router.py](../project-template/.claude/hooks/model_router.py) автоматически распознаёт модели всех харнессов из таблицы выше (Claude, Gemini/Antigravity, OpenAI/Codex, DeepSeek). Если ваш харнесс не запускает хуки PreToolUse автоматически, те же правила агент соблюдает по `global/AGENTS.md` и `global/skills/ticket/SKILL.md`, а `pre-commit` и GitHub Actions (CI) всё равно проверяют тесты, документы, защищённые файлы и отметку ревью.
