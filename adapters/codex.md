# Адаптер: OpenAI Codex

## Подключение глобальной части

1. Скопируйте `global/AGENTS.md` в `~/.codex/AGENTS.md` (глобальные инструкции Codex).
2. Скопируйте папку `global/skills/` в `~/.codex/skills/` (или в `.agents/skills/` конкретного проекта).
3. Роли субагентов `global/agents/*.md` подключите в конфигурации агентов Codex (или ссылайтесь на них из скиллов).

## Модели

| Роль фабрики | Модель Codex |
|---|---|
| Сильная модель (`reviewer`, `acceptor`, 💰-код, высокая сложность) | `o3`, `gpt-5-pro` или `gpt-5` (high reasoning) |
| Быстрая модель (`implementer` для обычных задач) | `gpt-5-mini`, `o4-mini` или `codex-mini` |

## Проверки и защита

- Внутри каждого проекта Codex автоматически читает `AGENTS.md`.
- Защиту от поломок, пропуска тестов и несанкционированной правки эталона гарантируют `python scripts/validate.py`, `pre-commit` и GitHub Actions (`.github/workflows/validate.yml`).
- Для передачи контекста между Codex и другим харнессом используйте скилл `handoff`.
