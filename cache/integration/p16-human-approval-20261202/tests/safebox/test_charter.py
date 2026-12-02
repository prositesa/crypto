"""SI7 SQLite transaction controls, with explicitly synthetic baseline DATA.

SQL seeds below are NOT an approved/confirmed initial artifact or a human act.
wirepeer's synthetic admitted role tests dispatch only; the separate native-peer
control uses actual kernel uid1012. No HTTP/CSRF/pairing/SMTP/target claim follows.
"""

import hashlib
import json
import sqlite3
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

import pytest

from tests.safebox.gate.test_admission import native_peer
from tests.safebox.gate.wirepeer import lease_for, served
from trader_safebox.consent.charter import (
    PROPOSAL_LIFETIME_NS,
    PROPOSAL_PERIOD_NS,
    CharterError,
    CharterGet,
    CharterProposal,
    CharterStore,
)
from trader_safebox.gate import web
from trader_safebox.gate.admission import AcceptedConnection, Admission, AdmissionError
from trader_safebox.gate.conn import FrameError
from trader_safebox.gate.web import DEVICE_LIFETIME_NS, DeviceError, Devices, cookie_sha, serve_web
from trader_safebox.ledger import Ledger, LedgerError, LedgerKind, LedgerTransaction
from trader_safebox.vault.clock import Clock

COOKIE = "synthetic-device-cookie-no-credential"
BASELINE = b"Synthetic approved-baseline DATA, never production authority.\n"
CHANGED = b"Synthetic proposed rule DATA.\n"
BUNDLE = hashlib.sha256(b"synthetic-artifact-no-real-confirmation").hexdigest()
ZERO = "0" * 64


class FixtureClock:
    def __init__(self) -> None:
        self.value = 2_000_000_000_000_000_000

    def now_utc_ns(self) -> int:
        return self.value

    def monotonic_ns(self) -> int:
        return 0


@dataclass
class State:
    path: Path
    clock: FixtureClock
    ledger: Ledger
    devices: Devices
    store: CharterStore


class _BaselineState(Protocol):
    @property
    def ledger(self) -> Ledger: ...

    @property
    def clock(self) -> Clock: ...


@pytest.fixture
def state(tmp_path: Path) -> Iterator[State]:
    path = tmp_path / "sbox.db"
    clock = FixtureClock()
    ledger = Ledger(path, clock=clock)
    devices = Devices(path)
    devices.add(COOKIE, "synthetic device", clock.value)
    CharterStore.prepare_schema(ledger)
    store = CharterStore(ledger, devices, clock, max_core_bytes=3072)
    try:
        yield State(path, clock, ledger, devices, store)
    finally:
        devices.close()
        ledger.close()


def seed_baseline(state: _BaselineState) -> None:
    """Synthetic persisted facts for transaction tests, not a production init API."""
    digest = hashlib.sha256(BASELINE).hexdigest()
    with state.ledger.transaction() as transaction:
        seq = transaction.record(
            LedgerKind.CHARTER_BASELINE,
            {
                "revision": 1,
                "sha256": digest,
                "parent_sha256": ZERO,
                "approval_id": "fixture_baseline",
                "device_sha256": "",
                "origin": "CONFIRMED_RELEASE",
                "bundle_sha256": BUNDLE,
            },
        )
        transaction.change(
            "INSERT INTO charter_core VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                1,
                BASELINE,
                digest,
                ZERO,
                "fixture_baseline",
                "",
                state.clock.now_utc_ns(),
                seq,
                "CONFIRMED_RELEASE",
                BUNDLE,
            ),
        )


def test_sbox_charter_get_reads_only_the_verified_head(state: State) -> None:
    peer, lease = lease_for("sbox.sock", "core")
    try:
        get = CharterGet(state.store)
        assert get(lease, {}) == {"refused": "CHARTER_UNAVAILABLE"}
        seed_baseline(state)
        assert get(lease, {}) == {
            "type": "charter.digest",
            "format": 1,
            "revision": 1,
            "core_sha256": hashlib.sha256(BASELINE).hexdigest(),
        }
        assert get(lease, {"revision": 1}) is None
    finally:
        lease.close()
        peer.close()


