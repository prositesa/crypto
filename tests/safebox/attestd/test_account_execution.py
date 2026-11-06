"""Account-operation adversarial DATA and native UID denial, never Root/CLI acceptance.

The positive codec fixture describes data only. It cannot enter a native owner's completion
registry. No credential, official CLI, protected category, installed release or Root grant is
fabricated. Real privileged phase supervision remains the separately owned Root qualification.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import os
import socket
from dataclasses import replace
from typing import cast

import pytest

from tests.safebox.attestd.test_slots import profiles
from trader_safebox.attestd import account_protocol as wire
from trader_safebox.attestd.account_core_rpc import (
    AccountCoreRpc,
    CoreDispatchClaim,
    OwnedAccountCurrent,
    OwnedAccountOperationHistory,
)
from trader_safebox.attestd.account_execution import HelperAccountExecution, _cancel_fanout
from trader_safebox.attestd.helper_client import (
    AccountOperationSession,
    HelperClient,
    HelperHeldError,
    OwnedAccountOperationResult,
    OwnedRetainedAccountOperationResult,
    authenticate_root,
)
from trader_safebox.attestd.helper_client import (
    now as owner_now,
)
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.attestd.spawn_profile import (
    AccountOperationRegistration,
    LaunchProfile,
    ProfileError,
    ProfileHeldError,
    ProfileTable,
)
from trader_safebox.vault.clock import SystemClock

BOOT = "11111111-1111-1111-1111-111111111111"
ACCOUNT = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"


def operation(**changes: object) -> wire.AccountOperationRequest:
    value: dict[str, object] = {
        "provider_id": "codex_cli",
        "account_id": ACCOUNT,
        "request_id": "unit-logout",
        "purpose": "LOGOUT",
        "operation_id": "a" * 64,
        "admin_record_hash": "b" * 64,
        "intent_record_hash": "c" * 64,
        "publication_record_hash": "d" * 64,
        "context_sha256": "e" * 64,
        "start_nonce": "f" * 32,
        "boot_id": BOOT,
        "time_namespace": "time:[123]",
        "issued_mono_ns": 1,
        "expires_mono_ns": wire.MAX_NS,
    }
    value.update(changes)
    return wire.decode_request(
        wire.canonical(value | {"account_operation_version": 1, "action": "RUN"})
    )


def root_terminal() -> dict[str, object]:
    request = operation()
    row = wire.decode(request.bytes())
    for name in (
        "account_operation_version",
        "action",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
    ):
        del row[name]

    def phase(name: str) -> dict[str, object]:
        return {
            "phase": name,
            "terminal": {
                "type": "helper.exit",
                "version": 1,
                "reason": "EXITED",
                "wait_status": 0 if name == "LOGOUT" else 256,
                "peak_rss_bytes": 1,
                "cleanup": "COMPLETE",
            },
            "stdout_bytes": 0,
            "stderr_bytes": 1,
            "stdout_sha256": "1" * 64,
            "stderr_sha256": "2" * 64,
            "detector_id": None if name == "LOGOUT" else "CODEX_LOGIN_STATUS",
            "detector_sha256": None if name == "LOGOUT" else "3" * 64,
            "verdict": "LOGOUT_COMMAND_COMPLETE" if name == "LOGOUT" else "VERIFIED_SIGNED_OUT",
        }

    return {
        **row,
        "format": "helper.account-operation.exit.v1",
        "core_dispatch_claim_sha256": "4" * 64,
        "root_claim_id": "5" * 32,
        "root_claim_sha256": "6" * 64,
        "disposition": "COMPLETED",
        "effect": "SIGNED_OUT",
        "cleanup": "COMPLETE",
        "reason": None,
        "phases": [phase("LOGOUT"), phase("POST_LOGOUT_STATUS")],
        "home_custody_sha256": "7" * 64,
        "home_outcome": "UNCHANGED",
    }


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("provider_id", "foreign"),
        ("account_id", "../home"),
        ("request_id", "x" * 65),
        ("purpose", "STATUS"),
        ("operation_id", "A" * 64),
        ("context_sha256", "0" * 63),
        ("start_nonce", "0" * 31),
        ("issued_mono_ns", True),
        ("expires_mono_ns", 0),
        ("boot_id", "unknown"),
        ("time_namespace", "favorable"),
    ],
)
def test_request_refuses_unbound_or_non_native_shapes(name: str, value: object) -> None:
    with pytest.raises(wire.AccountProtocolError):
        operation(**{name: value})


@pytest.mark.parametrize("variant", ["duplicate", "space", "float", "unknown", "boolean-version"])
def test_canonical_request_is_a_single_closed_shape(variant: str) -> None:
    data = operation().bytes()
    if variant == "duplicate":
        data = data[:-1] + b',"action":"RUN"}'
    elif variant == "space":
        data += b" "
    elif variant == "float":
        data = data.replace(b'"issued_mono_ns":1', b'"issued_mono_ns":1.0')
    elif variant == "unknown":
        data = data[:-1] + b',"ready":true}'
    else:
        data = data.replace(b'"account_operation_version":1', b'"account_operation_version":true')
    with pytest.raises(wire.AccountProtocolError):
        wire.decode_request(data)


def test_codec_keeps_nonzero_signed_out_status_but_mints_no_completion_proof() -> None:
    row = root_terminal()
    decoded = wire.terminal(wire.canonical(row), operation(), "4" * 64)
    assert decoded == row
    client = HelperClient(SystemClock(), frame_timeout_ms=1000, cleanup_timeout_ms=1000)
    forged = OwnedAccountOperationResult("codex_cli", wire.canonical(row))
    with pytest.raises(HelperHeldError, match="actual account operation result owner"):
        client.account_result_bytes(forged)
    with pytest.raises(HelperHeldError, match="actual account operation result owner"):
        asyncio.run(
            AccountCoreRpc(client.clock, frame_timeout_ms=1000).complete(forged, helper=client)
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("operation_id", "0" * 64),
        ("account_id", "acc_" + "0" * 26),
        ("start_nonce", "0" * 32),
        ("core_dispatch_claim_sha256", "0" * 64),
        ("cleanup", "UNCONFIRMED"),
        ("effect", "REMOVED"),
        ("root_claim_id", None),
        ("phases", []),
        ("home_custody_sha256", None),
        ("home_outcome", "REMOVED_VERIFIED"),
    ],
)
def test_terminal_refuses_foreign_or_unproven_positive_data(field: str, value: object) -> None:
    row = root_terminal()
    row[field] = value
    with pytest.raises(wire.AccountProtocolError):
        wire.terminal(wire.canonical(row), operation(), "4" * 64)


def test_terminal_refuses_reordered_phases_and_missing_detector() -> None:
    row = root_terminal()
    phases = cast("list[dict[str, object]]", row["phases"])
    phases.reverse()
    with pytest.raises(wire.AccountProtocolError):
        wire.terminal(wire.canonical(row), operation(), "4" * 64)
    row = root_terminal()
    cast("list[dict[str, object]]", row["phases"])[1]["detector_sha256"] = None
    with pytest.raises(wire.AccountProtocolError):
        wire.terminal(wire.canonical(row), operation(), "4" * 64)


def test_decoded_or_copied_current_cannot_become_native_owned_current() -> None:
    table = profiles()
    profile = table.for_peer(1133)
    rpc = AccountCoreRpc(SystemClock(), frame_timeout_ms=1000)
    original = OwnedAccountCurrent(b"{}", operation())
    for fabricated in (original, replace(original), copy.deepcopy(original)):
        with pytest.raises(wire.AccountProtocolError):
            rpc.owned(fabricated, profile, operation())


def test_actual_wrong_native_uid_is_refused_before_core_directory_or_socket_io() -> None:
    assert os.getresuid() != (1120, 1120, 1120)
    with pytest.raises(HelperHeldError, match="Core STATUS observation unavailable"):
        asyncio.run(AccountCoreRpc(SystemClock(), frame_timeout_ms=1000).current(operation()))


def test_actual_nonroot_socketpair_cannot_mint_a_root_operation_session() -> None:
    assert os.geteuid() != 0
    left, right = socket.socketpair()
    with left, right:
        # The real socket's kernel credentials are never patched; no request bytes are sent.
        with pytest.raises(HelperHeldError, match="root peer required"):
            authenticate_root(left)
        assert right.fileno() >= 0


def test_missing_capture_and_registration_hold_without_model_budget_substitution() -> None:
    table = profiles()
    profile = table.for_peer(1133)
    assert profile.outer_timeout_ms is not None
    with pytest.raises(ProfileHeldError, match="registration unavailable"):
        table.account_operation_profile(profile.provider)
    with pytest.raises(ProfileError):
        replace(profile, account_operation_timeout_ms=True)
    with pytest.raises(ProfileError):
        replace(profile, account_operation_timeout_ms=300001)


def test_execution_rejects_foreign_clock_and_absent_registration_without_acquiring_slot() -> None:
    table = profiles()
    clock = SystemClock()
    pool = SlotPool(table)
    helper = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
    rpc = AccountCoreRpc(clock, frame_timeout_ms=1000)
    with pytest.raises(HelperHeldError, match="actual account operation owners"):
        HelperAccountExecution(table, pool, helper, SystemClock(), current=rpc, budgets=rpc)
    execution = HelperAccountExecution(table, pool, helper, clock, current=rpc, budgets=rpc)
    with pytest.raises(ProfileHeldError, match="registration unavailable"):
        asyncio.run(execution.execute(table.for_peer(1133), operation(), asyncio.Event()))
    assert pool.snapshot().total == 0


def test_cancellation_reaches_core_while_current_is_pending_before_any_root_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        # Declared registration DATA enters only the pre-Root lifecycle. The patched
        # current never returns an owned current, so no synthetic proof reaches Root.
        table = profiles()
        profile = table.for_peer(1131)
        assert profile.logout is not None
        assert profile.logout.argv is not None
        assert profile.status_argv is not None
        registration = AccountOperationRegistration(
            ("LOGOUT", "REMOVE"),
            profile.version,
            profile.logout.argv,
            "a" * 64,
            "CLAUDE_AUTH_STATUS_JSON_V1",
            profile.status_argv,
            "STDOUT",
            256,
            "b" * 64,
            "c" * 64,
        )
        profile = replace(
            profile, account_operation_timeout_ms=30000, account_operation_registration=registration
        )
        table = replace(
            table,
            profiles=tuple(
                profile if row.provider == profile.provider else row for row in table.profiles
            ),
        )
        clock = SystemClock()
        pool = SlotPool(table)
        helper = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        rpc = AccountCoreRpc(clock, frame_timeout_ms=1000)
        execution = HelperAccountExecution(table, pool, helper, clock, current=rpc, budgets=rpc)
        current_entered, revoked = asyncio.Event(), asyncio.Event()
        cancel = asyncio.Event()
        issued = clock.monotonic_ns()
        selected = operation(
            provider_id=profile.provider,
            issued_mono_ns=issued,
            expires_mono_ns=issued + 30_000_000_000,
        )

        async def pending(value: wire.AccountOperationRequest) -> OwnedAccountCurrent:
            assert value == selected
            current_entered.set()
            await revoked.wait()
            raise HelperHeldError("declared DATA current revoked before Root")

        async def revoke(value: wire.AccountOperationRequest, reason: str) -> None:
            assert value == selected
            assert reason == "CANCELLED"
            revoked.set()

        monkeypatch.setattr(rpc, "current", pending)
        monkeypatch.setattr(rpc, "cancel", revoke)
        task = asyncio.create_task(execution.execute(profile, selected, cancel))
        try:
            async with asyncio.timeout(3):
                await current_entered.wait()
                assert pool.snapshot().total == 1
                cancel.set()
                await revoked.wait()
                with pytest.raises(HelperHeldError, match="before Root"):
                    await task
            assert pool.snapshot().total == 0
            assert revoked.is_set()
        finally:
            revoked.set()
            cancel.set()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(exercise())


def current_data() -> dict[str, object]:
    request = operation()
    return {
        "format": "brain.account-operation.current.reply.v1",
        "nonce": "1" * 32,
        "request": wire.decode(request.bytes()),
        "account_add_record_hash": "2" * 64,
        "boot_id": request.boot_id,
        "time_namespace": request.time_namespace,
        "issued_mono_ns": request.issued_mono_ns,
        "expires_mono_ns": request.expires_mono_ns,
        "runner_uid": 1133,
        "cli_uid": 1103,
        "cli_version": "1.2.3",
        "tree_sha256": "3" * 64,
        "installation_sha256": "4" * 64,
        "budget_policy_sha256": "5" * 64,
        "release": {
            "sv": "1.2.3",
            "seq": 1,
            "bundle_sha256": "6" * 64,
            "table_sha256": "7" * 64,
            "receipt_sha256": "8" * 64,
        },
        "stage": "PUBLISHED",
    }


def test_current_data_exact_original_domain_deadline_and_version_text_are_preserved() -> None:
    row = current_data()
    assert wire.current_reply(wire.canonical(row), "1" * 32, operation()) == row
    # Parsing this DATA remains insufficient for AccountCoreRpc.owned (tested separately).
    assert cast("dict[str, object]", row["release"])["sv"] == "1.2.3"


@pytest.mark.parametrize(
    ("field", "changed"),
    [
        ("nonce", "0" * 32),
        ("runner_uid", 1131),
        ("cli_uid", True),
        ("boot_id", "22222222-2222-2222-2222-222222222222"),
        ("time_namespace", "kernel-global"),
        ("issued_mono_ns", 0),
        ("expires_mono_ns", 2),
        ("budget_policy_sha256", "not-a-hash"),
        ("stage", "TERMINAL"),
    ],
)
def test_current_data_refuses_any_foreign_native_binding_or_deadline(
    field: str,
    changed: object,
) -> None:
    row = current_data()
    row[field] = changed
    with pytest.raises(wire.AccountProtocolError):
        wire.current_reply(wire.canonical(row), "1" * 32, operation())


def test_current_release_version_is_native_version_text_not_wire_version_integer() -> None:
    row = current_data()
    cast("dict[str, object]", row["release"])["sv"] = 1
    with pytest.raises(wire.AccountProtocolError):
        wire.current_reply(wire.canonical(row), "1" * 32, operation())


def test_fake_helper_facade_cannot_turn_decoded_data_into_native_completion() -> None:
    clock = SystemClock()
    rpc = AccountCoreRpc(clock, frame_timeout_ms=1000)

    class Facade:
        def __init__(self) -> None:
            self.clock = clock
            self.called = False

        def account_result_bytes(self, _result: OwnedAccountOperationResult) -> bytes:
            self.called = True
            return wire.canonical(root_terminal())

    facade = Facade()
    forged = OwnedAccountOperationResult("codex_cli", b"{}")
    with pytest.raises(wire.AccountProtocolError):
        asyncio.run(rpc.complete(forged, helper=cast("HelperClient", facade)))
    assert not facade.called


def test_session_constructor_never_accepts_a_caller_socket_or_proof_flag() -> None:
    with pytest.raises(HelperHeldError, match="actual account operation session factory"):
        AccountOperationSession()


def test_valid_unknown_cleanup_data_is_history_not_a_clean_completion() -> None:
    row = root_terminal()
    row.update(
        disposition="UNKNOWN",
        effect="UNKNOWN",
        cleanup="UNCONFIRMED",
        reason="CLEANUP_UNCONFIRMED",
        phases=[],
        home_outcome="UNKNOWN",
    )
    observed = wire.terminal(wire.canonical(row), operation(), "4" * 64)
    assert observed["cleanup"] == "UNCONFIRMED"
    assert observed["disposition"] == "UNKNOWN"
    assert observed["effect"] == "UNKNOWN"
    row["disposition"] = "COMPLETED"
    with pytest.raises(wire.AccountProtocolError):
        wire.terminal(wire.canonical(row), operation(), "4" * 64)


@pytest.mark.parametrize("value", [True, 0, -1, 300001])
def test_core_frame_bound_matches_actual_existing_transport_policy(value: int) -> None:
    with pytest.raises(wire.AccountProtocolError):
        AccountCoreRpc(SystemClock(), frame_timeout_ms=value)


def test_registered_transport_bound_is_not_replaced_by_an_invented_five_second_cap() -> None:
    clock = SystemClock()
    rpc = AccountCoreRpc(clock, frame_timeout_ms=300000)
    assert rpc.frame_timeout_ms == 300000


def test_private_core_transport_cannot_become_an_unbounded_generic_protocol() -> None:
    rpc = AccountCoreRpc(SystemClock(), frame_timeout_ms=1000)
    with pytest.raises(wire.AccountProtocolError):
        asyncio.run(rpc._exchange("STATUS", {}))


def test_cancel_data_keeps_all_original_domain_deadline_and_correlation_fields() -> None:
    selected = operation()
    cancel = wire.AccountOperationCancel(selected, "DEADLINE")
    decoded = wire.decode_cancel(cancel.bytes())
    assert decoded.request == selected
    assert decoded.reason == "DEADLINE"
    row = wire.decode(cancel.bytes())
    for name in ("boot_id", "time_namespace", "issued_mono_ns", "expires_mono_ns"):
        assert row[name] == getattr(selected, name)
    row["reason"] = "SIGNED_OUT"
    with pytest.raises(wire.AccountProtocolError):
        wire.decode_cancel(wire.canonical(row))


def test_public_result_decoding_does_not_mint_native_root_provenance() -> None:
    row = root_terminal()
    row.update(format="brain.account-operation.result.v1", root_terminal_sha256="8" * 64)
    data = wire.canonical(row)
    assert wire.decode_result(data, operation(), "4" * 64) == row
    actual = HelperClient(SystemClock(), frame_timeout_ms=1000, cleanup_timeout_ms=1000)
    forged = OwnedAccountOperationResult("codex_cli", data)
    with pytest.raises(HelperHeldError, match="actual account operation result owner"):
        actual.account_result_bytes(forged)


@pytest.mark.parametrize("uncertain", ["neither", "core", "root"])
def test_cancellation_fanout_does_not_wait_core_ack_before_owned_root_cancel(
    uncertain: str,
) -> None:
    async def exercise() -> None:
        # Pure lifecycle DATA: strings cannot enter a HelperClient result registry.
        # This witnesses scheduling/containment, never native Root or Core authority.
        entered, cancel_sent, release_ack, core_done = (asyncio.Event() for _ in range(4))

        async def core_revoke() -> None:
            entered.set()
            await release_ack.wait()
            core_done.set()
            if uncertain == "core":
                raise HelperHeldError("declared DATA Core ACK uncertain")

        async def owned_root_cancel() -> str:
            await entered.wait()
            cancel_sent.set()
            if uncertain == "root":
                raise HelperHeldError("declared DATA Root cleanup uncertain")
            return "declared DATA physical fact"

        task = asyncio.create_task(_cancel_fanout(core_revoke(), owned_root_cancel()))
        try:
            async with asyncio.timeout(3):
                await cancel_sent.wait()
                assert not release_ack.is_set()
                assert not task.done()
                release_ack.set()
                if uncertain == "root":
                    with pytest.raises(HelperHeldError, match="Root cleanup uncertain"):
                        await task
                else:
                    physical, core_confirmed = await task
                    assert physical == "declared DATA physical fact"
                    assert core_confirmed is (uncertain != "core")
                assert core_done.is_set()
        finally:
            release_ack.set()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(exercise())


# ROOT-UID-REGISTRATION-01: complete shared rows below are DECLARED DATA ONLY.
# Fake capture/source hashes and dummy commands never become actual approved captures,
# installed observations, Root effects, native owner receipts or production eligibility.
_PARITY = {
    "claude_cli": (1131, "CLAUDE_AUTH_STATUS_JSON_V1", "STDOUT", 256),
    "codex_cli": (1133, "CODEX_LOGIN_STATUS_TEXT_V1", "STDERR", 256),
    "grok_cli": (1134, "GROK_MODELS_TEXT_V1", "STDOUT", 0),
}


def _same_registration_data(provider: str) -> tuple[dict[str, object], ProfileTable]:
    from trader_safebox.attestd import spawn_profile as parser  # noqa: PLC0415 - append-only parity imports preserve original77 cases.

    table = profiles()
    uid, identifier, stream, status = _PARITY[provider]
    selected = table.for_peer(uid)
    row: dict[str, object] = {
        "account_operation_timeout_ms": 30000,
        "account_operation_registration": {
            "purposes": ["LOGOUT", "REMOVE"],
            "cli_version": selected.version,
            "logout": {"argv": ["unit-logout-no-real-cli"], "capture_sha256": "a" * 64},
            "verifier": {
                "parser_id": identifier,
                "status_argv": ["unit-status-no-real-cli"],
                "stream": stream,
                "signed_out_wait_status": status,
                "capture_sha256": "b" * 64,
                "parser_source_sha256": "c" * 64,
            },
        },
    }
    registration = parser._operation_registration(row["account_operation_registration"])
    selected = replace(
        selected,
        logout=parser.LogoutRow(("unit-logout-no-real-cli",)),
        status_argv=("unit-status-no-real-cli",),
        account_operation_timeout_ms=30000,
        account_operation_registration=registration,
    )
    return row, replace(
        table,
        profiles=tuple(selected if item.provider == provider else item for item in table.profiles),
    )


@pytest.mark.parametrize("provider", ["claude_cli", "codex_cli", "grok_cli"])
def test_same_complete_declared_row_passes_root_and_uid_without_minting_approval(
    provider: str,
) -> None:
    from deploy.router import brain_account_operations as root  # noqa: PLC0415 - TEST-only pure Root API parity, not production crossimport.

    row, table = _same_registration_data(provider)
    selected = table.account_operation_profile(provider)
    actual = root.registered_profile(provider, selected.profile.version, row)
    assert actual.provider == selected.profile.provider
    assert actual.version == selected.profile.version
    assert actual.timeout_ms == selected.timeout_ms
    assert actual.purposes == selected.registration.purposes
    assert actual.logout_sha256 == selected.registration.logout_registration_sha256
    assert actual.verifier_sha256 == selected.registration.verifier_registration_sha256
    assert actual.verifier["parser_id"] == selected.registration.parser_id == _PARITY[provider][1]
    assert actual.verifier["signed_out_wait_status"] == selected.registration.signed_out_wait_status
    # The real fixture table still has NO registration; this DATA row cannot update it.
    assert profiles().for_peer(_PARITY[provider][0]).account_operation_registration is None


@pytest.mark.parametrize("provider", ["claude_cli", "codex_cli", "grok_cli"])
@pytest.mark.parametrize(
    "fault",
    [
        "legacy-id",
        "foreign-id",
        "stream",
        "wait-bool",
        "wait-wrong",
        "version",
        "capture",
        "unknown-field",
    ],
)
def test_same_malformed_registration_is_refused_by_both_independent_parsers(
    provider: str, fault: str
) -> None:
    from deploy.router import brain_account_operations as root  # noqa: PLC0415 - TEST-only pure Root API parity.

    from trader_safebox.attestd import spawn_profile as parser  # noqa: PLC0415 - full parser, never direct proof construction.

    row, table = _same_registration_data(provider)
    selected = table.account_operation_profile(provider).profile
    data = copy.deepcopy(row)
    registration = cast("dict[str, object]", data["account_operation_registration"])
    verifier = cast("dict[str, object]", registration["verifier"])
    if fault == "legacy-id":
        verifier["parser_id"] = {
            "claude_cli": "CLAUDE_AUTH_STATUS_JSON",
            "codex_cli": "CODEX_LOGIN_STATUS",
            "grok_cli": "GROK_MODELS_STATUS",
        }[provider]
    elif fault == "foreign-id":
        verifier["parser_id"] = _PARITY["grok_cli" if provider != "grok_cli" else "claude_cli"][1]
    elif fault == "stream":
        verifier["stream"] = "STDERR" if _PARITY[provider][2] == "STDOUT" else "STDOUT"
    elif fault == "wait-bool":
        verifier["signed_out_wait_status"] = False
    elif fault == "wait-wrong":
        verifier["signed_out_wait_status"] = 0 if _PARITY[provider][3] else 256
    elif fault == "version":
        registration["cli_version"] = "unit-foreign-version"
    elif fault == "capture":
        verifier["capture_sha256"] = "not-a-capture-hash"
    else:
        verifier["approved"] = True
    with pytest.raises(root.OperationRefusedError):
        root.registered_profile(provider, selected.version, data)
    with pytest.raises(ProfileError):
        replace(
            selected, account_operation_registration=parser._operation_registration(registration)
        )


@pytest.mark.parametrize("provider", ["claude_cli", "codex_cli", "grok_cli"])
@pytest.mark.parametrize("fault", ["none", "legacy-id", "foreign-id", "digest", "wait"])
def test_actual_registered_detector_predicate_rejects_mismatched_root_result_data(
    provider: str, fault: str
) -> None:
    _row, table = _same_registration_data(provider)
    registered = table.account_operation_profile(provider)
    clock = SystemClock()
    helper = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
    rpc = AccountCoreRpc(clock, frame_timeout_ms=1000)
    execution = HelperAccountExecution(
        table, SlotPool(table), helper, clock, current=rpc, budgets=rpc
    )
    metadata = root_terminal()
    metadata["provider_id"] = provider
    phase = cast("list[dict[str, object]]", metadata["phases"])[1]
    phase["detector_id"] = registered.registration.parser_id
    phase["detector_sha256"] = registered.registration.verifier_registration_sha256
    terminal = cast("dict[str, object]", phase["terminal"])
    terminal["wait_status"] = registered.registration.signed_out_wait_status
    if fault == "legacy-id":
        phase["detector_id"] = {
            "claude_cli": "CLAUDE_AUTH_STATUS_JSON",
            "codex_cli": "CODEX_LOGIN_STATUS",
            "grok_cli": "GROK_MODELS_STATUS",
        }[provider]
    elif fault == "foreign-id":
        phase["detector_id"] = _PARITY["grok_cli" if provider != "grok_cli" else "claude_cli"][1]
    elif fault == "digest":
        phase["detector_sha256"] = "0" * 64
    elif fault == "wait":
        terminal["wait_status"] = 0 if registered.registration.signed_out_wait_status else 256
    if fault == "none":
        execution._check_registered_verifier(metadata, registered)
        assert not helper._held
    else:
        with pytest.raises(HelperHeldError, match="registered verifier differs"):
            execution._check_registered_verifier(metadata, registered)
        assert helper._held
    # Even accepted pure predicate DATA cannot enter actual Core completion.
    forged = OwnedAccountOperationResult(provider, wire.canonical(metadata))
    with pytest.raises(HelperHeldError, match="actual account operation result owner"):
        helper.account_result_bytes(forged)


# UID-ACK-01: these explicit owner-registry/transport seams are DATA unit fixtures.
# They do not authenticate Root/Core, approve a CLI, or replace native qualification.
def _terminal_owner_data(
    monkeypatch: pytest.MonkeyPatch,
    *,
    disposition: str = "COMPLETED",
    cleanup: str = "COMPLETE",
) -> tuple[
    HelperAccountExecution, object, wire.AccountOperationRequest, OwnedAccountOperationResult
]:
    _row, table = _same_registration_data("codex_cli")
    selected = table.for_peer(1133)
    clock = SystemClock()
    issued = clock.monotonic_ns()
    request = operation(issued_mono_ns=issued, expires_mono_ns=issued + 30_000_000_000)
    helper = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
    rpc = AccountCoreRpc(clock, frame_timeout_ms=1000)
    pool = SlotPool(table)
    execution = HelperAccountExecution(table, pool, helper, clock, current=rpc, budgets=rpc)
    current = OwnedAccountCurrent(wire.canonical(current_data()), request)
    claim = CoreDispatchClaim(wire.canonical({"core_dispatch_claim_sha256": "4" * 64}), current)
    # Declared DATA at the native custody seams only. Actual production methods
    # have no constructor flag or decoded-proof path granting these registries.
    rpc._current[request.provider_id] = current
    rpc._claims[request.provider_id] = claim
    row = root_terminal()
    row.update(disposition=disposition, cleanup=cleanup)
    registration = table.account_operation_profile(request.provider_id).registration
    verifier = cast("dict[str, object]", cast("list[object]", row["phases"])[1])
    verifier["detector_id"] = registration.parser_id
    verifier["detector_sha256"] = registration.verifier_registration_sha256
    if disposition == "CANCELLED":
        row["reason"] = "CANCELLED"
    if disposition == "UNKNOWN":
        row.update(effect="UNKNOWN", reason="EFFECT_UNKNOWN")
    if cleanup == "NOT_STARTED":
        row.update(
            effect="NONE_PROVEN",
            reason="CANCELLED",
            phases=[],
            root_claim_id=None,
            root_claim_sha256=None,
            home_custody_sha256=None,
        )
    if cleanup == "UNCONFIRMED":
        row.update(disposition="UNKNOWN", effect="UNKNOWN", reason="CLEANUP_UNCONFIRMED")
    row["format"] = "brain.account-operation.result.v1"
    row["root_terminal_sha256"] = None if cleanup == "NOT_STARTED" else "8" * 64
    result = OwnedAccountOperationResult(request.provider_id, wire.canonical(row))
    helper._account_results[request.provider_id] = result

    async def current_data_seam(_request: wire.AccountOperationRequest) -> OwnedAccountCurrent:
        assert _request == request
        return current

    async def claim_data_seam(_request: wire.AccountOperationRequest) -> CoreDispatchClaim:
        assert _request == request
        return claim

    monkeypatch.setattr(rpc, "current", current_data_seam)
    monkeypatch.setattr(rpc, "claim", claim_data_seam)
    monkeypatch.setattr(
        rpc,
        "owned",
        lambda *_args: {"issued_mono_ns": issued, "expires_mono_ns": request.expires_mono_ns},
    )

    class SessionData:
        async def wait_complete(self) -> OwnedAccountOperationResult:
            return result

        async def cancel_and_wait(self) -> OwnedAccountOperationResult:
            return result

        async def aclose(self) -> None:
            return None

    async def start_data_seam(*_args: object, **_kwargs: object) -> AccountOperationSession:
        return cast("AccountOperationSession", SessionData())

    monkeypatch.setattr(helper, "start_account_operation", start_data_seam)
    return execution, selected, request, result


@pytest.mark.parametrize("cancel_kind", ["event", "caller-task"])
def test_late_cancel_does_not_discard_exact_clean_complete_ack_or_retain_slot(  # noqa: PLR0915 - One owned barrier schedule and its cleanup assertions.
    monkeypatch: pytest.MonkeyPatch,
    cancel_kind: str,
) -> None:
    async def exercise() -> None:  # noqa: PLR0915 - Keep real execute/complete/cancel barrier and cleanup together.
        execution, profile, request, result = _terminal_owner_data(monkeypatch)
        rpc, helper = execution.current, execution.helper
        complete_entered, complete_release, cancel_entered = (asyncio.Event() for _ in range(3))
        pending = {request.operation_id}
        calls: list[str] = []

        async def exchange_data(
            action: str, _payload: dict[str, object], *, expires_mono_ns: int | None = None
        ) -> tuple[dict[str, object], bytes, str]:
            assert action == "complete"
            assert expires_mono_ns is None
            calls.append(action)
            pending.remove(request.operation_id)  # DATA durable-terminal/retired witness seam.
            complete_entered.set()
            await complete_release.wait()
            return (
                {
                    "format": "brain.account-operation.complete.reply.v1",
                    "nonce": "1" * 32,
                    "operation_id": request.operation_id,
                    "result_sha256": hashlib.sha256(result.raw).hexdigest(),
                    "completion_record_hash": "9" * 64,
                    "state": "COMMITTED",
                },
                b"DATA native ACK seam",
                "1" * 32,
            )

        async def late_revoke(_request: wire.AccountOperationRequest, _reason: str) -> None:
            assert _request == request
            assert request.operation_id not in pending
            cancel_entered.set()
            await complete_release.wait()
            raise HelperHeldError("DATA old pending already retired")

        monkeypatch.setattr(rpc, "_exchange", exchange_data)
        monkeypatch.setattr(rpc, "cancel", late_revoke)
        cancel = asyncio.Event()
        task = asyncio.create_task(
            execution.execute(cast("LaunchProfile", profile), request, cancel)
        )
        try:
            async with asyncio.timeout(3):
                await complete_entered.wait()
                assert execution.slots.snapshot().total == 1
                if cancel_kind == "event":
                    cancel.set()
                else:
                    task.cancel()
                await cancel_entered.wait()
                complete_release.set()
                if cancel_kind == "event":
                    assert await task is result
                else:
                    with pytest.raises(asyncio.CancelledError):
                        await task
            assert calls == ["complete"]
            assert execution.slots.snapshot().total == 0
            assert not execution._debts
            assert rpc.completed_clean(request, result, helper=helper)
            assert not rpc.completed_clean(request, replace(result), helper=helper)
            assert not rpc.completed_clean(
                replace(request, operation_id="0" * 64), result, helper=helper
            )
            assert not helper._account_results
            await execution.aclose()
            assert not execution._tasks
            assert not execution._cancels
        finally:
            complete_release.set()
            cancel.set()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(exercise())


@pytest.mark.parametrize("variant", ["UNKNOWN", "UNCONFIRMED", "no-ack", "newer-claim"])
def test_generic_ack_uncertainty_or_newer_owner_cannot_close_old_admission(
    monkeypatch: pytest.MonkeyPatch,
    variant: str,
) -> None:
    async def exercise() -> None:
        execution, profile, request, result = _terminal_owner_data(
            monkeypatch,
            disposition="UNKNOWN" if variant == "UNKNOWN" else "COMPLETED",
            cleanup="UNCONFIRMED" if variant == "UNCONFIRMED" else "COMPLETE",
        )
        rpc, helper = execution.current, execution.helper

        async def exchange_data(
            action: str, _payload: dict[str, object], *, expires_mono_ns: int | None = None
        ) -> tuple[dict[str, object], bytes, str]:
            assert action == "complete"
            assert expires_mono_ns is None
            if variant == "no-ack":
                raise HelperHeldError("DATA native ACK unavailable")
            if variant == "newer-claim":
                old = rpc._claims[request.provider_id]
                new_current = replace(old.current, request=replace(request, operation_id="0" * 64))
                rpc._current[request.provider_id] = new_current
                rpc._claims[request.provider_id] = replace(old, current=new_current)
            return (
                {
                    "format": "brain.account-operation.complete.reply.v1",
                    "nonce": "1" * 32,
                    "operation_id": request.operation_id,
                    "result_sha256": hashlib.sha256(result.raw).hexdigest(),
                    "completion_record_hash": "9" * 64,
                    "state": "COMMITTED",
                },
                b"DATA ACK seam",
                "1" * 32,
            )

        monkeypatch.setattr(rpc, "_exchange", exchange_data)
        if variant == "no-ack":
            with pytest.raises(HelperHeldError, match="ACK unavailable"):
                await execution.execute(cast("LaunchProfile", profile), request, asyncio.Event())
        else:
            assert (
                await execution.execute(cast("LaunchProfile", profile), request, asyncio.Event())
                is result
            )
        assert not rpc.completed_clean(request, result, helper=helper)
        assert execution.slots.snapshot().total == 1
        assert request.provider_id in execution._debts
        if variant == "newer-claim":
            assert rpc._claims[request.provider_id].current.request.operation_id == "0" * 64
            assert rpc._current[request.provider_id] is rpc._claims[request.provider_id].current
        # Uncertain physical cleanup and Core admission remain distinct facts.
        if variant == "UNCONFIRMED":
            assert helper._held
        if variant == "no-ack":
            assert helper.account_result_bytes(result) == result.raw
        await execution.aclose()
        assert not execution._tasks
        assert not execution._cancels

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("disposition", "cleanup"),
    [
        ("COMPLETED", "COMPLETE"),
        ("CANCELLED", "COMPLETE"),
        ("REFUSED", "NOT_STARTED"),
        ("CANCELLED", "NOT_STARTED"),
    ],
)
def test_only_owned_clean_terminal_relations_survive_exact_native_ack_boundary_data(
    monkeypatch: pytest.MonkeyPatch,
    disposition: str,
    cleanup: str,
) -> None:
    async def exercise() -> None:
        execution, _profile, request, result = _terminal_owner_data(
            monkeypatch, disposition=disposition, cleanup=cleanup
        )
        rpc, helper = execution.current, execution.helper
        assert not rpc.completed_clean(request, result, helper=helper)

        async def exchange_data(
            action: str, _payload: dict[str, object], *, expires_mono_ns: int | None = None
        ) -> tuple[dict[str, object], bytes, str]:
            assert action == "complete"
            assert expires_mono_ns is None
            return (
                {
                    "format": "brain.account-operation.complete.reply.v1",
                    "nonce": "1" * 32,
                    "operation_id": request.operation_id,
                    "result_sha256": hashlib.sha256(result.raw).hexdigest(),
                    "completion_record_hash": "9" * 64,
                    "state": "RETAINED_IDENTICAL",
                },
                b"DATA exact ACK boundary",
                "1" * 32,
            )

        monkeypatch.setattr(rpc, "_exchange", exchange_data)
        await rpc.complete(result, helper=helper)
        assert rpc.completed_clean(request, result, helper=helper)
        assert not rpc.completed_clean(request, replace(result), helper=helper)
        foreign = HelperClient(helper.clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        assert not rpc.completed_clean(request, result, helper=foreign)
        assert not helper._account_results

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("field", "changed"),
    [
        ("disposition", "UNKNOWN"),
        ("effect", "UNKNOWN"),
        ("cleanup", "COMPLETE"),
        ("root_claim_sha256", "6" * 64),
        ("root_claim_id", "5" * 32),
        ("reason", "ACCOUNT_BUSY"),
        ("home_outcome", "UNKNOWN"),
        ("phases", root_terminal()["phases"]),
    ],
)
def test_cancelled_before_effects_codec_exception_keeps_every_other_fence(
    field: str,
    changed: object,
) -> None:
    row = root_terminal()
    row.update(
        disposition="CANCELLED",
        effect="NONE_PROVEN",
        cleanup="NOT_STARTED",
        root_claim_id=None,
        root_claim_sha256=None,
        phases=[],
        reason="CANCELLED",
        home_custody_sha256=None,
        home_outcome="UNCHANGED",
    )
    # New exact relation, DATA only; old codec rejects this same known-answer shape.
    assert wire.terminal(wire.canonical(row), operation(), "4" * 64) == row
    row[field] = changed
    with pytest.raises(wire.AccountProtocolError):
        wire.terminal(wire.canonical(row), operation(), "4" * 64)


def test_late_old_cancel_ack_cannot_replace_newer_operation_revocation_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        execution, _profile, old, _result = _terminal_owner_data(monkeypatch)
        rpc = execution.current
        newer = replace(old, operation_id="0" * 64)
        old_claim = rpc._claims[old.provider_id]
        new_current = replace(old_claim.current, request=newer)
        rpc._current[old.provider_id] = new_current
        rpc._claims[old.provider_id] = replace(old_claim, current=new_current)
        rpc._revoked[old.provider_id] = newer.bytes()

        async def exchange_data(
            action: str, _payload: dict[str, object], *, expires_mono_ns: int | None = None
        ) -> tuple[dict[str, object], bytes, str]:
            assert action == "cancel"
            assert expires_mono_ns is None
            return (
                {
                    "format": "brain.account-operation.cancel.reply.v1",
                    "nonce": "1" * 32,
                    "operation_id": old.operation_id,
                    "state": "RETAINED_REVOKED",
                    "root_cleanup": "NOT_ASSERTED",
                },
                b"DATA late old cancel ACK",
                "1" * 32,
            )

        monkeypatch.setattr(rpc, "_exchange", exchange_data)
        await rpc.cancel(old, "CANCELLED")
        assert rpc.revoked(newer)
        assert not rpc.revoked(old)
        assert rpc._current[old.provider_id] is new_current
        assert rpc._claims[old.provider_id].current is new_current

    asyncio.run(exercise())


# Retained lookup fixtures below are DATA. They prove neither a Root peer nor CLI effects.
def _lookup_history_data() -> dict[str, object]:
    request_data = operation()
    return {
        "format": "brain.account-operation.history.reply.v1",
        "nonce": "0" * 32,
        "operation_id": request_data.operation_id,
        "request": wire.decode(request_data.bytes()),
        "request_sha256": hashlib.sha256(request_data.bytes()).hexdigest(),
        "core_dispatch_claim_sha256": "1" * 64,
        "record_hash": "2" * 64,
        "stage": "UNKNOWN",
        "result": None,
        "result_sha256": None,
    }


def _lookup_root_data() -> dict[str, object]:
    root = root_terminal()
    return {
        "format": "helper.account-operation.lookup.reply.v1",
        "nonce": "0" * 32,
        "request_sha256": hashlib.sha256(operation().bytes()).hexdigest(),
        "core_dispatch_claim_sha256": root["core_dispatch_claim_sha256"],
        "state": "FOUND",
        "root_claim_sha256": root["root_claim_sha256"],
        "terminal_sha256": hashlib.sha256(wire.canonical(root)).hexdigest(),
        "terminal": root,
    }


def test_retained_lookup_data_keeps_original_deadline_and_does_not_grant_clean_custody() -> None:
    row = _lookup_history_data()
    observed = wire.history_reply(wire.canonical(row), "0" * 32, operation().operation_id)
    assert observed == row
    root = _lookup_root_data()
    assert (
        wire.root_lookup_reply(
            wire.canonical(root),
            "0" * 32,
            operation(),
            str(root["core_dispatch_claim_sha256"]),
        )
        == root
    )
    assert operation().expires_mono_ns == wire.MAX_NS
    clock = SystemClock()
    rpc = AccountCoreRpc(clock, frame_timeout_ms=1000)
    helper = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)

    fabricated = OwnedAccountOperationHistory(wire.canonical(row), operation(), wire.MAX_NS)
    with pytest.raises(wire.AccountProtocolError):
        rpc.owned_history(fabricated)
    forged = OwnedRetainedAccountOperationResult(operation(), "1" * 64, b"{}", wire.MAX_NS, 0)
    with pytest.raises(wire.AccountProtocolError):
        helper.retained_result_bytes(forged)
    assert rpc._clean_terminals == {}
    assert helper._account_results == {}


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("nonce", "1" * 32),
        ("operation_id", "b" * 64),
        ("request_sha256", "3" * 64),
        ("stage", "DISPATCH_CLAIMED"),
        ("result_sha256", "4" * 64),
        ("extra", True),
    ],
)
def test_retained_history_data_refuses_mismatched_closed_fields(
    field: str, bad_value: object
) -> None:
    row = _lookup_history_data()
    row[field] = bad_value
    with pytest.raises(wire.AccountProtocolError):
        wire.history_reply(wire.canonical(row), "0" * 32, operation().operation_id)


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("nonce", "1" * 32),
        ("request_sha256", "3" * 64),
        ("core_dispatch_claim_sha256", "8" * 64),
        ("terminal_sha256", "5" * 64),
        ("root_claim_sha256", None),
        ("extra", True),
    ],
)
def test_retained_root_data_refuses_borrowed_or_mutated_terminal(
    field: str, bad_value: object
) -> None:
    row = _lookup_root_data()
    claim = str(row["core_dispatch_claim_sha256"])
    row[field] = bad_value
    with pytest.raises(wire.AccountProtocolError):
        wire.root_lookup_reply(wire.canonical(row), "0" * 32, operation(), claim)


@pytest.mark.parametrize("state", ["ABSENT", "UNRESOLVED"])
def test_retained_nonfound_data_never_fabricates_terminal(state: str) -> None:
    row = _lookup_root_data()
    row.update(state=state, root_claim_sha256=None, terminal_sha256=None, terminal=None)
    assert (
        wire.root_lookup_reply(
            wire.canonical(row),
            "0" * 32,
            operation(),
            str(row["core_dispatch_claim_sha256"]),
        )["terminal"]
        is None
    )
    row["terminal"] = root_terminal()
    with pytest.raises(wire.AccountProtocolError):
        wire.root_lookup_reply(
            wire.canonical(row),
            "0" * 32,
            operation(),
            str(row["core_dispatch_claim_sha256"]),
        )


def _lookup_owners_data() -> tuple[
    ProfileTable, AccountCoreRpc, HelperClient, HelperAccountExecution
]:
    table = profiles()
    clock = SystemClock()
    rpc = AccountCoreRpc(clock, frame_timeout_ms=1000)
    helper = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
    execution = HelperAccountExecution(
        table, SlotPool(table), helper, clock, current=rpc, budgets=rpc
    )
    return table, rpc, helper, execution


@pytest.mark.parametrize("wrong", ["account", "provider", "equal_profile"])
def test_lookup_data_history_cannot_borrow_foreign_profile_or_account(
    wrong: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        table = profiles()
        profile = table.for_peer(1133)
        clock = SystemClock()
        rpc = AccountCoreRpc(clock, frame_timeout_ms=1000)
        helper = HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        pool = SlotPool(table)
        execution = HelperAccountExecution(table, pool, helper, clock, current=rpc, budgets=rpc)
        helper.hold()  # Existing physical hold must survive every metadata refusal.
        root_called = False

        async def history_data(
            operation_id: str, *, deadline_ns: int
        ) -> OwnedAccountOperationHistory:
            assert operation_id == operation().operation_id
            row = _lookup_history_data()
            history_request = (
                operation(provider_id="claude_cli") if wrong == "provider" else operation()
            )
            row["request"] = wire.decode(history_request.bytes())
            result = OwnedAccountOperationHistory(wire.canonical(row), history_request, deadline_ns)
            rpc._history[history_request.provider_id] = result
            return result

        async def forbidden_root(
            request_data: wire.AccountOperationRequest,
            claim_hash: str,
            *,
            deadline_ns: int,
        ) -> OwnedRetainedAccountOperationResult:
            nonlocal root_called
            del request_data, claim_hash, deadline_ns
            root_called = True
            raise AssertionError("foreign metadata must not open Root channel")

        monkeypatch.setattr(rpc, "history", history_data)
        monkeypatch.setattr(helper, "lookup_account_operation", forbidden_root)
        selected = replace(profile) if wrong == "equal_profile" else profile
        account = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1" if wrong == "account" else ACCOUNT
        with pytest.raises((wire.AccountProtocolError, HelperHeldError)):
            await execution.lookup_metadata(
                operation().operation_id, expected_profile=selected, expected_account=account
            )
        assert root_called is False
        assert helper._held is True
        assert helper._account_results == {}
        assert rpc._clean_terminals == {}
        assert rpc._history == {}
        assert pool.snapshot().total == 0
        assert execution._lookup_task is None
        await execution.aclose()

    asyncio.run(run())


def test_lookup_data_cancellation_contains_only_owned_metadata_and_clears_no_physical_hold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        table, rpc, helper, execution = _lookup_owners_data()
        helper.hold()
        entered, retired = asyncio.Event(), asyncio.Event()

        async def blocked(operation_id: str, *, deadline_ns: int) -> OwnedAccountOperationHistory:
            assert operation_id == operation().operation_id
            assert owner_now(rpc.clock) < deadline_ns
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                retired.set()
            raise AssertionError("unreachable DATA barrier")

        monkeypatch.setattr(rpc, "history", blocked)
        task = asyncio.create_task(
            execution.lookup_metadata(
                operation().operation_id,
                expected_profile=table.for_peer(1133),
                expected_account=ACCOUNT,
            )
        )
        try:
            async with asyncio.timeout(3):
                await entered.wait()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            assert retired.is_set()
            assert execution._lookup_task is None
            assert helper._held is True
            assert rpc._clean_terminals == {}
            assert execution._debts == {}
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await execution.aclose()

    asyncio.run(run())


def test_lookup_data_one_frame_deadline_late_complete_is_unknown_and_never_clears_newer_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        table, rpc, helper, execution = _lookup_owners_data()
        old = operation(expires_mono_ns=2)  # Historical expiry is DATA, never renewed for RUN.
        newer = OwnedAccountCurrent(b"{}", operation(account_id="acc_01JABCDEFGHJKMNPQRSTVWXYZ1"))
        rpc._current[old.provider_id] = newer
        helper.hold()
        deadlines: list[int] = []
        terminal = root_terminal()
        claim = str(terminal["core_dispatch_claim_sha256"])
        public = {
            **terminal,
            "format": "brain.account-operation.result.v1",
            "root_terminal_sha256": hashlib.sha256(wire.canonical(terminal)).hexdigest(),
        }

        async def history_data(
            operation_id: str, *, deadline_ns: int
        ) -> OwnedAccountOperationHistory:
            assert operation_id == old.operation_id
            deadlines.append(deadline_ns)
            row = _lookup_history_data()
            row.update(
                request=wire.decode(old.bytes()),
                request_sha256=hashlib.sha256(old.bytes()).hexdigest(),
                core_dispatch_claim_sha256=claim,
            )
            history = OwnedAccountOperationHistory(wire.canonical(row), old, deadline_ns)
            rpc._history[old.provider_id] = history
            return history

        async def root_data(
            request_data: wire.AccountOperationRequest, claim_hash: str, *, deadline_ns: int
        ) -> OwnedRetainedAccountOperationResult:
            assert request_data is old
            assert claim_hash == claim
            deadlines.append(deadline_ns)
            result = OwnedRetainedAccountOperationResult(
                old, claim, wire.canonical(public), deadline_ns, helper._identity_generation
            )
            helper._lookup_results[old.provider_id] = result
            return result

        async def exchange_data(
            action: str, payload: dict[str, object], *, deadline_ns: int
        ) -> tuple[dict[str, object], bytes, str]:
            assert action == "lookup-complete"
            deadlines.append(deadline_ns)
            assert payload["request"] == wire.decode(old.bytes())
            assert payload["result"] == public
            row = {
                "format": "brain.account-operation.lookup-complete.reply.v1",
                "nonce": "0" * 32,
                "operation_id": old.operation_id,
                "request_sha256": hashlib.sha256(old.bytes()).hexdigest(),
                "core_dispatch_claim_sha256": claim,
                "root_claim_sha256": public["root_claim_sha256"],
                "root_terminal_sha256": public["root_terminal_sha256"],
                "result_sha256": hashlib.sha256(wire.canonical(public)).hexdigest(),
                "previous_record_hash": payload["expected_record_hash"],
                "record_hash": "9" * 64,
                "stage": "UNKNOWN",
                "state": "COMMITTED",
            }
            return row, wire.canonical(row), "0" * 32

        monkeypatch.setattr(rpc, "history", history_data)
        monkeypatch.setattr(helper, "lookup_account_operation", root_data)
        monkeypatch.setattr(rpc, "_exchange", exchange_data)
        try:
            metadata = await execution.lookup_metadata(
                old.operation_id, expected_profile=table.for_peer(1133), expected_account=ACCOUNT
            )
            assert wire.decode(metadata.ack.raw)["stage"] == "UNKNOWN"
            assert len(deadlines) == 3
            assert len(set(deadlines)) == 1
            assert metadata.deadline_ns == deadlines[0] > old.expires_mono_ns
            assert rpc._current[old.provider_id] is newer
            assert helper._held is True
            assert helper._account_results == {}
            assert helper._lookup_results == {}
            assert rpc._history == {}
            assert rpc._clean_terminals == {}
            assert execution._debts == {}
        finally:
            await execution.aclose()

    asyncio.run(run())


def test_actual_wrong_native_uid_cannot_obtain_a_lookup_history_receipt() -> None:
    clock = SystemClock()
    rpc = AccountCoreRpc(clock, frame_timeout_ms=1000)
    assert os.getresuid() != (1120, 1120, 1120)
    with pytest.raises(HelperHeldError, match="Core STATUS observation unavailable"):
        asyncio.run(
            rpc.history(operation().operation_id, deadline_ns=owner_now(clock) + 1_000_000_000)
        )
    assert rpc._history == {}
    assert rpc._clean_terminals == {}


def claimed_not_started_terminal(purpose: str, reason: str) -> dict[str, object]:
    """Explicit terminal DATA; no native factory or authority is constructed."""
    return {
        **root_terminal(),
        "purpose": purpose,
        "disposition": "UNKNOWN",
        "effect": "UNKNOWN",
        "cleanup": "NOT_STARTED",
        "reason": reason,
        "phases": [],
        "home_outcome": "UNCHANGED" if purpose == "LOGOUT" else "UNKNOWN",
    }


@pytest.mark.parametrize("purpose", ["LOGOUT", "REMOVE"])
@pytest.mark.parametrize("reason", ["EFFECT_UNKNOWN", "ROOT_IO_REFUSED"])
def test_claimed_not_started_codec_keeps_real_claim_but_no_completion_authority(
    purpose: str, reason: str
) -> None:
    request = operation(purpose=purpose)
    row = claimed_not_started_terminal(purpose, reason)
    assert wire.terminal(wire.canonical(row), request, "4" * 64) == row
    value = {**row, "format": "brain.account-operation.result.v1", "root_terminal_sha256": "8" * 64}
    assert wire.decode_result(wire.canonical(value), request, "4" * 64) == value
    helper = HelperClient(SystemClock(), frame_timeout_ms=1000, cleanup_timeout_ms=1000)
    forged = OwnedAccountOperationResult(request.provider_id, wire.canonical(value))
    with pytest.raises(HelperHeldError, match="actual account operation result owner"):
        helper.account_result_bytes(forged)
    value["root_terminal_sha256"] = None
    with pytest.raises(wire.AccountProtocolError):
        wire.decode_result(wire.canonical(value), request, "4" * 64)


@pytest.mark.parametrize(
    ("purpose", "field", "bad"),
    [
        ("LOGOUT", "home_outcome", "UNKNOWN"),
        ("REMOVE", "home_outcome", "UNCHANGED"),
        ("LOGOUT", "reason", "REQUEST_REPLAYED"),
        ("LOGOUT", "reason", "PROFILE_HELD"),
        ("LOGOUT", "effect", "SIGNED_OUT"),
        ("LOGOUT", "disposition", "COMPLETED"),
        ("LOGOUT", "root_claim_id", None),
        ("LOGOUT", "root_claim_sha256", None),
        ("LOGOUT", "home_custody_sha256", None),
    ],
)
def test_claimed_not_started_codec_refuses_relaxed_neighbor_shapes(
    purpose: str, field: str, bad: object
) -> None:
    row = claimed_not_started_terminal(purpose, "EFFECT_UNKNOWN")
    row[field] = bad
    with pytest.raises(wire.AccountProtocolError):
        wire.terminal(wire.canonical(row), operation(purpose=purpose), "4" * 64)


@pytest.mark.parametrize("reason", ["EFFECT_UNKNOWN", "ROOT_IO_REFUSED"])
def test_claimed_not_started_unknown_ack_keeps_provider_and_result_debt(
    monkeypatch: pytest.MonkeyPatch, reason: str
) -> None:
    """Declared registry/transport DATA seams; UNKNOWN ACK is not clean closure."""

    async def exercise() -> None:
        execution, profile, request, _old = _terminal_owner_data(monkeypatch, disposition="UNKNOWN")
        row = claimed_not_started_terminal("LOGOUT", reason)
        row.update(format="brain.account-operation.result.v1", root_terminal_sha256="8" * 64)
        result = OwnedAccountOperationResult(request.provider_id, wire.canonical(row))
        execution.helper._account_results[request.provider_id] = result
        acknowledgements: list[str] = []

        class SessionData:
            async def wait_complete(self) -> OwnedAccountOperationResult:
                return result

            async def cancel_and_wait(self) -> OwnedAccountOperationResult:
                return result

            async def aclose(self) -> None:
                return None

        async def start_data(*_args: object, **_kwargs: object) -> AccountOperationSession:
            return cast("AccountOperationSession", SessionData())

        async def ack_data(
            action: str, _payload: dict[str, object], *, expires_mono_ns: int | None = None
        ) -> tuple[dict[str, object], bytes, str]:
            assert action == "complete"
            assert expires_mono_ns is None
            assert _payload == {"result": wire.decode(result.raw)}
            acknowledgements.append(action)
            return (
                {
                    "format": "brain.account-operation.complete.reply.v1",
                    "nonce": "1" * 32,
                    "operation_id": request.operation_id,
                    "result_sha256": hashlib.sha256(result.raw).hexdigest(),
                    "completion_record_hash": "9" * 64,
                    "state": "UNKNOWN",
                },
                b"DATA UNKNOWN ACK",
                "1" * 32,
            )

        monkeypatch.setattr(execution.helper, "start_account_operation", start_data)
        monkeypatch.setattr(execution.current, "_exchange", ack_data)
        with pytest.raises(wire.AccountProtocolError):
            await execution.execute(cast("LaunchProfile", profile), request, asyncio.Event())
        assert acknowledgements == ["complete"]
        assert not execution.current.completed_clean(request, result, helper=execution.helper)
        assert execution.slots.snapshot().total == 1
        assert request.provider_id in execution._debts
        assert execution.helper.account_result_bytes(result) == result.raw
        await execution.aclose()
        assert not execution._tasks
        assert not execution._cancels

    asyncio.run(exercise())
