"""Phase 10: documentation links resolve, licence and version are consistent."""

from __future__ import annotations

import re
from pathlib import Path

import demandsense

ROOT = Path(__file__).resolve().parents[2]
DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md")), ROOT / "data" / "sample" / "README.md"]
LINK = re.compile(r"\]\(([^)\s]+)\)")


def test_relative_links_in_docs_point_to_real_files():
    missing = []
    for doc in DOCS:
        for target in LINK.findall(doc.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "#", "mailto:")):
                continue
            path = (doc.parent / target.split("#")[0]).resolve()
            if "docs/screenshots/" in path.as_posix():
                continue  # images are added from the running app; see docs/screenshots/README.md
            if not path.exists():
                missing.append(f"{doc.relative_to(ROOT)} -> {target}")
    assert not missing, missing


def test_licence_and_version():
    licence = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert licence.startswith("MIT License") and "Copyright (c) 2026" in licence
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{demandsense.__version__}"' in pyproject
    assert f"## {demandsense.__version__}" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_readme_mentions_every_page():
    from ui.pages_registry import PAGES

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for page in PAGES:
        assert f"**{page.title}**" in readme, page.title
