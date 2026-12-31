# Адаптер: Antigravity (IDE и `agy` CLI)

## Подключение глобальной части

1. Скопируйте содержимое `global/` в папку пользовательского плагина Antigravity (например, `~/.gemini/config/plugins/dsh-dev-kit/`):
   - `global/AGENTS.md` → `rules/AGENTS.md`
   - `global/skills/` → `skills/`
   - `global/agents/` → `agents/`
2. Включите плагин в **Plugins Manager** Antigravity.

## Модели

| Роль фабрики | Значение `Model` при вызове субагента |
|---|---|
| Сильная модель (`reviewer`, `acceptor`, 💰-код, высокая сложность) | `pro` |
| Быстрая модель (`implementer` для обычных задач) | `flash` |

## Замки и проверки

- Глобальный замок безопасности (`global/hooks/guard.py`) подключается как хук `PreToolUse` (если поддерживается профилем плагина).
- Проектные проверки (`scripts/validate.py`, `pre-commit`, GitHub Actions) работают одинаково во всех проектах без донастройки.
- Расходы: Antigravity не ведёт локальный `ledger.json`, поэтому в отчёте задачи не указывайте выдуманную сумму (пишите «расход не измеряется журналом» или опускайте строку стоимости).

## Автономный запуск через `agy` CLI

Готовый запускатор с защитой от зависаний и автоперезапуском лежит в [runners/README.md](../runners/README.md) (`fab ticket Т-003`, `fab review`, `fab validate`, `fab release`).
