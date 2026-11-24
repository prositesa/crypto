# ruff: noqa: INP001
"""Independent Root DATA grammar, not native UID/mount/claim/CLI acceptance.

Every context below is caller-authored DATA. The accepted document grants no
HOME, readiness or operation; actual AccountHomes custody remains required.
"""

from __future__ import annotations

import hashlib
import json

import pytest
from deploy.router import brain_account_homes as homes

_PROVIDER = "codex_cli"
_ACCOUNT = "acc_" + "0" * 26
_BOOT = "12345678-1234-1234-1234-123456789abc"
_GOLDEN = "2541263bc94587abe03b9b82d83321f693cd2028003039e5ecf880ae2f7ee1fb"
_ISSUED = 1_000_000_000


def _encoded(row: dict[str, object]) -> bytes:
    return (
        json.dumps(row, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("ascii")


def _row() -> dict[str, object]:
    return {
        "format": "brain.account-current-status-context.v1",
        "purpose": "STARTUP",
        "provider_id": _PROVIDER,
        "runner_uid": 1133,
        "account_id": _ACCOUNT,
        "account_add_record_hash": "a" * 64,
        "activation_record_hash": "b" * 64,
        "context_generation": 1,
        "start_nonce": "c" * 32,
        "boot_id": _BOOT,
        "time_namespace": "kernel-global",
        "issued_mono_ns": _ISSUED,
        "expires_mono_ns": _ISSUED + 12_000_000_000,
        "stable_installation_sha256": "d" * 64,
        "observed_installation_sha256": "e" * 64,
        "operation_id": _GOLDEN,
    }


def _decode(raw: bytes, **changes: object) -> homes.AccountContext:
    arguments: dict[str, object] = {
        "provider": _PROVIDER,
        "account_id": _ACCOUNT,
        "mode": "CALL",
        "kind": "STATUS",
        "model": "",
        "reference": "status/codex_cli.json",
        "sha256": hashlib.sha256(raw).hexdigest(),
        "stamp": homes.KernelStamp(_BOOT, "kernel-global", _ISSUED + 1),
    }
    arguments.update(changes)
    return homes.decode_context(raw, **arguments)  # type: ignore[arg-type]


def _operation(row: dict[str, object]) -> str:
    # Independent public formula; importing a Core validator would cross custody.
    fields = {
        "format": "brain.current-account-status/v1",
        "provider": row["provider_id"],
        **{
            key: row[key]
            for key in (
                "purpose",
                "account_id",
                "account_add_record_hash",
                "activation_record_hash",
                "context_generation",
                "start_nonce",
                "boot_id",
                "time_namespace",
                "stable_installation_sha256",
            )
        },
    }
    return hashlib.sha256(_encoded(fields)[:-1]).hexdigest()


def test_current_status_exact_golden_returns_original_context_without_signin_or_home() -> None:
    row = _row()
    assert len(row) == 16
    assert _operation(row) == _GOLDEN
    context = _decode(_encoded(row))
    assert type(context) is homes.AccountContext
    assert context.operation_id == _GOLDEN
    assert context.raw == _encoded(row)
    assert dict(context.values) == row
    assert (context.mode, context.kind, context.model) == ("CALL", "STATUS", "")
    assert context.reference == "status/codex_cli.json"
    assert not hasattr(context, "session_id")
    assert not hasattr(context, "home")
    assert "core_signin_session_id" not in context.values
    with pytest.raises(TypeError):
        context.values["purpose"] = "VERIFIED_VERSION"  # type: ignore[index]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("purpose", "VERIFIED_VERSION_EXTRA"),
        ("purpose", "POST_SIGNIN_STATUS"),
        ("purpose", True),
        ("context_generation", 0),
        ("context_generation", True),
        ("context_generation", 1.0),
        ("context_generation", 2**63),
        ("account_add_record_hash", "A" * 64),
        ("activation_record_hash", "not-a-hash"),
        ("stable_installation_sha256", "d" * 63),
        ("observed_installation_sha256", "E" * 64),
        ("runner_uid", True),
        ("runner_uid", 1131),
        ("provider_id", "claude_cli"),
        ("account_id", "acc_" + "1" * 26),
        ("start_nonce", "x" * 32),
        ("boot_id", "00000000-0000-0000-0000-000000000000"),
        ("time_namespace", "time:[7]"),
        ("issued_mono_ns", True),
        ("issued_mono_ns", _ISSUED + 2),
        ("expires_mono_ns", _ISSUED + 1),
        ("expires_mono_ns", _ISSUED + homes.STAGING_CEILING_NS + 1),
    ],
)
def test_current_status_refuses_invalid_shape_even_with_fresh_operation_hash(
    field: str, value: object
) -> None:
    row = _row()
    row[field] = value
    row["operation_id"] = _operation(row)
    with pytest.raises(homes.AccountError):
        _decode(_encoded(row))