def proposal(state: State) -> CharterProposal:
    seed_baseline(state)
    return state.store.stage(
        CHANGED,
        approval_id="fixture_change",
        expected_revision=1,
        expected_sha256=hashlib.sha256(BASELINE).hexdigest(),
    )


def decision_args(found: CharterProposal, request_id: str = "fixture_request") -> dict[str, object]:
    return {
        "request_id": request_id,
        "approval_id": found.approval_id,
        "content_sha256": found.content_sha256,
        "expected_revision": found.expected_revision,
        "expected_sha256": found.expected_sha256,
    }


@contextmanager
def synthetic_web() -> Iterator[AcceptedConnection]:
    """Existing socketpair fixture; no native authentication or approval evidence."""
    peer, lease = lease_for("web.sock", "sbweb")
    try:
        yield lease
    finally:
        peer.close()
        lease.close()


def snapshot(state: State) -> tuple[tuple[tuple[object, ...], ...], ...]:
    with state.ledger.transaction() as transaction:
        return tuple(
            transaction.rows(statement)
            for statement in (
                "SELECT * FROM charter_core ORDER BY rowid",
                "SELECT * FROM charter_proposal ORDER BY rowid",
                "SELECT * FROM charter_request ORDER BY rowid",
                "SELECT * FROM charter_receipt ORDER BY rowid",
                "SELECT * FROM ledger ORDER BY rowid",
            )
        )


def test_no_baseline_initializer_or_empty_database_fallback(state: State) -> None:
    before = snapshot(state)
    with pytest.raises(CharterError, match="HELD"):
        state.store.read_core()
    with pytest.raises(CharterError, match="HELD"):
        state.store.stage(
            CHANGED, approval_id="no_baseline", expected_revision=1, expected_sha256=ZERO
        )
    assert not hasattr(state.store, "initialize_baseline")
    assert not hasattr(state.store, "human")
    assert snapshot(state) == before


def test_schema_preparation_does_not_repair_an_unknown_schema(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "sbox.db", clock=FixtureClock())
    try:
        with ledger.transaction() as transaction:
            transaction.change("CREATE TABLE charter_core (foreign_field TEXT)")
        with pytest.raises(CharterError, match="HELD"):
            CharterStore.prepare_schema(ledger)
        with ledger.transaction() as transaction:
            assert (
                transaction.rows("SELECT name FROM sqlite_master WHERE name = 'charter_proposal'")
                == ()
            )
            assert transaction.rows(
                "SELECT sql FROM sqlite_master WHERE name = 'charter_core'"
            ) == (("CREATE TABLE charter_core (foreign_field TEXT)",),)
    finally:
        ledger.close()


def test_stored_core_exact_bytes_survive_reopen_and_lost_history_stays_held(state: State) -> None:
    seed_baseline(state)
    other = Ledger(state.path, clock=state.clock)
    try:
        reopened = CharterStore(other, state.devices, state.clock, max_core_bytes=3072)
        assert reopened.read_core() == BASELINE
        assert reopened.history()[0].bundle_sha256 == BUNDLE
        with other.transaction() as transaction:
            transaction.change("DELETE FROM charter_core")
        with pytest.raises(CharterError, match="HELD"):
            reopened.read_core()
        assert other.rows(LedgerKind.CHARTER_BASELINE)
    finally:
        other.close()


def test_actual_kernel_sbweb_uid_lease_can_decide_synthetic_stored_proposal(state: State) -> None:
    """Actual uid/lease plus SQLite; seeded baseline is not approved artifact proof."""
    found = proposal(state)
    admission = Admission("web.sock", peer_auth="uid")
    with native_peer(1012, b"") as (raw, pid), admission.accept(raw) as lease:
        assert (lease.uid, lease.role, lease.pid) == (1012, "sbweb", pid)
        answer = state.store.approve(lease, COOKIE, decision_args(found))
        assert answer["action"] == "APPROVED"
        assert answer["delivery"] == "PENDING"
    assert state.store.read_core() == CHANGED


