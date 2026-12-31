# Адаптер: Claude Code

## Подключение глобальной части

1. Скопируйте из `global/` в `C:\Users\<ИМЯ>\.claude\` (или `~/.claude/` на macOS/Linux):
   - `global/AGENTS.md` → `~/.claude/CLAUDE.md` (если файл уже есть — допишите в конец);
   - `global/skills/` → `~/.claude/skills/`;
   - `global/agents/` → `~/.claude/agents/`;
   - `global/hooks/guard.py` → `~/.claude/hooks/guard.py`.
2. Подключите глобальный замок `guard.py`: возьмите образец [claude-code-settings.global.json](claude-code-settings.global.json), замените путь на свой и добавьте блок `hooks` в `~/.claude/settings.json`.

## Проектная часть

В каждом проекте из `project-template/` уже лежит `.claude/settings.json` — он автоматически включает все проектные замки (`protect_tests`, `model_router`, `stop_red`, `session_context`, `mark_reviewed`, `dashboard`). Если Claude Code читает `CLAUDE.md` вместо `AGENTS.md`, сделайте ссылку в `CLAUDE.md` проекта на `AGENTS.md` (или переименуйте — скрипты `check_docs.py` и `dashboard.py` понимают оба имени).

## Модели

| Роль фабрики | Модель Claude Code |
|---|---|
| Сильная модель (`reviewer`, `acceptor`, 💰-код, высокая сложность) | `opus` (или `fable`) |
| Быстрая модель (`implementer` — обычная сложность) | `sonnet` |
| Быстрая модель (`implementer` — низкая сложность, 1–2 файла без логики) | `haiku` |

Вызов скиллов работает как через `/имя-скилла` (например, `/ticket`, `/review`), так и обычными фразами-триггерами из [SKILLS.md](../SKILLS.md).
