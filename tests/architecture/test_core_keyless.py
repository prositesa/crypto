"""SI9 single key custody (P6R-08): Core holds no exchange key, vault or signing path.

The exchange keys live only in the SafeBox (trader-sbox). The Core vault package
``src/trader/admin/vault`` was retired together with the ``trader-vault`` wrapper and the ctl
``key`` and ``secret`` commands. This static test fails while that package exists or while any
module under ``src/`` imports it, by an absolute, relative or literal dynamic import (the SI9
mutant "core still imports trader.admin.vault after SI9").
"""

import ast

import pytest

from tests.architecture.rules.imports import collect_imports
from tests.architecture.rules.sources import SRC_ROOT, label_of, parse_source, python_files

RETIRED_VAULT = "trader.admin.vault"
RETIRED_VAULT_PATH = SRC_ROOT / "trader" / "admin" / "vault"


def _names_retired_vault(module: str) -> bool:
    return module == RETIRED_VAULT or module.startswith(f"{RETIRED_VAULT}.")


def _package_of(label: str) -> list[str]:
    """The dotted package of a ``src/...`` label (an ``__init__`` is its own package)."""
    parts = label.removeprefix("src/").removesuffix(".py").split("/")
    return parts[:-1]


def _relative_targets(tree: ast.Module, label: str) -> list[tuple[str, int]]:
    """``from . import x`` and ``from ..y import z`` resolved against the label's package."""
    package = _package_of(label)
    found: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level > 0:
            base = package[: len(package) - (node.level - 1)] if node.level > 1 else package
            prefix = ".".join([*base, *([node.module] if node.module else [])])
            found.append((prefix, node.lineno))
            found.extend((f"{prefix}.{alias.name}", node.lineno) for alias in node.names)
    return found


def retired_vault_imports(source: str | bytes, label: str) -> list[str]:
    """Every import of the retired Core vault in one module, as ``label:line module``."""
    tree = parse_source(source, label)
    imports, _ = collect_imports(tree)
    targets = [(ref.module, ref.line) for ref in imports] + _relative_targets(tree, label)
    return sorted(
        {f"{label}:{line} {module}" for module, line in targets if _names_retired_vault(module)}
    )


def test_the_core_vault_package_does_not_exist() -> None:
    assert not RETIRED_VAULT_PATH.exists(), "SI9: Core holds no vault (P6R-08)"


def test_no_source_module_imports_the_core_vault() -> None:
    paths = python_files("src")
    assert paths
    findings = [
        finding
        for path in paths
        for finding in retired_vault_imports(path.read_bytes(), label_of(path))
    ]
    assert findings == [], "\n".join(findings)


@pytest.mark.parametrize(
    ("label", "source"),
    [
        ("src/trader/sys/service/app.py", "import trader.admin.vault\n"),
        (
            "src/trader/sys/service/app.py",
            "from trader.admin.vault.production import production_vault\n",
        ),
        ("src/trader/sys/service/app.py", "from trader.admin import vault\n"),
        (
            "src/trader/sys/service/selfcheck.py",
            "def main():\n    from trader.admin.vault import process_guard\n",
        ),
        (
            "src/trader/admin/ctl/entry.py",
            "import importlib\nimportlib.import_module('trader.admin.vault.production')\n",
        ),
        ("src/trader/admin/ctl/entry.py", "from ..vault import commands\n"),
        ("src/trader/admin/ctl/entry.py", "from .. import vault\n"),
        ("src/trader/admin/native_configuration.py", "from .vault.production import x\n"),
        (
            "src/trader/sys/service/app.py",
            (
                "from typing import TYPE_CHECKING\n"
                "if TYPE_CHECKING:\n    from trader.admin.vault.production import ProductionVault\n"
            ),
        ),
    ],
)
def test_the_scan_finds_every_form_of_a_core_vault_import(label: str, source: str) -> None:
    assert retired_vault_imports(source, label), source


@pytest.mark.parametrize(
    "source",
    [
        "import trader.admin.ctl\n",
        "from trader.admin import ctl\n",
        "import trader_safebox.vault\n",
        "from trader.admin.vaults import other\n",
        "VAULT = 'trader.admin.vault'\n",
    ],
)
def test_the_scan_does_not_flag_a_neighbour_or_a_plain_string(source: str) -> None:
    assert retired_vault_imports(source, "src/trader/admin/ctl/entry.py") == []