@pytest.mark.parametrize("identity", [{"uid": 1012, "human": True}, True, None])
def test_body_or_boolean_is_not_a_native_lease(state: State, identity: object) -> None:
    found = proposal(state)
    before = snapshot(state)
    with pytest.raises(AdmissionError):
        state.store.approve(cast("AcceptedConnection", identity), COOKIE, decision_args(found))
    assert snapshot(state) == before


def test_wrong_role_and_closed_lease_cannot_save(state: State) -> None:
    found = proposal(state)
    before = snapshot(state)
    peer, core = lease_for("sbox.sock", "core")
    try:
        with pytest.raises(AdmissionError):
            state.store.approve(core, COOKIE, decision_args(found))
    finally:
        peer.close()
        core.close()
    with synthetic_web() as lease:
        lease.close()
        with pytest.raises(AdmissionError):
            state.store.approve(lease, COOKIE, decision_args(found))
    assert snapshot(state) == before


def test_approval_history_audit_and_pending_receipt_commit_once_and_reopen(state: State) -> None:
    found = proposal(state)
    with synthetic_web() as lease:
        answer = state.store.approve(lease, COOKIE, decision_args(found))
        replay = state.store.approve(lease, COOKIE, decision_args(found))
    assert replay == answer
    assert answer["delivery"] == "PENDING"
    assert state.store.read_core() == CHANGED
    assert len(state.store.history()) == 2
    audits = state.ledger.rows(LedgerKind.CHARTER_APPROVED)
    assert len(audits) == 1
    assert audits[0][1]["device_sha256"] == cookie_sha(COOKIE)
    assert COOKIE not in json.dumps(audits)
    assert state.store.pending_receipts() == (answer,)
    other = Ledger(state.path, clock=state.clock)
    try:
        reopened = CharterStore(other, state.devices, state.clock, max_core_bytes=3072)
        with synthetic_web() as lease:
            assert reopened.approve(lease, COOKIE, decision_args(found)) == answer
            used = reopened.approve(lease, COOKIE, decision_args(found, "different_request"))
        assert used == {"type": "charter.refused", "format": 1, "code": "CONSUMED"}
        assert reopened.pending_receipts() == (answer,)
    finally:
        other.close()


def test_request_id_is_bound_to_content_action_and_actual_device(state: State) -> None:
    found = proposal(state)
    args = decision_args(found)
    with synthetic_web() as lease:
        first = state.store.approve(lease, COOKIE, args)
        assert first["type"] == "charter.receipt"
        assert state.store.reject(lease, COOKIE, args)["code"] == "CONFLICT"
        state.devices.add("other-synthetic-cookie", "second fixture", state.clock.value)
        assert state.store.approve(lease, "other-synthetic-cookie", args)["code"] == "CONFLICT"
    assert len(state.ledger.rows(LedgerKind.CHARTER_APPROVED)) == 1


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("content_sha256", "a" * 64, "CONFLICT"),
        ("expected_sha256", "b" * 64, "CONFLICT"),
        ("expected_revision", 2, "CONFLICT"),
        ("expected_revision", True, "INVALID"),
        ("unexpected", "ignored-authority", "INVALID"),
    ],
)
def test_swapped_or_noncanonical_decision_is_refused(
    state: State, field: str, value: object, code: str
) -> None:
    found = proposal(state)
    args = decision_args(found)
    args[field] = value
    before = snapshot(state)
    with synthetic_web() as lease:
        assert state.store.approve(lease, COOKIE, args) == {
            "type": "charter.refused",
            "format": 1,
            "code": code,
        }
    assert snapshot(state) == before


def test_rejection_consumes_proposal_without_changing_core(state: State) -> None:
    found = proposal(state)
    with synthetic_web() as lease:
        answer = state.store.reject(lease, COOKIE, decision_args(found))
        assert (
            state.store.approve(lease, COOKIE, decision_args(found, "later"))["code"] == "CONSUMED"
        )
    assert answer["action"] == "REJECTED"
    assert answer["delivery"] == "PENDING"
    assert state.store.read_core() == BASELINE
    assert len(state.store.history()) == 1
    assert len(state.ledger.rows(LedgerKind.CHARTER_REJECTED)) == 1


