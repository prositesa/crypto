"""Linux namespace amendment and portable rejection/privacy boundaries."""

import ast
from pathlib import Path
from types import ModuleType
from typing import cast

import pytest

from trader_safebox.vault import memory, vault
from trader_safebox.vault.errors import InvalidNameError, SecretNotFoundError
from trader_safebox.vault.memory import InMemoryVault
from trader_safebox.vault.vault import (
    DEFAULT_NAMESPACE,
    ENTRY_NAME_PATTERN,
    validate_namespace,
    validate_prefix,
)


def test_linux_default_namespace_is_the_documented_trader() -> None:
    assert DEFAULT_NAMESPACE == "trader"
    instance = InMemoryVault()
    assert instance.namespace == "trader"
    assert instance.target_name("some_entry") == "trader/some_entry"


def test_own_entry_pattern_preserves_the_original_literal_contract() -> None:
    assert ENTRY_NAME_PATTERN == r"^[a-z][a-z0-9_]{1,40}$"


@pytest.mark.parametrize("bad", [None, False, 5, b"abc", ["abc"]])
def test_namespace_and_prefix_refuse_nontext_without_echo(bad: object) -> None:
    for validator in (validate_namespace, validate_prefix):
        with pytest.raises(InvalidNameError) as caught:
            validator(cast("str", bad))
        assert str(bad) not in str(caught.value)


def test_secret_looking_valid_name_is_redacted_in_missing_entry_error() -> None:
    public_name = "a" * 40
    with pytest.raises(SecretNotFoundError) as caught:
        InMemoryVault().fetch(public_name)
    assert str(caught.value) == "no entry named ***"
    assert public_name not in repr(caught.value)


@pytest.mark.parametrize("module", [vault, memory])
def test_portable_contract_has_no_io_environment_process_or_old_runtime_import(
    module: ModuleType,
) -> None:
    assert module.__file__ is not None
    source_path = Path(module.__file__)
    tree = ast.parse(source_path.read_bytes())
    roots: set[str] = set()
    forbidden = {"open", "print", "exec", "eval", "getenv", "write_text", "write_bytes"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            roots.add((node.module or "").split(".")[0])
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                assert node.func.id not in forbidden
            elif isinstance(node.func, ast.Attribute):
                assert node.func.attr not in forbidden
    assert roots <= {"re", "typing", "threading", "trader_safebox"}
