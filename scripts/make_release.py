"""Собрать архив шаблона проекта для Releases: _release/project-template.zip.

Запуск из корня репозитория: python scripts/make_release.py
Архив содержит папку project-template целиком (скрытые файлы тоже), без мусора pytest.
"""
import pathlib
import sys
import zipfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "project-template"
OUT = ROOT / "_release" / "project-template.zip"
SKIP = {"__pycache__", ".pytest_cache", ".tmp"}


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(SRC.rglob("*")):
            if any(part in SKIP for part in path.parts) or path.suffix == ".pyc":
                continue
            if path.is_file():
                archive.write(path, path.relative_to(SRC.parent))
    names = zipfile.ZipFile(OUT).namelist()
    print(f"файлов: {len(names)}, размер: {OUT.stat().st_size} байт")
    print("AGENTS.md в архиве:", any(name.endswith("AGENTS.md") for name in names))
    print("старый CLAUDE.md в архиве:", any(name.endswith("CLAUDE.md") for name in names))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