def test_proposal_expiry_is_strict_at_exact_boundary(state: State) -> None:
    found = proposal(state)
    state.clock.value += PROPOSAL_LIFETIME_NS
    before = snapshot(state)
    with synthetic_web() as lease:
        assert state.store.approve(lease, COOKIE, decision_args(found))["code"] == "EXPIRED"
    assert snapshot(state) == before


@pytest.mark.parametrize(("offset", "allowed"), [(-1, True), (0, False), (1, False)])
def test_device_180_day_expiry_exact_boundary(state: State, offset: int, allowed: bool) -> None:
    now = state.clock.value + DEVICE_LIFETIME_NS + offset
    with state.ledger.transaction() as transaction:
        if allowed:
            identity = state.devices.require_in(transaction, COOKIE, now)
            assert identity.expires_ns == state.clock.value + DEVICE_LIFETIME_NS
        else:
            with pytest.raises(DeviceError):
                state.devices.require_in(transaction, COOKIE, now)


def test_revocation_after_earlier_known_check_is_rechecked_inside_transaction(state: State) -> None:
    found = proposal(state)
    assert state.devices.known(COOKIE)
    with state.ledger.transaction() as transaction:
        transaction.change(
            "UPDATE device SET removed_ns = ? WHERE sha = ?",
            (state.clock.value, cookie_sha(COOKIE)),
        )
    before = snapshot(state)
    with synthetic_web() as lease, pytest.raises(DeviceError):
        state.store.approve(lease, COOKIE, decision_args(found))
    assert snapshot(state) == before


def test_device_cannot_authorize_before_pairing_or_on_another_database(
    state: State, tmp_path: Path
) -> None:
    with state.ledger.transaction() as transaction, pytest.raises(DeviceError):
        state.devices.require_in(transaction, COOKIE, state.clock.value - 1)
    foreign = Devices(tmp_path / "foreign.db")
    try:
        foreign.add(COOKIE, "same cookie is not same store", state.clock.value)
        with state.ledger.transaction() as transaction, pytest.raises(DeviceError):
            foreign.require_in(transaction, COOKIE, state.clock.value)
        with (
            pytest.raises(LedgerError, match="identity"),
            state.ledger.transaction(database=tmp_path / "foreign.db"),
        ):
            raise AssertionError("foreign transaction was admitted")
    finally:
        foreign.close()


def test_owned_clock_rollback_does_not_extend_approval_authority(state: State) -> None:
    found = proposal(state)
    state.clock.value -= 1
    with synthetic_web() as lease:
        assert state.store.approve(lease, COOKIE, decision_args(found))["code"] == "CLOCK"
    assert not state.store.pending_receipts()


@pytest.mark.parametrize("phase", ["history", "proposal", "receipt", "request", "commit"])
def test_each_durable_write_or_commit_failure_rolls_back_everything(
    state: State, phase: str
) -> None:
    found = proposal(state)
    before = snapshot(state)
    denied_table = {
        "history": "charter_core",
        "proposal": "charter_proposal",
        "receipt": "charter_receipt",
        "request": "charter_request",
    }.get(phase)

    def authorizer(
        op: int, first: str | None, _second: str | None, _db: str | None, _trigger: str | None
    ) -> int:
        if op in {sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE} and first == denied_table:
            return sqlite3.SQLITE_DENY
        if phase == "commit" and op == sqlite3.SQLITE_TRANSACTION and first == "COMMIT":
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    state.ledger._db.set_authorizer(authorizer)
    try:
        with synthetic_web() as lease:
            assert state.store.approve(lease, COOKIE, decision_args(found)) == {
                "type": "charter.refused",
                "format": 1,
                "code": "HELD",
            }
    finally:
        state.ledger._db.set_authorizer(None)
    assert snapshot(state) == before
    with synthetic_web() as lease:
        assert state.store.approve(lease, COOKIE, decision_args(found))["action"] == "APPROVED"


