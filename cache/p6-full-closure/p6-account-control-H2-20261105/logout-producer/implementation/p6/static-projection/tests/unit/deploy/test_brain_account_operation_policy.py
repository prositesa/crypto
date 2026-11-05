# ruff: noqa: INP001
"""Closed Root DATA contracts; fixtures never grant Root/install/capture authority."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from deploy.router import brain_account_operations as operations
from deploy.router import brain_spawn_helper as helper

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import parse_status
from trader_domain.brain_wire import BrainReason


def _request() -> dict[str, object]:
    return {
        "account_operation_version": 1,
        "action": "RUN",
        "provider_id": "claude_cli",
        "account_id": "acc_" + "0" * 26,
        "request_id": "human-logout-1",
        "purpose": "LOGOUT",
        "operation_id": "a" * 64,
        "admin_record_hash": "b" * 64,
        "intent_record_hash": "c" * 64,
        "publication_record_hash": "d" * 64,
        "context_sha256": "e" * 64,
        "start_nonce": "f" * 32,
        "boot_id": "01234567-89ab-cdef-0123-456789abcdef",
        "time_namespace": "time:[7]",
        "issued_mono_ns": 100,
        "expires_mono_ns": 30000100,
    }


def _registration() -> dict[str, object]:
    # Deliberate known-answer DATA pins; this is not a protected approved table.
    return {
        "account_operation_timeout_ms": 30000,
        "account_operation_registration": {
            "purposes": ["LOGOUT", "REMOVE"],
            "cli_version": "2.1.292",
            "logout": {"argv": ["auth", "logout"], "capture_sha256": "a" * 64},
            "verifier": {
                "parser_id": "CLAUDE_AUTH_STATUS_JSON_V1",
                "status_argv": ["auth", "status"],
                "stream": "STDOUT",
                "signed_out_wait_status": 256,
                "capture_sha256": "b" * 64,
                "parser_source_sha256": "c" * 64,
            },
        },
    }


def test_v4_original_deadline_is_required_and_preserved() -> None:
    original = _request()
    assert operations.request(original) == original
    for field in ("boot_id", "time_namespace", "issued_mono_ns", "expires_mono_ns"):
        incomplete = original.copy()
        del incomplete[field]
        with pytest.raises(operations.OperationRefusedError):
            operations.request(incomplete)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("account_operation_version", True),
        ("issued_mono_ns", True),
        ("expires_mono_ns", 100),
        ("time_namespace", "other"),
        ("boot_id", "caller-clock"),
        ("provider_id", "unlisted_cli"),
        ("purpose", "STATUS"),
        ("operation_id", "A" * 64),
        ("start_nonce", "a" * 64),
    ],
)
def test_operation_identity_never_coerces_or_borrows_status(field: str, value: object) -> None:
    with pytest.raises(operations.OperationRefusedError):
        operations.request(_request() | {field: value})


@pytest.mark.parametrize("raw", [b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":1.0}'])
def test_private_json_rejects_duplicate_and_noninteger_values(raw: bytes) -> None:
    with pytest.raises(operations.OperationRefusedError):
        operations.decode(raw)


@pytest.mark.parametrize("budget", [None, True, 0, -1, 300001])
def test_private_budget_has_no_model_or_login_fallback(budget: object) -> None:
    row = _registration() | {"account_operation_timeout_ms": budget}
    with pytest.raises(operations.OperationRefusedError):
        operations.registered_profile("claude_cli", "2.1.292", row)


def test_budget_alone_cannot_make_uncaptured_logout_eligible() -> None:
    with pytest.raises(operations.OperationRefusedError, match="REGISTRATION_HELD"):
        operations.registered_profile(
            "claude_cli", "2.1.292", {"account_operation_timeout_ms": 30000}
        )


def test_registration_hash_is_canonical_body_without_newline() -> None:
    row = _registration()
    profile = operations.registered_profile("claude_cli", "2.1.292", row)
    registration = row["account_operation_registration"]
    assert isinstance(registration, dict)
    expected = json.dumps(registration["logout"], sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    assert profile.logout_sha256 == hashlib.sha256(expected).hexdigest()
    assert profile.timeout_ms == row["account_operation_timeout_ms"]
    assert profile.purposes == ("LOGOUT", "REMOVE")
    assert not operations.canonical(registration).endswith(b"\n")


@pytest.mark.parametrize(
    ("field", "value"),
    [("signed_out_wait_status", 1), ("stream", "STDERR"), ("parser_id", "CALL_EXIT_ZERO")],
)
def test_registration_is_provider_stream_and_raw_wait_status_bound(
    field: str, value: object
) -> None:
    row = _registration()
    registration = row["account_operation_registration"]
    assert isinstance(registration, dict)
    verifier = registration["verifier"]
    assert isinstance(verifier, dict)
    verifier[field] = value
    with pytest.raises(operations.OperationRefusedError):
        operations.registered_profile("claude_cli", "2.1.292", row)


@pytest.mark.parametrize(
    "text",
    [
        '{"loggedIn":false,"apiProvider":"firstParty"}',
        '{"loggedIn":false,"apiProvider":"thirdParty"}',
        '{"loggedIn":true,"authMethod":"claude.ai","apiProvider":"firstParty"}',
        '{"loggedIn":false,"loggedIn":true}',
        '{"loggedIn":"false"}',
        '\x1b[31m{"loggedIn":false,"apiProvider":"firstParty"}\x1b[0m',
    ],
)
def test_claude_root_mirror_keeps_actual_domain_auth_precedence(text: str) -> None:
    domain = parse_status(ProviderId.CLAUDE_CLI, text)
    expected = domain.signed_in is False and domain.reason is BrainReason.NOT_SIGNED_IN
    assert operations._claude_signed_out(text.encode("utf-8")) is expected


def test_original_captured_signed_out_status_is_a_parser_fact_only() -> None:
    path = Path("tests/fixtures/brain/claude_cli/s11-signed-out-status.json")
    captured = json.loads(path.read_text(encoding="utf-8"))
    text = "\n".join(captured["input"]["stdout_lines"])
    assert captured["provenance"] == "CAPTURED"
    assert captured["input"]["exit_code"] == 1
    assert operations._claude_signed_out(text.encode("utf-8"))
    with pytest.raises(operations.OperationRefusedError):
        operations.registered_profile(
            "claude_cli", "2.1.292", {"account_operation_timeout_ms": 30000}
        )


def test_distinct_private_operation_frame_keeps_legacy_requests_unchanged() -> None:
    assert helper._operation_request(b'{"helper_mode":"CALL","provider":"claude_cli"}') is None
    value = {
        "format": "helper.account-operation.request.v1",
        "request": _request(),
        "core_dispatch_claim_sha256": "a" * 64,
    }
    raw = operations.canonical(value)
    assert helper._operation_request(raw) == value
    with pytest.raises(helper.HelperError, match="noncanonical"):
        helper._operation_request(b" " + raw)
