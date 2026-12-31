"""
Хук PreToolUse на запуск субагента: следит, чтобы уровень модели соответствовал задаче.

Универсален для всех основных харнессов: Claude Code, Antigravity (Gemini), OpenAI/Codex, DeepSeek Harness.
Таблица назначений — в скилле ticket («Выбор модели»), принцип — в глобальных правилах AGENTS.md.
Замок читает поля текущей задачи («в работе», иначе «пауза»):
  **Вид:** 💰 … (или слово «деньги») — деньги и правила;
  **Сложность:** низкая | обычная | высокая.
Поле не заполнено (осталось из шаблона с «|») — считается строгий вариант: 💰 и высокая.
Несколько задач «в работе» — берётся самая строгая.

Запрещает:
  - ревьюера (reviewer) и приёмщика (acceptor) на любой модели, кроме сильной;
  - в харнессах, где пустой model означает слабую модель (например, harness == deepseek), — запуск
    reviewer, acceptor и строгих задач без явного указания сильной модели;
  - исполнителя (implementer) в 💰-задаче или задаче высокой сложности (такой код пишет основной агент
    на сильной модели);
  - исполнителя на Haiku, если сложность не «низкая»;
  - в 💰-задаче или задаче высокой сложности — любого другого агента, правящего файлы, на слабой модели.
Повышать модель можно всегда. Агенты только для поиска (Explore, research и др.) не ограничиваются.
Сбой самого замка — вопрос пользователю, а не молчаливый пропуск.
"""
import json
import re
import sys
from pathlib import Path

sys.stdin.reconfigure(encoding="utf-8")  # Windows по умолчанию читает cp1251
sys.stderr.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import work_state  # noqa: E402

# Слабые/быстрые модели (по границе слова/разделителя, чтобы «mini» не срабатывал внутри «gemini»)
WEAK_RE = re.compile(r"(?:^|[\s._/-])(sonnet|haiku|flash|mini|nano|lite)(?:$|[\s._/-])")
# Строгий список сильных моделей после снятия префикса провайдера (Claude, DeepSeek, Gemini/Antigravity, OpenAI/Codex)
STRONG_RE = re.compile(
    r"^(?:"
    r"(?:claude-)?opus(?:-[\d.]+)*|"
    r"(?:claude-)?fable(?:-[\d.]+)*|"
    r"deepseek-v4-pro|"
    r"pro|"
    r"gemini-(?:(?:\d+(?:\.\d+)*)-)?pro|"
    r"(?:gemini[-\s]+(?:\d+(?:\.\d+)*[-\s]+)?)?(?:neon|carbon)(?:\s*\((?:medium|high|xhigh)\))?|"
    r"o[13](?:-pro)?|"
    r"gpt-5(?:-pro|-codex|-high|\s*\(high\))?"
    r")$"
)

SEARCH_AGENTS = ("explore", "plan", "research", "claude-code-guide", "statusline-setup")  # не правят файлы
KIND_RE = re.compile(r"\*\*Вид:\*\*\s*([^·\n]+)")
LEVEL_RE = re.compile(r"\*\*Сложность:\*\*\s*([^·\n]+)")


def field(regex, text):
    """Значение поля в нижнем регистре; '' — поля нет; None — не заполнено (варианты через «|»)."""
    m = regex.search(text)
    if not m:
        return ""
    value = m.group(1).strip().lower()
    return None if "|" in value else value


def active_ticket():
    """(имя, 💰 ли задача, сложность) у задачи «в работе», иначе на «паузе»; None — такой нет.
    Несколько задач «в работе» — имена через запятую, 💰 и сложность — по самой строгой."""
    found = [describe(f, text) for f, text, _ in work_state.active_tickets()]
    if not found:
        return None
    order = ("низкая", "обычная", "высокая")
    return (", ".join(n for n, _, _ in found), any(m for _, m, _ in found),
            max((lv for _, _, lv in found), key=order.index))


def describe(f, text):
    kind = field(KIND_RE, text)
    level = field(LEVEL_RE, text)
    # Отсутствующее или незаполненное поле трактуется строго (💰 и высокая), чтобы защита не отключалась молча
    money = (not kind) or "💰" in kind or "деньг" in kind
    if (not level) or level.startswith("высок"):
        level = "высокая"
    elif level.startswith("низк"):
        level = "низкая"
    else:
        level = "обычная"
    return f.stem, money, level


def deny(reason):
    print(f"ЗАПРЕЩЕНО замком выбора модели: {reason}. "
          "Таблица назначений — «Выбор модели» в скилле ticket; общий принцип — в глобальных правилах AGENTS.md.",
          file=sys.stderr)
    sys.exit(2)


def normalize_model(model):
    model = (model or "").strip().lower()
    if "/" in model:
        model = model.rsplit("/", 1)[-1].strip()
    return model


def is_weak(model):
    return bool(WEAK_RE.search(normalize_model(model)))


def is_strong(model):
    norm = normalize_model(model)
    if not norm or is_weak(norm):
        return False
    return bool(STRONG_RE.match(norm))


def check(inp):
    agent = (inp.get("subagent_type") or "").strip().lower()
    model = (inp.get("model") or "").strip().lower()
    # В DeepSeek Harness пустой model означает Flash (слабую модель); в Claude Code / Antigravity
    # пустой model наследует модель основной сессии.
    harness = (inp.get("harness") or "").strip().lower()
    no_model_is_weak = harness == "deepseek"

    if agent in ("reviewer", "acceptor"):
        if model and not is_strong(model):
            deny(f"{agent} на модели {model}. Ревью и приёмка — только сильная модель "
                 "(Opus, Fable, Pro, o3, GPT-5, DeepSeek-V4-Pro): не передавай слабую")
        if not model and no_model_is_weak:
            deny(f"{agent} без указания model: в этом харнессе по умолчанию идёт слабая модель. "
                 "Передай сильную модель явно")

    if agent != "reviewer" and agent != "acceptor" and agent not in SEARCH_AGENTS:
        ticket = active_ticket()
        if ticket:
            name, money, level = ticket
            strict = money or level == "высокая"
            why = "💰-задача" if money else "высокая сложность"
            if agent == "implementer" and strict:
                deny(f"{name}: {why} — код пишет основной агент на сильной модели, не implementer")
            if agent == "implementer" and "haiku" in model and level != "низкая":
                deny(f"{name}: Haiku только для низкой сложности, здесь «{level}». Используй более сильную модель")
            if agent != "implementer" and strict and ((model and not is_strong(model)) or (not model and no_model_is_weak)):
                deny(f"{name}: {why} — агент {agent or 'general-purpose'} на {model or 'слабой модели по умолчанию'} "
                     "может писать код; такой код пишет основной агент на сильной модели")
    return agent, model


def ask(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                             "permissionDecisionReason": reason}}, ensure_ascii=False))
    sys.exit(0)


def main():
    data = json.load(sys.stdin)
    try:
        agent, model = check(data.get("tool_input", {}) or {})
    except SystemExit:
        raise
    except Exception as error:  # сбой замка не должен молча пропускать запуск
        ask(f"Замок выбора модели не смог проверить запуск ({type(error).__name__}: {error}). "
            "Разрешите, только если модель подходит задаче.")
    show_on_dashboard(agent, model)
    sys.exit(0)


def show_on_dashboard(agent, model):
    try:
        import dashboard
        dashboard.subagent_started(agent, model)
    except Exception:
        pass


if __name__ == "__main__":
    main()