def test_transaction_refuses_nesting_foreign_thread_escape_and_connection_leak(
    state: State,
) -> None:
    errors: list[type[BaseException]] = []
    with state.ledger.transaction() as transaction:
        with pytest.raises(LedgerError, match="nested"), state.ledger.transaction():
            raise AssertionError("nested transaction was admitted")

        def foreign_thread() -> None:
            try:
                transaction.rows("SELECT seq FROM ledger")
            except LedgerError as error:
                errors.append(type(error))

        thread = threading.Thread(target=foreign_thread)
        thread.start()
        thread.join(5)
        assert not thread.is_alive()
        assert errors == [LedgerError]
        assert not hasattr(transaction, "connection")
        assert isinstance(transaction.rows("SELECT 1"), tuple)
        with pytest.raises(LedgerError, match="active"):
            state.ledger.close()
    with pytest.raises(LedgerError):
        transaction.rows("SELECT 1")


def test_concurrent_ledger_instances_share_one_serialized_chain_appender(state: State) -> None:
    other = Ledger(state.path, clock=state.clock)
    barrier = threading.Barrier(2)
    errors: list[type[BaseException]] = []

    def write(owner: Ledger, label: str) -> None:
        try:
            barrier.wait(timeout=5)
            for index in range(5):
                owner.record(LedgerKind.SECURITY_EVENT, {"fixture": label, "index": index})
        except (LedgerError, sqlite3.Error, threading.BrokenBarrierError) as error:
            errors.append(type(error))

    threads = [
        threading.Thread(target=write, args=(owner, label))
        for owner, label in ((state.ledger, "a"), (other, "b"))
    ]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
            assert not thread.is_alive()
        assert not errors
        state.ledger.verify()
        assert len(state.ledger.rows(LedgerKind.SECURITY_EVENT)) == 10
    finally:
        other.close()


def test_stage_is_idempotent_and_local_weekly_budget_is_not_global_approval_claim(
    state: State,
) -> None:
    found = proposal(state)
    assert (
        state.store.stage(
            CHANGED,
            approval_id=found.approval_id,
            expected_revision=1,
            expected_sha256=found.expected_sha256,
        )
        == found
    )
    with pytest.raises(CharterError, match="CONFLICT"):
        state.store.stage(
            b"swapped",
            approval_id=found.approval_id,
            expected_revision=1,
            expected_sha256=found.expected_sha256,
        )
    with pytest.raises(CharterError, match="BUDGET"):
        state.store.stage(
            CHANGED,
            approval_id="second",
            expected_revision=1,
            expected_sha256=found.expected_sha256,
        )
    state.clock.value += PROPOSAL_PERIOD_NS
    assert (
        state.store.stage(
            CHANGED,
            approval_id="second",
            expected_revision=1,
            expected_sha256=found.expected_sha256,
        ).approval_id
        == "second"
    )
    with state.ledger.transaction() as transaction:
        assert transaction.rows("SELECT name FROM sqlite_master WHERE name = 'approval'") == ()
    assert set(state.store.handlers()) == {"charter.approve", "charter.reject"}
    assert len(state.ledger.rows(LedgerKind.CHARTER_PROPOSED)) == 2


def test_leased_dispatch_preserves_legacy_handler_and_rechecks_revoked_device(state: State) -> None:
    found = proposal(state)

    def legacy(args: Mapping[str, object]) -> Mapping[str, object]:
        return {"legacy_section": args["section"]}

    handler = serve_web(
        {"view": legacy},
        state.devices,
        state.ledger,
        state.clock,
        lease_handlers=state.store.handlers(),
    )
    with served("web.sock", "sbweb", handler) as peer:
        assert peer.ask("view", {"args": {"section": "header"}, "cookie": COOKIE}) == {
            "legacy_section": "header"
        }
        with state.ledger.transaction() as transaction:
            transaction.change(
                "UPDATE device SET removed_ns = ? WHERE sha = ?",
                (state.clock.value, cookie_sha(COOKIE)),
            )
        assert peer.ask("charter.approve", {"args": decision_args(found), "cookie": COOKIE}) == {
            "refused": "DEVICE"
        }
    assert len(state.ledger.rows(LedgerKind.SECURITY_EVENT)) == 1
    assert not state.store.pending_receipts()
    assert state.store.read_core() == BASELINE


