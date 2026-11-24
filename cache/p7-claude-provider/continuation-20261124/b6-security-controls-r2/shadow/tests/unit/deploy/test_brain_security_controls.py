# ruff: noqa: INP001
"""Causal B6 security observers; ordinary Linux controls, not native composed acceptance."""

import os
import sys

import pytest
from tests.unit.deploy import brain_security_controls as controls

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux proc OPEN controls")


def test_self_proc_open_grants_never_trigger_a_content_read() -> None:
    """Real kernel positive control: OPEN can succeed, and the observer still reads zero bytes."""
    result = controls.proc_open_attempts(os.getpid())
    assert all(row["opened"] is True for row in result["attempts"])
    assert all(row["errno"] is None for row in result["attempts"])
    assert all(row["bytes_read"] == 0 for row in result["attempts"])
    with pytest.raises(AssertionError):
        controls.require_proc_denial(result)


def test_poison_name_table_covers_fixed_names_and_prefix_suffix_rules() -> None:
    names = controls.poison_names()
    assert len(names) == 34
    assert "GH_TOKEN" in names
    assert "ANTHROPIC_P7_B6_CANARY" in names
    assert "P7_B6_CANARY_API_KEY" in names
    assert "TRADER_VAULT_KEYP7_B6_CANARY" in names
    assert "http_proxy" in names
