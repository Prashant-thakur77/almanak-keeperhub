"""What the package imports is what it declares: a fresh install has nothing else to lean on."""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from pathlib import Path

import pytest
from click.testing import CliRunner

from almanak_keeperhub import cli

ROOT = Path(__file__).parents[2]


def _names(requirements: list[str]) -> set[str]:
    return {re.split(r"[\s<>=!~;\[]", r, maxsplit=1)[0].replace("-", "_") for r in requirements}


def _imported() -> set[str]:
    found: set[str] = set()
    for path in (ROOT / "almanak_keeperhub").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                found |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                found.add(node.module.split(".")[0])
    return found - set(sys.stdlib_module_names) - {"almanak_keeperhub"}


def test_every_third_party_import_is_declared() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert _imported() == _names(project["dependencies"]) | _names(project["optional-dependencies"]["mcp"])


def test_almanak_3_is_excluded_until_it_is_supported() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    almanak = next(r for r in project["dependencies"] if r.startswith("almanak"))
    assert "<3" in almanak


def test_mcp_without_the_extra_names_the_fix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in [m for m in sys.modules if m == "mcp" or m.startswith("mcp.")]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setitem(sys.modules, "mcp", None)  # import mcp now fails as if it were not installed
    monkeypatch.setenv("KEEPERHUB_WALLET_ADDRESS", "0x" + "e7" * 20)
    result = CliRunner().invoke(cli.main, ["mcp", "-d", str(tmp_path)])
    assert result.exit_code == 1
    assert "pip install 'almanak-keeperhub[mcp]'" in result.output
