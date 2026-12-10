"""The written parts of the repo: present, linked correctly, and free of things that must not be public."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = [
    "README.md",
    "LICENSE",
    "docs/architecture.md",
    "docs/data-pipeline.md",
    "docs/features-and-leakage.md",
    "docs/evaluation.md",
    "docs/results.md",
    "research/README.md",
    "notebooks/walkthrough.ipynb",
    ".github/workflows/ci.yml",
]
LINK = re.compile(r"\]\((?!https?://|#|mailto:)([^)\s#]+)")


def _markdown() -> list[Path]:
    return [ROOT / "README.md", ROOT / "research/README.md", *sorted((ROOT / "docs").rglob("*.md"))]


@pytest.mark.parametrize("name", DOCS)
def test_written_part_exists(name: str) -> None:
    assert (ROOT / name).is_file(), name


def test_three_to_five_decision_records() -> None:
    assert 3 <= len(list((ROOT / "docs/decisions").glob("*.md"))) <= 5


def test_every_relative_link_resolves() -> None:
    broken = [
        f"{md.relative_to(ROOT)} -> {target}"
        for md in _markdown()
        for target in LINK.findall(md.read_text(encoding="utf-8"))
        if not (md.parent / target).exists()
    ]
    assert broken == []


def test_readme_has_diagram_badge_screenshot_and_disclaimer() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "```mermaid" in text
    assert "actions/workflows/ci.yml/badge.svg" in text
    assert "docs/images/" in text
    assert "1800-6-668-668" in text
    assert "not betting advice" in text


def test_licence_is_mit() -> None:
    assert (ROOT / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")


def test_local_bookmaker_is_never_named() -> None:
    texts = [p.read_text(encoding="utf-8") for p in _markdown()]
    texts.append((ROOT / "notebooks/walkthrough.ipynb").read_text(encoding="utf-8"))
    assert not any(re.search(r"pools", t, re.IGNORECASE) for t in texts)


def test_notebook_is_saved_without_outputs() -> None:
    nb = json.loads((ROOT / "notebooks/walkthrough.ipynb").read_text(encoding="utf-8"))
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert code
    assert all(c["outputs"] == [] and c["execution_count"] is None for c in code)


def test_ci_pins_every_action_and_uses_postgres_16() -> None:
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    uses = re.findall(r"uses:\s*(\S+)", text)
    assert uses
    assert all(re.search(r"@v\d+\.\d+\.\d+$", u) for u in uses), uses
    assert "postgres:16" in text
