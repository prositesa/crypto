"""Pure protected-policy DATA and real wrong-UID socket refusal; no native role grant.

The synthetic projection decoder is not the fixed native policy publisher/reader.
Native1001/1120 positive composition and actual mounts remain separate acceptance.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import socket
from typing import TYPE_CHECKING, NoReturn

if TYPE_CHECKING:
    from pathlib import Path
from typing import cast

import pytest

from tests.unit.brain.test_account_operation_wire import completed_data, result_data
from tests.unit.brain.test_admin import action, owners
from tests.unit.brain.test_journal import admin
from tests.unit.brain.test_runtime import Channel, connect
from tests.unit.service.test_brain_installation import _projection
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.sys.service import brain_account_operation as operations
from trader.sys.service.brain import _CoreContextIdentityReader
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_account_operation import AccountOperationOwner
from trader.sys.service.brain_installation import (
    InstallationSnapshot,
    InstallationUnavailableError,
    decode_account_operation_policy,
    decode_specs,
)
from trader.sys.service.server import BrainServer
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_records import GENESIS_HASH, AdminVerb, BrainAdminRecord, JournalEntry
from trader_domain.brain_wire import AccountOperationReportV1, AccountOperationResultV1
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import ManualClock


def policy_data() -> tuple[dict[str, object], InstallationSnapshot]:
    projection = _projection()
    raw = canonical_bytes(projection) + b"\n"
    snapshot = InstallationSnapshot(
        raw,
        decode_specs(
            raw,
            now_mono_ns=1000000000,
            boot_id=cast("str", projection["boot_id"]),
            time_namespace=cast("str", projection["time_namespace"]),
            max_age_ms=300000,
        ),
    )
    observation = cast("list[dict[str, object]]", projection["observations"])[0]
    row = {
        key: observation[key]
        for key in (
            "provider_id",
            "runner_uid",
            "cli_uid",
            "cli_version",
            "tree_pin_sha256",
            "tree_sha256",
        )
    }
    row.update(
        purposes=["LOGOUT", "REMOVE"],
        account_operation_timeout_ms=30000,
        logout_registration_sha256="1" * 64,
        verifier_registration_sha256="2" * 64,
    )
    policy = {
        "format": "brain.account-operation.policy-body.v1",
        "release": projection["release"],
        "providers": [row],
    }
    return {
        "format": "brain.account-operation.policy.v1",
        "boot_id": projection["boot_id"],
        "time_namespace": projection["time_namespace"],
        "published_mono_ns": 1000000000,
        "installation_projection_sha256": hashlib.sha256(raw).hexdigest(),
        "policy": policy,
        "policy_sha256": canonical_sha256(policy),
    }, snapshot


def test_policy_digest_is_semantic_not_observation_timestamp_authority() -> None:
    value, snapshot = policy_data()
    digest = decode_account_operation_policy(canonical_bytes(value) + b"\n", snapshot)
    value["published_mono_ns"] = 1000000001
    assert decode_account_operation_policy(canonical_bytes(value) + b"\n", snapshot) == digest
    assert value["policy_sha256"] == digest


@pytest.mark.parametrize("timeout", [True, 0, 300001, "30000"])
def test_approved_policy_data_refuses_invalid_budget_even_with_rehashed_body(
    timeout: object,
) -> None:
    value, snapshot = policy_data()
    policy = cast("dict[str, object]", value["policy"])
    row = cast("list[dict[str, object]]", policy["providers"])[0]
    row["account_operation_timeout_ms"] = timeout
    value["policy_sha256"] = canonical_sha256(policy)
    with pytest.raises(InstallationUnavailableError):
        decode_account_operation_policy(canonical_bytes(value) + b"\n", snapshot)


@pytest.mark.parametrize(
    "key", ["cli_version", "tree_sha256", "runner_uid", "verifier_registration_sha256"]
)
def test_rehashed_desired_policy_cannot_replace_observed_identity_or_missing_registration(
    key: str,
) -> None:
    value, snapshot = policy_data()
    policy = cast("dict[str, object]", value["policy"])
    row = cast("list[dict[str, object]]", policy["providers"])[0]
    row[key] = None if key == "verifier_registration_sha256" else "unobserved"
    value["policy_sha256"] = canonical_sha256(policy)
    with pytest.raises((InstallationUnavailableError, ValueError)):
        decode_account_operation_policy(canonical_bytes(value) + b"\n", snapshot)


def test_decoded_result_cannot_complete_through_wrong_native_peer(tmp_path: Path) -> None:
    assert os.geteuid() != 1120  # official runner's tester role; no patched credentials
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        owner = AccountOperationOwner(runtime, contexts)
        result = AccountOperationResultV1.model_validate(result_data())
        before = journal.replay()
        left, right = socket.socketpair()
        try:
            with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
                owner.complete(left, result, "a" * 32)
        finally:
            left.close()
            right.close()
        assert journal.replay() == before


@pytest.mark.parametrize("damage", ["foreign-entry", "foreign-device", "old-tip"])
def test_actual_journal_rejects_unowned_human_lineage_before_any_intent_or_context(
    damage: str, tmp_path: Path
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        owner = AccountOperationOwner(runtime, contexts)
        owner.recover()
        native = action(AdminVerb.ACCOUNT_SIGNOUT, account="acc_01JABCDEFGHJKMNPQRSTVWXYZ0")
        human = BrainAdminRecord.model_validate(
            {
                **admin(clock).body(),
                "verb": AdminVerb.ACCOUNT_SIGNOUT,
                "device_id": native.device_id,
            },
            strict=True,
        )
        if damage == "foreign-entry":
            ancestor = JournalEntry.seal(GENESIS_HASH, human)
        else:
            ancestor = journal.append(human)
            if damage == "foreign-device":
                native = native.model_copy(update={"device_id": "different-human-device"})
            else:
                journal.append(human)
        before = tuple(entry.line() for entry in journal.replay())
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            owner.prepare(native, ancestor)
        assert tuple(entry.line() for entry in journal.replay()) == before
        assert owner._pending == {}


def test_actual_server_runner_report_data_cannot_create_completion_or_disconnect_owner(
    tmp_path: Path,
) -> None:
    # Existing synthetic runner channel is DATA, not a kernel peer positive witness.
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        session = connect(runtime, Channel(journal))
        contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        owner = AccountOperationOwner(runtime, contexts)
        owner.recover()
        runtime.bind_account_operation_retirement(owner)
        server = BrainServer(runtime, path=tmp_path / "brain.sock", socket_gid=os.getegid())
        data = completed_data()
        data["start_nonce"] = session.hello.start_nonce
        report = AccountOperationReportV1(
            account_operation_version=1,
            action="RESULT",
            result=AccountOperationResultV1.model_validate(data),
        )
        before = tuple(entry.line() for entry in journal.replay())
        server._application(session, report)
        assert tuple(entry.line() for entry in journal.replay()) == before
        assert runtime.runner_session(session.provider_id) is session
        assert owner._pending == {}


@pytest.mark.parametrize("stop", ["detach", "close"])
def test_retirement_failure_is_visible_after_original_runtime_cleanup(
    stop: str, tmp_path: Path
) -> None:
    # Fault injection into a retirement-only port: no completion/approval/native identity is faked.
    class FailedRetirement:
        def retire_provider(self, _provider: object) -> None:
            raise OSError("synthetic retirement failure")

        def observe_runner_report(self, _session: object, _report: object) -> None:
            raise AssertionError("unexpected report")

    with owners(tmp_path) as (_base, _clock, journal, runtime, _files, _admin):
        session = connect(runtime, Channel(journal))
        runtime.bind_account_operation_retirement(FailedRetirement())
        if stop == "detach":
            with pytest.raises(
                RuntimeRefusedError, match="ACCOUNT_OPERATION_RETIREMENT_UNCONFIRMED"
            ):
                runtime.detach(session)
        else:
            with pytest.raises(
                ExceptionGroup, match="ACCOUNT_OPERATION_RETIREMENT_UNCONFIRMED"
            ) as failure:
                asyncio.run(runtime.close())
            assert len(failure.value.exceptions) == 1
            assert isinstance(failure.value.exceptions[0], OSError)
        assert runtime._sessions == {}
        assert not runtime.available


def test_optional_empty_policy_preserves_observed_installation_data() -> None:
    value, snapshot = policy_data()
    policy = cast("dict[str, object]", value["policy"])
    policy["providers"] = []
    value["policy_sha256"] = canonical_sha256(policy)
    original = snapshot.data
    assert (
        decode_account_operation_policy(canonical_bytes(value) + b"\n", snapshot)
        == value["policy_sha256"]
    )
    assert snapshot.data == original
    assert snapshot.specs


def test_optional_owner_construction_is_lazy_and_unexpected_policy_errors_are_not_hidden(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> NoReturn:
        raise AssertionError("unexpected policy producer read")

    monkeypatch.setattr(operations, "account_operation_policy_snapshot", forbidden)
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        owner = AccountOperationOwner(runtime, contexts)
        owner.recover()
        assert owner._recovered
        assert owner._pending == {}
        with pytest.raises(AssertionError, match="unexpected policy producer read"):
            owner.budgets.current(ProviderId.CLAUDE_CLI, "LOGOUT")


def test_same_clock_publication_refuses_rollback_from_original_admission(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, _admin):
        contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        clock.advance_ns(100)
        admitted = clock.monotonic_ns()
        value: dict[str, object] = {"expires_mono_ns": admitted + 30000000000}
        assert contexts._publication_clock(value, admitted) == admitted
        # Same ManualClock object; inject a backing-clock fault, never another clock/SQL result.
        clock._monotonic_ns = admitted - 1
        try:
            with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
                contexts._publication_clock(value, admitted)
        finally:
            clock._monotonic_ns = admitted
        assert contexts.clock is clock
        assert contexts._publication_clock(value, admitted) == admitted


@pytest.mark.parametrize("changed", ["context-clock", "runtime-clock"])
def test_equal_reading_foreign_clock_cannot_replace_captured_operation_domain(
    changed: str, tmp_path: Path
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        owner = AccountOperationOwner(runtime, contexts)
        foreign = ManualClock(clock.now_utc_ns(), clock.monotonic_ns())
        assert foreign is not clock
        assert foreign.monotonic_ns() == clock.monotonic_ns()
        if changed == "context-clock":
            contexts.clock = foreign
        else:
            runtime.clock = foreign
        try:
            with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
                owner.recover()
        finally:
            contexts.clock = clock
            runtime.clock = clock
        owner.recover()
        assert owner._recovered