@pytest.mark.parametrize(
    "field",
    [
        "account_add_record_hash",
        "activation_record_hash",
        "stable_installation_sha256",
        "start_nonce",
        "context_generation",
    ],
)
def test_current_status_bound_lineage_cannot_reuse_old_operation(field: str) -> None:
    row = _row()
    row[field] = 2 if field == "context_generation" else ("f" * len(str(row[field])))
    with pytest.raises(homes.AccountError, match="OPERATION"):
        _decode(_encoded(row))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("observed_installation_sha256", "f" * 64),
        ("issued_mono_ns", _ISSUED - 1),
        ("expires_mono_ns", _ISSUED + 2),
    ],
)
def test_observation_and_window_are_validated_but_do_not_remint_operation(
    field: str, value: object
) -> None:
    # DATA acceptance is not approval to refresh/retry an already reserved claim.
    row = _row()
    row[field] = value
    context = _decode(_encoded(row))
    assert context.operation_id == _GOLDEN
    assert context.sha256 != hashlib.sha256(_encoded(_row())).hexdigest()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("core_signin_session_id", "sgn_" + "1" * 26),
        ("signin_admin_record_hash", "f" * 64),
        ("home", "/home/ai/untrusted"),
        ("operation_version", 2),
    ],
)
def test_current_status_rejects_mixed_old_or_caller_authority_fields(
    field: str, value: object
) -> None:
    row = _row()
    row[field] = value
    with pytest.raises(homes.AccountError, match="BINDING"):
        _decode(_encoded(row))


@pytest.mark.parametrize(
    "field",
    [
        "format",
        "purpose",
        "provider_id",
        "runner_uid",
        "account_id",
        "account_add_record_hash",
        "activation_record_hash",
        "context_generation",
        "start_nonce",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
        "stable_installation_sha256",
        "observed_installation_sha256",
        "operation_id",
    ],
)
def test_current_status_requires_every_declared_field(field: str) -> None:
    row = _row()
    del row[field]
    with pytest.raises(homes.AccountError, match="BINDING"):
        _decode(_encoded(row))


@pytest.mark.parametrize(
    "reference", ["login/codex_cli.json", "status/claude_cli.json", "../status/codex_cli.json"]
)
def test_current_status_uses_only_original_provider_status_slot(reference: str) -> None:
    with pytest.raises(homes.AccountError, match="REFERENCE"):
        _decode(_encoded(_row()), reference=reference)


@pytest.mark.parametrize(
    ("argument", "value"),
    [("mode", "LOGIN"), ("kind", "PROBE"), ("model", "guessed"), ("sha256", "f" * 64)],
)
def test_current_status_cannot_be_relabelled_as_other_launch_or_body(
    argument: str, value: object
) -> None:
    with pytest.raises(homes.AccountError):
        _decode(_encoded(_row()), **{argument: value})


@pytest.mark.parametrize("alter", ["duplicate", "whitespace", "no-lf", "oversize"])
def test_current_status_retains_original_canonical_and_size_contract(alter: str) -> None:
    raw = _encoded(_row())
    if alter == "duplicate":
        raw = raw.replace(b"{", b'{"purpose":"STARTUP",', 1)
    elif alter == "whitespace":
        raw = b" " + raw
    elif alter == "no-lf":
        raw = raw[:-1]
    else:
        raw += b" " * homes.CONTEXT_CAP
    with pytest.raises(homes.AccountError):
        _decode(raw)


def test_brain_current_status_root_pins_its_subject_constants() -> None:
    assert homes.STAGING_CEILING_NS == 300000000000
