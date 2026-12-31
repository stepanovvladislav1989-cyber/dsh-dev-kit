# Адаптер: DeepSeek Harness (DSH)

Всё специфичное для DeepSeek Harness вынесено сюда, чтобы ядро фабрики оставалось универсальным.

## Установка глобальной части

Скопируйте из `global/` в `C:\Users\<ИМЯ>\.dsh\`:
- `global/AGENTS.md` → `~/.dsh/AGENTS.md`
- `global/skills/` → `~/.dsh/skills/`
- `global/agents/` → `~/.dsh/agents/`
- `global/hooks/guard.py` → `~/.dsh/hooks/guard.py`
- (опционально для учёта расходов) `adapters/dsh/spend.py` → `~/.dsh/bin/spend.py` и `adapters/dsh/spend-SKILL.md` → `~/.dsh/skills/spend/SKILL.md`.

## Модели

| Роль фабрики | Имя модели в DSH | Примечание |
|---|---|---|
| Сильная модель (`reviewer`, `acceptor`, 💰-код, высокая сложность) | `deepseek-v4-pro` | Передаётся явно (`model: deepseek-v4-pro`), иначе DSH запускает субагента на Flash |
| Быстрая модель (`implementer` для обычных задач) | `deepseek-flash` | `provider: deepseek-account, model: deepseek-flash` |

## Замки, плагины, приватность и расходы

- **Замки:** включает плагин `method-locks-v2` в профиле `C:\Users\<ИМЯ>\.dsh\profiles\desktop\cordis.patch.yml`. Он вызывает глобальный `~/.dsh/hooks/guard.py`, проектные `.claude/hooks/*.py`, а также `scripts/mark_reviewed.py` (по завершению `reviewer`) и `scripts/dashboard.py working`. Файл `.claude/settings.json` DSH не читает.
- **Песочница и GitHub:** тесты, которым нужна временная папка вне проекта, в песочнице DSH запускайте вне песочницы; отправка на GitHub — через `python "$HOME/.dsh/bin/git_auth.py" push`.
- **Рекомендуемые плагины DSH (лимит: не более 5 плагинов, замер цены в токенах):** [plugins.md](plugins.md).
- **Отключение телеметрии DSH (`cordis.patch.yml` и переменные окружения):** [privacy.md](privacy.md).
- **Учёт расходов (`dsh-cost-meter`):** команда `python ~/.dsh/bin/spend.py` (ориентир: до `$0,25` обычная задача, до `$0,60` 💰/высокая), подробнее — [spend-SKILL.md](spend-SKILL.md).
