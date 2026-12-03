# ruff: noqa: INP001
"""VERSION accepts the same Root DATA grammar, without granting a HOME or CLI.

Original native AccountHomes custody and durable claim tests remain separate.
These independent synthetic documents prove only closed routing DATA behavior.
"""

from __future__ import annotations

import hashlib

import pytest
from deploy.router import brain_account_homes as homes
from tests.unit.deploy import test_brain_current_status_root as old

_VERSION_GOLDEN = "b8c0073c65f99970b3de206a747a79843b00aad55717b01f9b3984e989445855"


def _version_row() -> dict[str, object]:
    row = old._row()
    row["purpose"] = "VERIFIED_VERSION"
    row["operation_id"] = old._operation(row)
    return row


def test_version_original_root_context_retains_exact16_and_original_launch() -> None:
    row = _version_row()
    raw = old._encoded(row)
    context = old._decode(raw)
    assert len(row) == 16
    assert old._operation(row) == _VERSION_GOLDEN
    assert type(context) is homes.AccountContext
    assert context.operation_id == _VERSION_GOLDEN
    assert context.raw == raw
    assert context.sha256 == hashlib.sha256(raw).hexdigest()
    assert dict(context.values) == row
    assert (context.mode, context.kind, context.model) == ("CALL", "STATUS", "")
    assert context.reference == "status/codex_cli.json"
    assert not hasattr(context, "home")
    assert "core_signin_session_id" not in context.values


@pytest.mark.parametrize(
    "purpose",
    ["VERSION", "VERIFIED_VERSION ", "verified_version", "POST_SIGNIN_STATUS", True, None, [], {}],
)
def test_version_root_refuses_other_purposes_with_recomputed_data_hash(purpose: object) -> None:
    row = _version_row()
    row["purpose"] = purpose
    row["operation_id"] = old._operation(row)
    with pytest.raises(homes.AccountError, match="FIELDS"):
        old._decode(old._encoded(row))


def test_root_version_refuses_original_startup_operation_id() -> None:
    row = old._row()
    row["purpose"] = "VERIFIED_VERSION"
    with pytest.raises(homes.AccountError, match="OPERATION"):
        old._decode(old._encoded(row))


@pytest.mark.parametrize(
    "field", ["source_event_id", "old_accepted_record_hash", "new_accepted_record_hash"]
)
def test_root_version_does_not_accept_history_as_new_context_fields(field: str) -> None:
    row = _version_row()
    row[field] = "f" * 64
    with pytest.raises(homes.AccountError, match="BINDING"):
        old._decode(old._encoded(row))


@pytest.mark.parametrize(
    ("argument", "value"), [("mode", "LOGIN"), ("kind", "PROBE"), ("model", "guessed")]
)
def test_version_cannot_be_promoted_to_another_root_launch(argument: str, value: str) -> None:
    with pytest.raises(homes.AccountError):
        old._decode(old._encoded(_version_row()), **{argument: value})


@pytest.mark.parametrize(
    ("field", "value"),
    [("issued_mono_ns", old._ISSUED - 1), ("observed_installation_sha256", "f" * 64)],
)
def test_version_raw_refresh_keeps_original_operation_and_changes_context_only(
    field: str, value: object
) -> None:
    row = _version_row()
    original = homes.decode_context
    baseline = old._decode(old._encoded(row))
    row[field] = value
    refreshed = old._decode(old._encoded(row))
    assert homes.decode_context is original
    assert baseline.operation_id == refreshed.operation_id == _VERSION_GOLDEN
    assert baseline.sha256 != refreshed.sha256
    assert baseline.reference == refreshed.reference == "status/codex_cli.json"
