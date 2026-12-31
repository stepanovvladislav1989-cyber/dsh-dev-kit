"""Тесты целостности самой фабрики: скиллы, ссылки, универсальность ядра и отсутствие личных путей."""
import re
from pathlib import Path
from urllib.parse import unquote

KIT = Path(__file__).resolve().parents[1]
EXPECTED_SKILLS = [
    "new-project", "design", "slice", "ticket", "release", "handoff", "retro", "explain",
    "tdd", "debug", "review", "validate",
]
EXPECTED_AGENTS = ["implementer", "reviewer", "acceptor"]
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
FENCE_RE = re.compile(r"```.*?```", re.S)


def test_vse_12_skillov_i_3_subagenta_na_meste():
    skills_dir = KIT / "global" / "skills"
    found_skills = sorted(p.parent.name for p in skills_dir.glob("*/SKILL.md"))
    assert found_skills == sorted(EXPECTED_SKILLS)

    skills_index = (KIT / "SKILLS.md").read_text(encoding="utf-8")
    for name in EXPECTED_SKILLS:
        text = (skills_dir / name / "SKILL.md").read_text(encoding="utf-8")
        assert re.search(rf"^name:\s*{re.escape(name)}\s*$", text, re.M), f"{name}: нет frontmatter name"
        assert re.search(r"^description:\s*\S+", text, re.M), f"{name}: нет frontmatter description"
        assert f"[{name}](" in skills_index, f"{name} не указан в SKILLS.md"

    agents_dir = KIT / "global" / "agents"
    found_agents = sorted(p.stem for p in agents_dir.glob("*.md"))
    assert found_agents == sorted(EXPECTED_AGENTS)


def test_yadro_universalno_bez_privyazki_k_odnomu_harnessu():
    forbidden = (
        "~/.dsh",
        "deepseek-v4-pro",
        "deepseek-flash",
        "deepseek-account",
        "cordis.patch",
        "method-locks-v2",
        "git_auth.py",
        "dsh-cost-meter",
        "dsh-plugin-trim",
    )
    for path in sorted((KIT / "global").rglob("*")):
        if not path.is_file() or path.suffix not in {".md", ".py", ".json"}:
            continue
        text = path.read_text(encoding="utf-8").lower()
        for token in forbidden:
            assert token not in text, f"{path.relative_to(KIT)} содержит привязку к DSH: {token}"


def test_net_bityh_ssylok_v_dokumentacii_fabriki():
    docs = [
        KIT / "README.md",
        KIT / "SKILLS.md",
        KIT / "ШПАРГАЛКА.md",
        KIT / "СПРАВОЧНИК.md",
        KIT / "УСТАНОВКА.md",
        KIT / "runners" / "README.md",
        *sorted((KIT / "adapters").rglob("*.md")),
        *sorted((KIT / "global").rglob("*.md")),
        *sorted((KIT / "project-template").rglob("*.md")),
    ]
    broken = []
    for doc in docs:
        body = FENCE_RE.sub("", doc.read_text(encoding="utf-8"))
        for raw in LINK_RE.findall(body):
            if raw.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target = unquote(raw.split("#", 1)[0])
            if not target:
                continue
            resolved = (doc.parent / target).resolve()
            if not resolved.exists():
                broken.append(f"{doc.relative_to(KIT)} -> {raw}")
    assert not broken, "Битые ссылки:\n" + "\n".join(broken)


def test_net_absolyutnyh_lichnyh_putey_v_repozitorii():
    user_path_re = re.compile(
        r"(?:[A-Za-z]:[\\/]+Users[\\/]+|/(?:home|Users)/)(?!ИМЯ\b|<ИМЯ>\b|\$env|<user>|user\b)[A-Za-z0-9._-]+",
        re.I,
    )
    leaks = []
    skip_dirs = {".git", "__pycache__", ".pytest_cache", "_release", "logs"}
    exts = {".md", ".py", ".json", ".txt", ".yml", ".yaml", ".ps1", ".sh", ".toml", ".ini"}
    for path in sorted(KIT.rglob("*")):
        if any(part in skip_dirs for part in path.parts) or not path.is_file() or path.suffix not in exts:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for m in user_path_re.findall(text):
            leaks.append(f"{path.relative_to(KIT)}: {m}")
    assert not leaks, "Найдены абсолютные пути с именем пользователя:\n" + "\n".join(leaks)
