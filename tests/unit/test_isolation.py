"""The showcase must not import anything from the private project."""

from __future__ import annotations

import ast
from pathlib import Path

SHOWCASE = Path(__file__).resolve().parents[2]
PRIVATE_ROOTS = {"prop_engine", "ml_pipeline", "db", "scripts"}


def _import_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_no_private_imports() -> None:
    files = [p for p in SHOWCASE.rglob("*.py") if "node_modules" not in p.parts]
    assert files, "no python files found"
    bad = {
        str(p.relative_to(SHOWCASE)): r & PRIVATE_ROOTS
        for p in files
        if (r := _import_roots(p)) & PRIVATE_ROOTS
    }
    assert not bad, f"private imports: {bad}"


def test_package_imports() -> None:
    import pitchedge

    assert pitchedge.__version__


def test_showcase_has_its_own_gitignore() -> None:
    """The folder is exported alone; its ignore rules can't live in the private repo's root file."""
    lines = set((SHOWCASE / ".gitignore").read_text().split())
    assert {".env", ".artifacts/", "node_modules/", "dist/", "__pycache__/"} <= lines