def test_dropped_transport_ack_keeps_committed_receipt_and_retry_does_not_apply_twice(
    state: State, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = proposal(state)

    def dropped(lease: AcceptedConnection, _verb: str, _payload: Mapping[str, object]) -> None:
        lease.close()
        raise FrameError("synthetic delivery fault after commit")

    handler = serve_web(
        {}, state.devices, state.ledger, state.clock, lease_handlers=state.store.handlers()
    )
    monkeypatch.setattr(web, "send_answer", dropped)
    with served("web.sock", "sbweb", handler) as peer:
        assert peer.ask("charter.approve", {"args": decision_args(found), "cookie": COOKIE}) is None
    assert state.store.read_core() == CHANGED
    receipts = state.store.pending_receipts()
    assert len(receipts) == 1
    with synthetic_web() as lease:
        assert state.store.approve(lease, COOKIE, decision_args(found)) == receipts[0]
    assert len(state.ledger.rows(LedgerKind.CHARTER_APPROVED)) == 1


def test_stored_core_tamper_is_held_and_original_history_is_not_reinitialized(state: State) -> None:
    seed_baseline(state)
    with state.ledger.transaction() as transaction:
        transaction.change("UPDATE charter_core SET core = ? WHERE revision = 1", (b"tampered",))
    with pytest.raises(CharterError):
        state.store.read_core()
    with state.ledger.transaction() as transaction:
        assert transaction.rows("SELECT core FROM charter_core") == ((b"tampered",),)
    assert len(state.ledger.rows(LedgerKind.CHARTER_BASELINE)) == 1


def test_second_pending_change_cannot_overwrite_a_newer_committed_revision(state: State) -> None:
    first = proposal(state)
    state.clock.value += PROPOSAL_PERIOD_NS
    second = state.store.stage(
        b"Another synthetic proposed change.\n",
        approval_id="second_change",
        expected_revision=first.expected_revision,
        expected_sha256=first.expected_sha256,
    )
    with synthetic_web() as lease:
        assert state.store.approve(lease, COOKIE, decision_args(first))["action"] == "APPROVED"
        before = snapshot(state)
        answer = state.store.approve(lease, COOKIE, decision_args(second, "second_request"))
    assert answer == {"type": "charter.refused", "format": 1, "code": "CONFLICT"}
    assert snapshot(state) == before
    assert state.store.read_core() == CHANGED


def test_device_expiring_during_mutation_rolls_back_before_commit(
    state: State, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = proposal(state)
    before = snapshot(state)
    start = state.clock.value
    readings: list[int] = []

    def advances() -> int:
        value = start if not readings else start + DEVICE_LIFETIME_NS
        readings.append(value)
        return value

    monkeypatch.setattr(state.clock, "now_utc_ns", advances)
    with synthetic_web() as lease, pytest.raises(DeviceError):
        state.store.approve(lease, COOKIE, decision_args(found))
    assert len(readings) >= 3  # Initial check, actual chain append, final check.
    assert snapshot(state) == before


def test_clock_rollback_after_actual_audit_append_rolls_back_all_state(
    state: State, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = proposal(state)
    before = snapshot(state)
    start = state.clock.value
    readings: list[int] = []

    def rolls_back() -> int:
        value = start if not readings else start + (2 if len(readings) == 1 else 1)
        readings.append(value)
        return value

    monkeypatch.setattr(state.clock, "now_utc_ns", rolls_back)
    with synthetic_web() as lease:
        assert state.store.approve(lease, COOKIE, decision_args(found))["code"] == "CLOCK"
    assert len(readings) >= 3
    assert snapshot(state) == before


def test_receipt_replay_and_outbox_reject_metadata_swapped_after_commit(state: State) -> None:
    found = proposal(state)
    with synthetic_web() as lease:
        answer = dict(state.store.approve(lease, COOKIE, decision_args(found)))
    answer["core_sha256"] = "a" * 64
    changed = json.dumps(answer, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    with state.ledger.transaction() as transaction:
        transaction.change("UPDATE charter_request SET response = ?", (changed,))
        transaction.change("UPDATE charter_receipt SET payload = ?", (changed,))
    with synthetic_web() as lease:
        assert state.store.approve(lease, COOKIE, decision_args(found))["code"] == "HELD"
    with pytest.raises(CharterError, match="HELD"):
        state.store.pending_receipts()
    assert state.store.read_core() == CHANGED
    assert len(state.ledger.rows(LedgerKind.CHARTER_APPROVED)) == 1


@pytest.mark.parametrize("core", [b"", b"\xff", b"nul\x00rule", b"x" * 3073])
def test_proposal_bytes_respect_exact_utf8_and_explicit_human_budget(
    state: State, core: bytes
) -> None:
    seed_baseline(state)
    before = snapshot(state)
    with pytest.raises(CharterError, match="INVALID"):
        state.store.stage(
            core,
            approval_id="invalid_bytes",
            expected_revision=1,
            expected_sha256=hashlib.sha256(BASELINE).hexdigest(),
        )
    assert snapshot(state) == before


def test_durable_transaction_cannot_silently_use_normal_or_disabled_sync(state: State) -> None:
    state.ledger._db.execute("PRAGMA synchronous=OFF")
    try:
        with pytest.raises(LedgerError, match="durable"), state.ledger.transaction():
            raise AssertionError("non-durable transaction was admitted")
    finally:
        state.ledger._db.execute("PRAGMA synchronous=FULL")
    with state.ledger.transaction() as transaction:
        assert transaction.rows("SELECT 1") == ((1,),)


def advance_after_actual_approval_append(
    state: State, target_ns: int, monkeypatch: pytest.MonkeyPatch
) -> list[int]:
    """Run the real SQLite appender first; only then advance the owned test clock."""
    native_append = state.ledger.append_in
    appended: list[int] = []

    def crosses_deadline(
        transaction: LedgerTransaction, kind: str, fields: Mapping[str, str | int | bool]
    ) -> int:
        seq = native_append(transaction, kind, fields)
        if kind == LedgerKind.CHARTER_APPROVED:
            assert transaction.rows("SELECT kind FROM ledger WHERE seq = ?", (seq,)) == (
                (LedgerKind.CHARTER_APPROVED.value,),
            )
            appended.append(seq)
            state.clock.value = target_ns
        return seq

    monkeypatch.setattr(state.ledger, "append_in", crosses_deadline)
    return appended


def test_proposal_expiring_after_actual_audit_append_rolls_back_everything(
    state: State, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = proposal(state)
    assert found.expires_ns < state.clock.value + DEVICE_LIFETIME_NS
    before = snapshot(state)
    appended = advance_after_actual_approval_append(state, found.expires_ns, monkeypatch)
    with synthetic_web() as lease:
        answer = state.store.approve(lease, COOKIE, decision_args(found))
    assert appended  # The actual new audit row existed inside the transaction.
    assert answer == {"type": "charter.refused", "format": 1, "code": "EXPIRED"}
    assert snapshot(state) == before
    assert state.store.read_core() == BASELINE
    assert state.store.pending_receipts() == ()


def test_last_nanosecond_commit_and_committed_replay_after_proposal_expiry_are_valid(
    state: State, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = proposal(state)
    assert found.expires_ns < state.clock.value + DEVICE_LIFETIME_NS
    appended = advance_after_actual_approval_append(state, found.expires_ns - 1, monkeypatch)
    with synthetic_web() as lease:
        answer = state.store.approve(lease, COOKIE, decision_args(found))
        assert appended
        assert answer["type"] == "charter.receipt"
        assert answer["action"] == "APPROVED"
        assert answer["delivery"] == "PENDING"
        state.clock.value = found.expires_ns
        assert state.store.approve(lease, COOKIE, decision_args(found)) == answer
    assert state.store.read_core() == CHANGED
    assert state.store.pending_receipts() == (answer,)
    assert len(state.ledger.rows(LedgerKind.CHARTER_APPROVED)) == 1
