"""Hostile AST fixtures for the finite retained E17 owner, without importing it."""

import ast

import pytest

from tests.unit.config.test_static_rules import PACKAGE, native_history_contract_violations


def _original() -> str:
    return (PACKAGE.parent / "admin" / "native_configuration.py").read_text(encoding="utf-8")


def test_original_retained_history_matches_positive_contract() -> None:
    assert native_history_contract_violations(ast.parse(_original())) == []


@pytest.mark.parametrize(
    "added_import",
    [
        "import socket",
        "import sqlite3",
        "import subprocess",
        "import keyring",
        "from trader.sys import service",
        "from trader.admin import ctl",
        "from trader.risk import evaluate",
        "import asyncio as loop",
        "from asyncio import get_running_loop",
        "from trader.config.settings import Settings as S",
    ],
)
def test_new_import_or_alias_fails(added_import: str) -> None:
    assert native_history_contract_violations(ast.parse(_original() + "\n" + added_import))


@pytest.mark.parametrize(
    "suffix",
    [
        "if TYPE_CHECKING:\n    from trader.sys import service",
        "def late():\n    import socket",
        "def late():\n    from trader.risk.memory_store import _Root",
        "def task():\n    asyncio.create_task(work())",
        "loop = asyncio",
        "module = __import__('socket')",
    ],
)
def test_type_late_dynamic_and_scheduling_backedges_fail(suffix: str) -> None:
    assert native_history_contract_violations(ast.parse(_original() + "\n" + suffix))


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("except RuntimeError:", "except Exception:"),
        ("asyncio.get_running_loop()", "asyncio.new_event_loop()"),
        ('raise ConfigurationUnavailableError("CONFIGURATION_STARTUP_WORKER_REQUIRED")', "pass"),
        ("            pass\n        else:", "            return\n        else:"),
        ("if TYPE_CHECKING:", "if True:"),
        (
            "from trader.risk.memory_store import _Root",
            "from trader.risk.memory_store import _Root, MemoryRiskRepository",
        ),
    ],
)
def test_changed_worker_refusal_or_type_only_contract_fails(before: str, after: str) -> None:
    original = _original()
    assert original.count(before) == 1
    assert native_history_contract_violations(ast.parse(original.replace(before, after)))
