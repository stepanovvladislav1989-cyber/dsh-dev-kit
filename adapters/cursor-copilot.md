# Адаптер: Cursor, Windsurf, GitHub Copilot

## Подключение

- **Правила проекта:** в каждом проекте уже лежит `AGENTS.md` — его напрямую читают Cursor, Windsurf и GitHub Copilot. При необходимости подключите `global/AGENTS.md` как глобальные User Rules (в Cursor: Settings → Rules; в Copilot: `~/.copilot/copilot-instructions.md`).
- **Скиллы:** скопируйте `global/skills/` в `.agents/skills/` или каталог скиллов вашей IDE (в Copilot: `.github/skills/`, в Cursor: `.cursor/skills/`).
- **Субагенты (`reviewer`, `implementer`, `acceptor`):** если IDE поддерживает независимые окна/субагенты — передавайте им соответствующий файл из `global/agents/`. Если субагентов нет — открывайте для `reviewer` и `acceptor` **отдельный чистый чат** на сильной модели и передавайте только `exports/review.diff` и файл задачи (или номер релиза и ТР для приёмки).

## Модели и проверки

- **Сильная модель** (в окне ревью, приёмки, планирования и 💰-кода): лучшая reasoning-модель, доступная в вашей IDE.
- **Быстрая модель** (для обычного кода по плану): быстрая экономичная модель вашей IDE.
- **Защита без хуков:** `python scripts/validate.py`, `pre-commit` (включая проверку отметки ревью) и GitHub Actions работают без привязки к IDE. После ручного ревью в отдельном чате отметку можно записать командой `python scripts/mark_reviewed.py --user-approved` (после подтверждения пользователем) либо передав в `stdin` JSON события хука (`{"hook_event_name": "SubagentStop", "agent_type": "reviewer", "last_assistant_message": "ИТОГО: замечаний 0 (критично 0, важно 0, мелочь 0)"}`).
