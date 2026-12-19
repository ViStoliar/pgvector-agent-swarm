"""Guards for publishing: no personal paths, no dead README links, license files present."""

import re
from pathlib import Path

ROOT = Path(__file__).parents[1]
SKIP_DIRS = {".git", ".venv", ".mypy_cache", ".ruff_cache", ".pytest_cache", "__pycache__", "dist"}
TEXT_SUFFIXES = {".py", ".md", ".toml", ".yml", ".yaml", ".sql", ".html", ".json", ".jsonl"}
TEXT_NAMES = {"Makefile", "Dockerfile", ".env.example", ".gitignore", ".dockerignore"}


def text_files() -> list[Path]:
    return [
        p
        for p in ROOT.rglob("*")
        if p.is_file()
        and not SKIP_DIRS & set(p.relative_to(ROOT).parts)
        and (p.suffix in TEXT_SUFFIXES or p.name in TEXT_NAMES)
    ]


def test_no_personal_absolute_paths() -> None:
    marker = "/" + "Users" + "/"
    offenders = [p for p in text_files() if marker in p.read_text(encoding="utf-8")]
    assert offenders == []


def test_readme_local_links_resolve() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)\s]+)\)", readme)
    local = [link.split("#")[0] for link in links if not link.startswith(("http", "mailto:", "#"))]
    missing = [link for link in local if link and not (ROOT / link).exists()]
    assert missing == []


def test_license_files_are_present() -> None:
    for name in (
        "LICENSE",
        "THIRD_PARTY_NOTICES.md",
        "data/pgvector/LICENSE",
        "data/pgvector/SOURCE.md",
    ):
        assert (ROOT / name).is_file(), name


def test_env_example_contains_no_secrets() -> None:
    values = [
        line.split("=", 1)[1]
        for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.startswith("#")
    ]
    assert not [v for v in values if re.search(r"[A-Za-z0-9]{32,}", v)]  # no token-like values
