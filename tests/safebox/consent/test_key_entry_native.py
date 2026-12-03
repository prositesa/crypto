"""Native original Vault/Ledger component controls with synthetic fixtures only.

The existing socketpair lease fixture exercises the real AcceptedConnection and
Devices transaction path. It is not proof of a real paired HUMAN action or UID
admission. These controls do not replace the complete TLS/read/private-auth/
handoff acceptance train. No production account or credential is read.
"""

from __future__ import annotations

import base64
import json
import secrets
import threading
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING, cast
from urllib.parse import parse_qsl

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from scripts import linux_uid_peer_fixture as uid_fixture

from tests.safebox.consent.support import Book, book, build
from tests.safebox.consent.test_permission_identity import (
    COOKIE,
    UID_A,
    _approval_worker,
    _bind_identity,
    _bybit_read,
    _paired_acts,
)
from tests.safebox.gate.fakes import BOOT_A, FakeClock, known_clocks
from tests.safebox.gate.loopback import Certs, HttpsFake, Seen, WsFake, json_answer
from tests.safebox.gate.test_candidate_key_io import certs, composed_io
from tests.safebox.guard.fakes import FakeGuardReader
from tests.safebox.guard.support import rig
from tests.safebox.guard.test_shell import world as shell_world
from tests.safebox.vault.test_writer_runtime import World, world
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox import sbx
from trader_safebox.consent import ceilings as ceiling_owner
from trader_safebox.consent.acts import ConsentActs, numbers_answer
from trader_safebox.consent.key_entry import KeyEntry, KeyEntryInputs
from trader_safebox.consent.live import ActRefusedError
from trader_safebox.consent.permissions import (
    Outcome,
    PermissionBook,
    check_activation_permissions,
    classify,
)
from trader_safebox.gate.admission import AcceptedConnection, AdmissionError
from trader_safebox.gate.http import Origins
from trader_safebox.gate.journal import Journal
from trader_safebox.gate.relay import Relay
from trader_safebox.gate.senders import VaultKeys
from trader_safebox.gate.server import Listener, protect
from trader_safebox.gate.stops import Stops, UnstableLatch
from trader_safebox.gate.venueio import VenueIo
from trader_safebox.gate.web import (
    DEVICE_LIFETIME_NS,
    DeviceError,
    DeviceIdentity,
    Devices,
    WebActs,
    serve_web,
)
from trader_safebox.gate.weight import WeightBook
from trader_safebox.guard.backstops import SqliteStars
from trader_safebox.guard.money import Side
from trader_safebox.guard.shell import (
    GuardConfig,
    GuardShell,
    ReadAnswer,
    ShellParts,
    _key_reducing_order,
    compose_guard,
)
from trader_safebox.guard.view import PositionRead
from trader_safebox.ledger import LedgerKind
from trader_safebox.vault.errors import KeyMismatchError, VaultGenerationChangedError
from trader_safebox.vault.keys import KeyAlgorithm, KeyManager, SigningKey
from trader_safebox.vault.scrub import Masker
from trader_safebox.wire import MarginMode, PermissionState, Venue

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping
    from pathlib import Path

    from websockets.sync.server import ServerConnection

    from trader_safebox.gate.web import LeaseWebHandler
    from trader_safebox.ledger import LedgerRow, LedgerTransaction, LedgerTx
    from trader_safebox.vault.filevault import CommitReceipt
    from trader_safebox.vault.prepared import PreparedKeySource

__all__ = ("certs", "world")
BY = Venue.BYBIT
MESSAGE = b"DECLARED_NATIVE_KEY_PUBLICATION_CONTROL"
OLD_ID = "synthetic-active-bybit-key-id"
NEW_ID = "synthetic-candidate-bybit-key-id"
MASKED = "sy...id"


@dataclass
class Native:
    book: Book
    manager: KeyManager
    keys: VaultKeys
    source: PreparedKeySource
    old: SigningKey
    lease: AcceptedConnection
    devices: Devices
    permissions: PermissionBook

    def intent(self, *, first: bool = False) -> LedgerRow:
        return self.book.consent.key_activation_intent(
            BY,
            identity=f"account:{UID_A}",
            first=first,
            masked_key=MASKED,
            expected_generation=self.manager.generation(),
            lease=self.lease,
            cookie=COOKIE,
            devices=self.devices,
        )

    def publish(self, intent: LedgerRow) -> CommitReceipt:
        holder = self.source.key(BY)
        assert holder is not None
        return self.manager.publish_activation(
            "bybit",
            holder,
            intent_sha256=intent.sha256,
            expected_generation=self.manager.generation(),
        )


@contextmanager
def native(world: World, directory: Path) -> Iterator[Native]:
    directory.mkdir()
    manager = KeyManager(world.vault, world.clock)
    manager.generate("bybit")
    manager.set_api_key_id("bybit", OLD_ID)
    keys = VaultKeys(manager)
    old = keys.key(BY)
    assert isinstance(old, SigningKey)
    manager.generate("bybit", staged=True)
    manager.set_api_key_id("bybit", NEW_ID, staged=True)
    source = keys.prepare_staged(BY)
    assert source is not None
    try:
        with book(directory) as b, _paired_acts(b) as (acts, lease, devices):
            permissions = _bind_identity(b)
            assert acts.account_approve(
                lease, COOKIE, {"v": BY.value, "fingerprint": f"account:{UID_A}"}
            ) == {"v": BY.value, "approved": True}
            yield Native(b, manager, keys, source, old, lease, devices, permissions)
    finally:
        source.close()
        keys.drop(BY)


def _public(manager: KeyManager, *, staged: bool = False) -> Ed25519PublicKey:
    key = load_pem_public_key(manager.public_key("bybit", staged=staged).public_key_pem.encode())
    assert isinstance(key, Ed25519PublicKey)
    return key


def test_native_intent_publication_ack_cleanup_preserves_old_ram(
    world: World, tmp_path: Path
) -> None:
    with native(world, tmp_path / "consent") as n:
        old_public = _public(n.manager)
        new_public = _public(n.manager, staged=True)
        original_approvals = n.book.ledger.rows(LedgerKind.APPROVAL_DECIDED)
        intent = n.intent()
        assert n.book.outbox_ids() == ["RECEIPT_APPROVAL"]
        publication = n.publish(intent)
        assert publication.committed
        assert n.manager.pending_activation("bybit") == intent.sha256
        assert n.manager.active_kind("bybit") == "ASYMMETRIC"
        assert n.keys.key(BY) is n.old
        old_public.verify(n.old.sign(MESSAGE), MESSAGE)
        # A fresh loader may not use the new account while the native relation is unresolved.
        restart_keys = VaultKeys(n.manager)
        try:
            assert restart_keys.key(BY) is None
        finally:
            restart_keys.drop(BY)
        # Equal native DATA is not an origin/identity fence.
        copied = replace(intent, fields=dict(intent.fields))
        ack = n.book.consent.key_activation_ack(
            BY,
            copied,
            replace(publication),
            lease=n.lease,
            cookie=COOKIE,
            devices=n.devices,
        )
        assert ack.fields["intent_sha256"] == intent.sha256
        assert n.book.outbox_ids() == ["RECEIPT_APPROVAL", "RECEIPT_KEY"]
        assert n.book.ledger.rows(LedgerKind.APPROVAL_DECIDED) == original_approvals
        n.manager.finish_activation(
            "bybit",
            intent_sha256=intent.sha256,
            expected_generation=publication.generation,
        )
        assert n.manager.pending_activation("bybit") is None
        assert not any(name.endswith("_next") for name in world.vault.names("key_bybit_"))
        # Encrypted old slots retired after real ACK; old RAM belongs to physical IO until its join.
        old_public.verify(n.old.sign(MESSAGE), MESSAGE)
        fresh = n.manager.signer("bybit")
        try:
            assert fresh.load_generation == world.vault.generation()
            new_public.verify(fresh.sign(MESSAGE), MESSAGE)
        finally:
            fresh.close()
        n.book.ledger.verify()


def test_same_signed_uid_renewal_requires_no_new_human_approval(
    world: World, tmp_path: Path
) -> None:
    with native(world, tmp_path / "consent") as n:
        before = n.book.ledger.rows(LedgerKind.APPROVAL_DECIDED)
        n.permissions.offer_candidate(BY, _bybit_read(UID_A, "b" * 64), n.book.clock.monotonic_ns())
        assert n.book.consent.account_change(BY) is None
        intent = n.intent()
        assert intent.fields["identity"] == f"account:{UID_A}"
        assert n.book.ledger.rows(LedgerKind.APPROVAL_DECIDED) == before


def test_changed_signed_uid_stays_unapproved_and_does_not_publish(
    world: World, tmp_path: Path
) -> None:
    with native(world, tmp_path / "consent") as n:
        n.permissions.offer_candidate(BY, _bybit_read(UID_A + 1), n.book.clock.monotonic_ns())
        generation = n.manager.generation()
        with pytest.raises(ActRefusedError):
            n.book.consent.key_activation_intent(
                BY,
                identity=f"account:{UID_A + 1}",
                first=False,
                masked_key=MASKED,
                expected_generation=generation,
                lease=n.lease,
                cookie=COOKIE,
                devices=n.devices,
            )
        assert n.manager.generation() == generation
        assert n.manager.pending_activation("bybit") is None


def test_original_cas_rejects_stale_prepared_holder_without_publication(
    world: World, tmp_path: Path
) -> None:
    with native(world, tmp_path / "consent") as n:
        intent = n.intent()
        world.store("unrelated_public_test_entry", b"DECLARED_PUBLIC_NON_CREDENTIAL")
        generation = n.manager.generation()
        with pytest.raises(KeyMismatchError, match="checked key changed"):
            n.publish(intent)
        assert n.manager.generation() == generation
        assert n.manager.pending_activation("bybit") is None
        assert n.keys.key(BY) is n.old
        holder = n.source.key(BY)
        assert holder is not None
        with pytest.raises(VaultGenerationChangedError):
            n.manager.publish_activation(
                "bybit", holder, intent_sha256=intent.sha256, expected_generation=generation - 1
            )


@pytest.mark.parametrize("expired", [False, True])
def test_revoked_or_expired_native_device_cannot_commit_ack(
    world: World, tmp_path: Path, expired: bool
) -> None:
    with native(world, tmp_path / "consent") as n:
        intent = n.intent()
        publication = n.publish(intent)
        if expired:
            n.book.clock.advance(DEVICE_LIFETIME_NS)
            n.permissions.observe(BY, _bybit_read(UID_A), n.book.clock.monotonic_ns())
        else:
            device_id = n.devices.listing(n.book.clock.now_utc_ns())[0]["id"]
            assert type(device_id) is int
            assert n.devices.remove(device_id, n.book.clock.now_utc_ns())
        with pytest.raises(DeviceError):
            n.book.consent.key_activation_ack(
                BY, intent, publication, lease=n.lease, cookie=COOKIE, devices=n.devices
            )
        assert n.book.consent.key_activation_acknowledged(intent) is None
        assert n.manager.pending_activation("bybit") == intent.sha256
        assert n.book.outbox_ids() == ["RECEIPT_APPROVAL"]
        assert n.keys.key(BY) is n.old


def test_closed_actual_lease_cannot_commit_native_intent(world: World, tmp_path: Path) -> None:
    with native(world, tmp_path / "consent") as n:
        n.lease.close()
        with pytest.raises(AdmissionError):
            n.intent()
        assert n.book.consent.key_activation_latest(BY) is None
        assert n.manager.pending_activation("bybit") is None


def test_pending_original_book_blocks_entries_without_rewriting_active_observation() -> None:
    permissions = PermissionBook.boot({BY: True}, 0)
    read = _bybit_read(UID_A)
    permissions.baseline(BY, f"account:{UID_A}")
    permissions.observe(BY, read, 1)
    assert permissions.state(BY, 1) is PermissionState.OFF
    permissions.offer_candidate(BY, read, 2)
    permissions.begin_activation(BY, 2)
    assert permissions.state(BY, 2) is PermissionState.UNKNOWN
    assert not permissions.approved(BY)
    permissions.abort_activation(BY)
    assert permissions.state(BY, 2) is PermissionState.OFF
    assert permissions.approved(BY)


def test_native_bad_bool_data_does_not_create_intent(world: World, tmp_path: Path) -> None:
    with native(world, tmp_path / "consent") as n:
        with pytest.raises(ActRefusedError):
            n.intent(first=cast("bool", 1))
        assert n.book.consent.key_activation_latest(BY) is None


def test_ack_transaction_failure_rolls_back_switch_mail_and_ack_but_not_native_publication(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with native(world, tmp_path / "consent") as n:
        intent = n.intent()
        publication = n.publish(intent)
        switch = n.book.consent.venues.record(BY)
        original = n.book.consent.outbox.queue

        def fail_after_insert(
            tx: LedgerTx | LedgerTransaction,
            template_id: str,
            fields: Mapping[str, object],
            *,
            also_to: str = "",
        ) -> int:
            original(tx, template_id, fields, also_to=also_to)
            raise OSError("DECLARED_SYNTHETIC_ACK_FAILURE")

        monkeypatch.setattr(n.book.consent.outbox, "queue", fail_after_insert)
        with pytest.raises(OSError, match="DECLARED_SYNTHETIC_ACK_FAILURE"):
            n.book.consent.key_activation_ack(
                BY,
                intent,
                publication,
                lease=n.lease,
                cookie=COOKIE,
                devices=n.devices,
            )
        assert n.book.consent.venues.record(BY) == switch
        assert n.book.consent.key_activation_acknowledged(intent) is None
        assert n.book.outbox_ids() == ["RECEIPT_APPROVAL"]
        assert n.manager.pending_activation("bybit") == intent.sha256
        assert "key_bybit_private_next" in world.vault.names("key_bybit_")
        n.book.ledger.verify()


def test_original_g2_off_does_not_prove_connect_time_trading_permission() -> None:
    document = {
        "retCode": 0,
        "result": {
            "userID": UID_A,
            "ips": ["84.8.101.215"],
            "readOnly": 1,
            "permissions": {"ContractTrade": ["Order", "Position"]},
        },
    }
    body = json.dumps(document).encode()
    assert classify(BY, 200, body).outcome is Outcome.OFF
    checked = check_activation_permissions(BY, 200, body, now_ns=1)
    assert checked.problems == ("TRADING_PERMISSION_REQUIRED",)
    result = document["result"]
    assert isinstance(result, dict)
    result["readOnly"] = 0
    accepted = check_activation_permissions(BY, 200, json.dumps(document).encode(), now_ns=1)
    assert accepted.problems == ()
    assert accepted.reported_expiry is None


@contextmanager
def intake_actor(n: Native) -> Iterator[KeyEntry]:
    """Real actor and native custody; no exchange IO is needed for intake policy controls."""
    components = sbx.default_seams()
    weights = WeightBook()
    io = VenueIo(
        keys=None,
        dispatcher=components.dispatcher,
        probe=components.probe,
        origins=Origins(),
        context=None,
        weights=weights,
        relay=Relay(),
        events=n.book.ledger,
        clock=n.book.clock,
    )
    actor = KeyEntry(
        manager=n.manager,
        keys=n.keys,
        io=io,
        consent=n.book.consent,
        ledger=n.book.ledger,
        devices=n.devices,
        shell=shell_world().shell,
        clocks=known_clocks(n.book.clock),
        weights=weights,
        clock=n.book.clock,
        inputs=KeyEntryInputs(
            Masker(),
            FUNCTIONAL_JOURNAL_WAIT_MS,
            FUNCTIONAL_JOURNAL_WAIT_MS,
        ),
    )
    try:
        yield actor
    finally:
        actor.drain()
        io.stop()
        actor.close()


def test_intake_births_share_one_real_device_window_across_modes(
    world: World, tmp_path: Path
) -> None:
    with native(world, tmp_path / "consent") as n, intake_actor(n) as actor:
        handlers = actor.handlers()
        generated = handlers["key.generate"](n.lease, COOKIE, {"v": Venue.BINANCE.value})
        assert generated is not None
        assert "public_key" in generated
        for _ in range(4):
            opened = handlers["key.begin"](
                n.lease, COOKIE, {"v": BY.value, "mode": "SEALED", "purpose": "RENEW"}
            )
            assert opened is not None
            assert "intake" in opened
        assert handlers["key.begin"](
            n.lease, COOKIE, {"v": BY.value, "mode": "SEALED", "purpose": "RENEW"}
        ) == {"refused": "KEY_INTAKE_RATE"}
        # SEALED TTL does not expire the separate original generated staged pair.
        n.book.clock.advance(600_000_000_000)
        assert handlers["key.submit"](
            n.lease, COOKIE, {"v": Venue.BINANCE.value, "key_id": NEW_ID}
        ) == {"v": Venue.BINANCE.value, "job": "PREPARED"}


def test_public_submit_failures_lock_an_already_open_stage_and_expire_normally(
    world: World, tmp_path: Path
) -> None:
    with native(world, tmp_path / "consent") as n, intake_actor(n) as actor:
        handlers = actor.handlers()
        assert handlers["key.generate"](n.lease, COOKIE, {"v": Venue.BINANCE.value})
        for _ in range(5):
            assert handlers["key.submit"](
                n.lease, COOKIE, {"v": Venue.BINANCE.value, "key_id": ""}
            ) == {"refused": "NATIVE_KEY_OPERATION_FAILED"}
        locked_generation = n.manager.generation()
        assert handlers["key.submit"](
            n.lease, COOKIE, {"v": Venue.BINANCE.value, "key_id": NEW_ID}
        ) == {"refused": "KEY_INTAKE_LOCKED"}
        assert n.manager.generation() == locked_generation
        n.book.clock.advance(900_000_000_000)
        assert handlers["key.submit"](
            n.lease, COOKIE, {"v": Venue.BINANCE.value, "key_id": NEW_ID}
        ) == {"v": Venue.BINANCE.value, "job": "PREPARED"}


def test_failed_sealed_submit_locks_an_already_open_native_intake(
    world: World, tmp_path: Path
) -> None:
    with native(world, tmp_path / "consent") as n, intake_actor(n) as actor:
        handlers = actor.handlers()
        for _ in range(5):
            opened = handlers["key.begin"](
                n.lease, COOKIE, {"v": BY.value, "mode": "SEALED", "purpose": "RENEW"}
            )
            assert opened is not None
            offer = opened["intake"]
            assert isinstance(offer, dict)
            reply = handlers["key.submit"](
                n.lease,
                COOKIE,
                {"v": BY.value, "intake_id": offer["intake_id"], "envelope": "INVALID"},
            )
            assert reply in (
                {"refused": "NATIVE_KEY_OPERATION_FAILED"},
                {"refused": "KEY_INTAKE_REFUSED"},
            )
        assert handlers["key.submit"](
            n.lease, COOKIE, {"v": BY.value, "intake_id": "declared", "envelope": "INVALID"}
        ) == {"refused": "KEY_INTAKE_LOCKED"}


class KeyControlReader(FakeGuardReader):
    def read(self, venue: Venue, row: object) -> ReadAnswer | None:
        path = getattr(row, "path", "")
        replies = {
            "/fapi/v1/openOrders": [],
            "/fapi/v1/positionSide/dual": {"dualSidePosition": False},
            "/fapi/v1/multiAssetsMargin": {"multiAssetsMargin": False},
        }
        if path in replies:
            self.paths.append(path)
            return ReadAnswer(200, json.dumps(replies[path]).encode())
        return super().read(venue, row)


@pytest.mark.parametrize(
    ("whole", "reduce_only", "entry"),
    [(False, False, True), (True, False, False), (False, True, False)],
)
def test_flat_full_check_distinguishes_native_algo_entry_from_whole_or_reduce_protection(
    whole: bool, reduce_only: bool, entry: bool
) -> None:
    w = shell_world()
    account = w.rig.fakes[Venue.BINANCE]
    account.open_stops.append(
        {
            "clientAlgoId": "declared-external-conditional",
            "symbol": "BTCUSDT",
            "side": "SELL",
            "orderType": "STOP_MARKET",
            "triggerPrice": "99",
            "workingType": "MARK_PRICE",
            "closePosition": whole,
            "reduceOnly": reduce_only,
            "quantity": "0.5",
            "priceProtect": False,
            "positionSide": "BOTH",
            "algoId": 11,
            "algoStatus": "NEW",
            "actualOrderId": "",
            "timeInForce": "GTC",
        }
    )
    clock = FakeClock()
    result = w.shell.check_key_candidate(
        Venue.BINANCE,
        KeyControlReader(account),
        clock=clock,
        deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
    )
    # Full native parsing runs; unrelated missing component facts remain explicit.
    assert ("CANDIDATE_ENTRY_OPEN" in result.problems) is entry
    assert "CANDIDATE_PROTECTION_UNPROVEN" not in result.problems


def test_legacy_binance_whole_close_uses_original_codec_and_fresh_position_side() -> None:
    row: dict[str, object] = {
        "symbol": "BTCUSDT",
        "side": "SELL",
        "type": "STOP_MARKET",
        "stopPrice": "99",
        "workingType": "MARK_PRICE",
        "closePosition": True,
        "reduceOnly": False,
        "positionSide": "BOTH",
        "quantity": "0",
        "clientOrderId": "declared-external-protection",
    }
    long = PositionRead(
        symbol="BTCUSDT",
        side=Side.LONG,
        qty=Decimal("0.5"),
        entry=Decimal(100),
        liquidation=Decimal(90),
        margin_usd=Decimal(5),
        leverage=10,
        margin_mode=MarginMode.ISOLATED,
    )
    assert _key_reducing_order(Venue.BINANCE, row, ())
    assert _key_reducing_order(Venue.BINANCE, row, (long,))
    assert not _key_reducing_order(Venue.BINANCE, row, (replace(long, side=Side.SHORT),))
    assert not _key_reducing_order(Venue.BINANCE, {**row, "closePosition": False}, ())


def test_native_generate_selects_original_venue_signer_algorithm(
    world: World, tmp_path: Path
) -> None:
    with native(world, tmp_path / "consent") as n, intake_actor(n) as actor:
        # This algorithm control starts without the fixture's unrelated staged pair.
        # Retire its actual holder before the original native staged-only cancellation.
        n.source.close()
        n.manager.discard_candidate("bybit", expected_generation=n.manager.generation())
        generated = actor.handlers()["key.generate"](n.lease, COOKIE, {"v": BY.value})
        assert generated is not None
        assert "public_key" in generated
        assert n.manager.public_key("bybit", staged=True).algorithm is KeyAlgorithm.RSA_2048
        generated = actor.handlers()["key.generate"](n.lease, COOKIE, {"v": Venue.BINANCE.value})
        assert generated is not None
        assert n.manager.public_key("binance", staged=True).algorithm is KeyAlgorithm.ED25519


class NativeBybitWs(WsFake):
    """The existing real TLS/ACK server, verifying the actual original RSA signature."""

    def __init__(self, certs: Certs, public: list[RSAPublicKey]) -> None:
        self.public = public
        super().__init__(certs, BY)

    def _logon(self, connection: ServerConnection) -> bool:
        auth = self._recv(connection)
        identifier, expires, signature = auth["args"]
        assert identifier == uid_fixture.FN16_KEY_ID
        assert type(expires) is int
        self.public[0].verify(
            base64.b64decode(signature, validate=True),
            ("GET/realtime" + str(expires)).encode("ascii"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        connection.send(json.dumps({"success": True, "op": "auth", "conn_id": "fn16"}))
        subscribe = self._recv(connection)
        assert subscribe["op"] == "subscribe"
        connection.send(
            json.dumps(
                {
                    "success": True,
                    "ret_msg": "",
                    "conn_id": "fn16",
                    "req_id": "",
                    "op": "subscribe",
                }
            )
        )
        return True


@dataclass
class NativeClient:
    book: Book
    manager: KeyManager
    keys: VaultKeys
    actor: KeyEntry
    devices: Devices
    shell: GuardShell
    client: uid_fixture.Fn16SboxLink
    public: list[RSAPublicKey]
    blocked: threading.Event
    release: threading.Event
    pause_next: threading.Event
    calls: list[tuple[str, int, int]]

    def prepare(self) -> None:
        generated = self.client.action("generate")
        assert generated is not None
        public = load_pem_public_key(
            self.manager.public_key("bybit", staged=True).public_key_pem.encode()
        )
        assert isinstance(public, RSAPublicKey)
        self.public[:] = [public]
        assert self.client.action("submit") == {"v": BY.value, "job": "PREPARED"}
        assert self.client.action("check") == {"v": BY.value, "job": "CHECKING"}
        candidate = self.actor._candidates[BY]  # Observe the actual owned job, no invented result.
        assert candidate.done.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert candidate.error is None
        assert candidate.check is not None
        assert candidate.check.problems == ()
        shown = self.client.action("view")
        assert shown is not None
        assert shown["job"] == "CHECKED"


@dataclass
class _NativeClientOwners:
    """Actual partial-born fixture owners; no debt is converted into retirement."""

    book: Book
    keys: VaultKeys | None = None
    server: HttpsFake | None = None
    ws: NativeBybitWs | None = None
    io: VenueIo | None = None
    journal: Journal | None = None
    shell: GuardShell | None = None
    devices: Devices | None = None
    actor: KeyEntry | None = None
    listener: Listener | None = None
    client: uid_fixture.Fn16SboxLink | None = None
    release: threading.Event | None = None

    def _stop_shell(self) -> None:
        shell = self.shell
        if shell is None:
            return
        shell_thread = shell._thread
        market = shell.market
        errors: list[BaseException] = []
        try:
            if shell_thread is not None and shell_thread.ident is not None:
                shell.stop()
            elif market is not None and market._thread.ident is not None:
                # GuardShell.start can fail after the market thread was born.
                market.stop()
        except BaseException as error:  # noqa: BLE001 -- Preserve the original stop error alongside physical debt.
            errors.append(error)
        threads = (shell_thread, None if market is None else market._thread)
        if any(
            thread is not None and thread.ident is not None and thread.is_alive()
            for thread in threads
        ):
            errors.append(RuntimeError("native shell retirement retained"))
        if errors:
            raise BaseExceptionGroup("native shell retirement incomplete", errors)

    def retire(self, primary: BaseException | None) -> None:  # noqa: C901, PLR0912 -- Independent cleanup with real ordered physical barriers.
        failures: list[BaseException] = []

        def attempt(close: Callable[[], None]) -> bool:
            try:
                close()
            except BaseException as error:  # noqa: BLE001 -- Every actual cleanup failure remains visible.
                failures.append(error)
                return False
            return True

        if self.release is not None:
            self.release.set()
        if self.client is not None:
            attempt(self.client.close)  # A broker/client failure cannot skip local retirement.
        listener_done = self.listener is None or attempt(self.listener.stop)
        drained = self.actor is None or attempt(self.actor.drain)
        io_done = self.io is None
        if listener_done and drained and self.io is not None:
            io_done = attempt(self.io.stop)
        actor_done = self.actor is None
        if listener_done and drained and io_done and self.actor is not None:
            actor_done = attempt(self.actor.close)
        shell_done = attempt(self._stop_shell)
        physical = listener_done and drained and io_done and actor_done
        keys = self.keys
        if physical and keys is not None:
            attempt(lambda: keys.drop(BY))  # No live native key/session borrower remains.
        if physical and shell_done:
            if self.shell is not None:
                stars = self.shell.b1.stars()
                if isinstance(stars, SqliteStars):
                    attempt(stars.close)
            if self.devices is not None:
                attempt(self.devices.close)
            if self.journal is not None:
                attempt(self.journal.close)
            attempt(self.book.ledger.close)
        # Loopback endpoint owners retire independently; no borrowed key is wiped here.
        if self.ws is not None:
            attempt(self.ws.stop)
        if self.server is not None:
            attempt(self.server.stop)
        if failures:
            group = BaseExceptionGroup(
                "native client failure and actual retirement",
                ([primary] if primary is not None else []) + failures,
            )
            # Preserve exact owners whenever an actual barrier failed; never metadata success.
            group.add_note("actual native fixture owners retained on this exception")
            setattr(group, "_fn16_native_retention", self)  # noqa: B010 -- Native exception lifetime owns exact retained resources.
            raise group from None
        if primary is not None:
            raise primary


@contextmanager
def native_client(  # noqa: PLR0915 -- One genuine native owner/client/transport lifetime.
    world: World, path: Path, certs: Certs
) -> Iterator[NativeClient]:
    """Same production constructors, actual TLS/UID1012/Unix request and durable consent."""
    path.mkdir()
    b = build(path / "sbox.db", FakeClock())
    owners = _NativeClientOwners(b)
    primary: BaseException | None = None
    try:
        clock = b.clock
        manager = KeyManager(world.vault, world.clock)
        keys = VaultKeys(manager)
        owners.keys = keys
        public: list[RSAPublicKey] = []
        model = rig(BY).fakes[BY]
        blocked, release, pause_next = threading.Event(), threading.Event(), threading.Event()
        owners.release = release

        def response(seen: Seen) -> tuple[int, list[tuple[str, str]], bytes]:
            assert seen.method == "GET"
            assert seen.header("X-BAPI-API-KEY") == uid_fixture.FN16_KEY_ID
            stamp = seen.header("X-BAPI-TIMESTAMP")
            window = seen.header("X-BAPI-RECV-WINDOW")
            signature = seen.header("X-BAPI-SIGN")
            assert isinstance(stamp, str)
            assert isinstance(window, str)
            assert isinstance(signature, str)
            public[0].verify(
                base64.b64decode(signature, validate=True),
                (stamp + uid_fixture.FN16_KEY_ID + window + seen.query).encode("ascii"),
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
            if seen.path == "/v5/user/query-api":
                if pause_next.is_set():
                    pause_next.clear()
                    blocked.set()
                    assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                status, body = model.permission()
                assert status is not None
                return status, [], body.encode()
            if seen.path == "/v5/account/wallet-balance":
                return 200, [], model.equity_body().encode()
            if seen.path == "/v5/account/info":
                return json_answer({"retCode": 0, "result": {"marginMode": "ISOLATED_MARGIN"}})
            if seen.path == "/v5/order/realtime":
                return json_answer({"retCode": 0, "result": {"list": [], "nextPageCursor": ""}})
            if seen.path == "/v5/position/list":
                params = dict(parse_qsl(seen.query))
                rows: list[dict[str, object]] = []
                if "symbol" in params:
                    rows.append({"symbol": params["symbol"], "positionIdx": 0, "size": "0"})
                return json_answer({"retCode": 0, "result": {"list": rows, "nextPageCursor": ""}})
            pytest.fail("unexpected original signed BYBIT read")

        server = HttpsFake(certs, response)
        owners.server = server
        ws = NativeBybitWs(certs, public)
        owners.ws = ws
        io = composed_io(
            keys,
            certs,
            ports={
                "api.bybit.com": server.port,
                "api.bytick.com": server.port,
                "stream.bybit.com": ws.port,
            },
            clock=clock,
        )
        owners.io = io
        weights = io._weights
        clocks = known_clocks(clock)
        journal_path = path / "journal"
        journal_path.mkdir()
        journal = Journal(journal_path, boot_id=BOOT_A, clock=clock)
        owners.journal = journal
        baseline = rig(BY)
        shell = compose_guard(
            GuardConfig(
                ceilings=baseline.runtime.ceilings,
                steps=baseline.runtime.steps,
                meta={BY: baseline.runtime.venues[BY].meta},
                stars_path=path / "stars.db",
                clean_start=True,
            ),
            ShellParts(
                journal,
                io.dispatcher,
                io.reader,
                clocks,
                weights,
                b.ledger,
                clock,
                {},
            ),
        )
        owners.shell = shell
        sbx.bind_guard(b.consent, shell)
        devices = Devices(b.path)
        owners.devices = devices
        devices.add(COOKIE, "declared synthetic FN16 native client", clock.now_utc_ns())
        actor = KeyEntry(
            manager=manager,
            keys=keys,
            io=io,
            consent=b.consent,
            ledger=b.ledger,
            devices=devices,
            shell=shell,
            clocks=clocks,
            weights=weights,
            clock=clock,
            inputs=KeyEntryInputs(
                Masker(),
                FUNCTIONAL_JOURNAL_WAIT_MS,
                FUNCTIONAL_JOURNAL_WAIT_MS,
            ),
        )
        owners.actor = actor
        stops = Stops(b.ledger, clock, book=b.consent)
        web = WebActs(
            stops,
            UnstableLatch(None, clock),
            pass_freeze=lambda: None,
            account_change=b.consent.account_change,
            key_view=actor.view,
        )
        consent = ConsentActs(b.consent, active=lambda: {BY}, devices=devices)
        calls: list[tuple[str, int, int]] = []
        original_handlers = actor.handlers()

        def leased(verb: str) -> LeaseWebHandler:
            def call(
                lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
            ) -> Mapping[str, object] | None:
                calls.append((verb, lease.uid, lease.pid))
                return original_handlers[verb](lease, cookie, args)

            return call

        handler = serve_web(
            {**web.handlers(), **consent.handlers(native_keys=True)},
            devices,
            b.ledger,
            clock,
            lease_handlers={
                **consent.lease_handlers(),
                **{verb: leased(verb) for verb in original_handlers},
            },
        )
        address = "\0si5-peer-" + secrets.token_hex(16)
        listener = Listener("web.sock", address, handler=handler, events=b.ledger, clock=clock)
        owners.listener = listener
        io.start()
        listener.start(protect(journal, sbx.default_seams().steps))
        client = uid_fixture.start_fn16_sbox_link(address)
        owners.client = client
        pid = client.ready()
        assert pid > 0
        yield NativeClient(
            b,
            manager,
            keys,
            actor,
            devices,
            shell,
            client,
            public,
            blocked,
            release,
            pause_next,
            calls,
        )
    except BaseException as error:  # noqa: BLE001 -- Keep the original failure while retiring every actual owner.
        primary = error
    finally:
        owners.retire(primary)


def test_real_uid_sboxlink_check_then_sync_activation_and_same_uid_renewal(
    world: World, tmp_path: Path, certs: Certs
) -> None:
    with native_client(world, tmp_path / "real-client", certs) as n:
        n.prepare()
        assert n.book.consent.key_activation_latest(BY) is None
        assert n.client.action("approve") == {"v": BY.value, "approved": True}
        approvals = n.book.ledger.rows(LedgerKind.APPROVAL_DECIDED)
        assert n.client.action("activate") == {"v": BY.value, "job": "ACTIVE"}
        first = n.book.consent.key_activation_latest(BY)
        assert first is not None
        assert n.book.consent.key_activation_acknowledged(first) is not None
        assert n.manager.pending_activation("bybit") is None
        previous = n.keys.key(BY)
        assert previous is not None
        n.prepare()
        assert n.client.action("activate") == {"v": BY.value, "job": "ACTIVE"}
        assert n.book.ledger.rows(LedgerKind.APPROVAL_DECIDED) == approvals
        assert n.keys.key(BY) is not previous
        assert all(uid == 1012 and pid == n.client.pid for _verb, uid, pid in n.calls)
        assert [verb for verb, _uid, _pid in n.calls].count("key.activate") == 2
        assert n.book.outbox_ids() == ["RECEIPT_APPROVAL", "RECEIPT_KEY", "RECEIPT_KEY"]
        assert n.keys.custody_inventory()[BY.value] == "CONFIGURED"
        n.book.ledger.verify()


@pytest.mark.parametrize("change", ["revoked", "expired"])
def test_real_client_timeout_retains_old_key_and_fresh_device_failure_cannot_publish(  # noqa: PLR0915 -- One actual lost-reply/device/physical-retention schedule.
    world: World, tmp_path: Path, certs: Certs, change: str
) -> None:
    with native_client(world, tmp_path / "real-client", certs) as n:
        n.prepare()
        assert n.client.action("approve") == {"v": BY.value, "approved": True}
        assert n.client.action("activate") == {"v": BY.value, "job": "ACTIVE"}
        previous = n.keys.key(BY)
        assert previous is not None
        first = n.book.consent.key_activation_latest(BY)
        assert first is not None
        n.prepare()
        n.pause_next.set()
        answers: list[Mapping[str, object] | None] = []
        failures: list[BaseException] = []

        def call() -> None:
            try:
                answers.append(n.client.action("activate_timeout"))
            except BaseException as error:  # noqa: BLE001 -- Preserve actual control/client errors.
                failures.append(error)

        requester = threading.Thread(target=call)
        requester.start()
        try:
            assert n.blocked.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            requester.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            assert not requester.is_alive()
            assert not failures
            # The original client returned no result; this is UNKNOWN, not rollback or retry.
            assert answers == [None]
            candidate = n.actor._candidates[BY]
            assert candidate.thread is not None
            assert candidate.thread.is_alive()
            assert n.actor.retirement_unconfirmed()
            assert n.keys.key(BY) is previous
            assert previous.sign(MESSAGE)
            assert n.book.consent.key_activation_latest(BY) == first
            if change == "revoked":
                device_id = n.devices.listing(n.book.clock.now_utc_ns())[0]["id"]
                assert type(device_id) is int
                assert n.devices.remove(device_id, n.book.clock.now_utc_ns())
            else:
                # Native UTC expiry DATA moves independently from the immutable monotonic bounds.
                with n.book.clock._lock:
                    n.book.clock.utc_ns += DEVICE_LIFETIME_NS
            n.release.set()
            assert candidate.done.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            assert candidate.error is not None
            assert not candidate.intent_attempted
            assert n.book.consent.key_activation_latest(BY) == first
            assert n.manager.pending_activation("bybit") is None
            assert n.keys.key(BY) is previous
            assert previous.sign(MESSAGE)
            assert [verb for verb, _uid, _pid in n.calls].count("key.activate") == 2
            assert n.book.outbox_ids() == ["RECEIPT_APPROVAL", "RECEIPT_KEY"]
        finally:
            n.release.set()
            requester.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            assert not requester.is_alive()


def test_real_client_close_failure_keeps_independent_native_retirement_and_error_visible(
    world: World, tmp_path: Path, certs: Certs, monkeypatch: pytest.MonkeyPatch
) -> None:
    retired: list[str] = []

    def scenario() -> None:
        with native_client(world, tmp_path / "real-client", certs) as n:
            original_close = n.client.close
            original_io_stop = n.actor._io.stop
            original_actor_close = n.actor.close
            original_ledger_close = n.book.ledger.close

            def close() -> None:
                original_close()  # The actual broker already reaped the real UID1012 child.
                raise OSError("DECLARED_NATIVE_CLIENT_CLOSE_FAILURE")

            def stop_io() -> None:
                original_io_stop()
                retired.append("io")

            def close_actor() -> None:
                original_actor_close()
                retired.append("actor")

            def close_ledger() -> None:
                original_ledger_close()
                retired.append("ledger")

            monkeypatch.setattr(n.client, "close", close)
            monkeypatch.setattr(n.actor._io, "stop", stop_io)
            monkeypatch.setattr(n.actor, "close", close_actor)
            monkeypatch.setattr(n.book.ledger, "close", close_ledger)

    with pytest.raises(
        BaseExceptionGroup, match="native client failure and actual retirement"
    ) as caught:
        scenario()
    assert retired == ["io", "actor", "ledger"]
    assert any(
        isinstance(error, OSError) and str(error) == "DECLARED_NATIVE_CLIENT_CLOSE_FAILURE"
        for error in caught.value.exceptions
    )


def test_intake_actor_reads_new_commit_before_policy_memory_publication(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with native(world, tmp_path / "consent") as n, intake_actor(n) as actor:
        handlers = actor.handlers()
        opened = handlers["key.begin"](
            n.lease, COOKIE, {"v": BY.value, "mode": "SEALED", "purpose": "RENEW"}
        )
        assert opened is not None
        issued = actor._intakes[BY]
        issued_deadline = issued._deadline
        store = n.book.consent.ceilings
        policy = store.venue_key_intake()
        assert policy is not None
        changed = replace(policy, ttl_s=policy.ttl_s * 2, max_per_10min=1)
        entered, release = threading.Event(), threading.Event()
        failures: list[BaseException] = []
        original = store.committed

        def publish() -> None:
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            original()

        def save() -> None:
            try:
                n.book.consent.save_ceilings(
                    replace(store.numbers(), venue_key_intake=changed), peer="sbweb"
                )
            except BaseException as error:  # noqa: BLE001 -- Preserve the real original writer error.
                failures.append(error)

        monkeypatch.setattr(store, "committed", publish)
        with _approval_worker(save, release, failures):
            assert entered.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            assert store.venue_key_intake() == policy
            generation = n.manager.generation()
            assert handlers["key.generate"](n.lease, COOKIE, {"v": Venue.BINANCE.value}) == {
                "refused": "KEY_INTAKE_RATE"
            }
            assert n.manager.generation() == generation
            assert issued.offer.ttl_s == policy.ttl_s
            assert issued._deadline == issued_deadline
        assert store.venue_key_intake() == changed
        assert issued._deadline == issued_deadline


def test_failed_submit_uses_current_policy_but_existing_lockout_keeps_its_deadline(
    world: World, tmp_path: Path
) -> None:
    with native(world, tmp_path / "consent") as n, intake_actor(n) as actor:
        handlers = actor.handlers()
        assert handlers["key.generate"](n.lease, COOKIE, {"v": Venue.BINANCE.value})
        store = n.book.consent.ceilings
        policy = store.venue_key_intake()
        assert policy is not None
        changed = replace(policy, max_failures=1, lockout_s=policy.lockout_s * 2)
        n.book.consent.save_ceilings(
            replace(store.numbers(), venue_key_intake=changed), peer="sbweb"
        )
        assert handlers["key.submit"](
            n.lease, COOKIE, {"v": Venue.BINANCE.value, "key_id": ""}
        ) == {"refused": "NATIVE_KEY_OPERATION_FAILED"}
        with n.book.ledger.transaction() as tx:
            device = n.devices.require_in(tx, COOKIE, n.book.clock.now_utc_ns())
        deadline = actor._limits[device.sha256].locked_until_ns
        n.book.consent.save_ceilings(
            replace(store.numbers(), venue_key_intake=replace(changed, lockout_s=1)), peer="sbweb"
        )
        assert actor._limits[device.sha256].locked_until_ns == deadline
        n.book.clock.advance(policy.lockout_s * 1_000_000_000)
        assert handlers["key.submit"](
            n.lease, COOKIE, {"v": Venue.BINANCE.value, "key_id": NEW_ID}
        ) == {"refused": "KEY_INTAKE_LOCKED"}
        n.book.clock.advance(changed.lockout_s * 1_000_000_000)
        assert handlers["key.submit"](
            n.lease, COOKIE, {"v": Venue.BINANCE.value, "key_id": NEW_ID}
        ) == {"v": Venue.BINANCE.value, "job": "PREPARED"}


def test_missing_original_image_and_stored_policy_keeps_native_intake_unavailable(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Declared owned image DATA through the original loader, not an installed-image witness.
    source = ceiling_owner.DATA
    image = tmp_path / "image-input"
    (image / "allowlist").mkdir(parents=True)
    for name in ("ceilings.default.json", "allowlist/kraken.json"):
        (image / name).write_bytes((source / name).read_bytes())
    document = json.loads((source / "numbers.default.json").read_bytes())
    document.pop("venue_key_intake")
    (image / "numbers.default.json").write_text(json.dumps(document), encoding="ascii")
    monkeypatch.setattr(ceiling_owner, "DATA", image)
    with native(world, tmp_path / "consent") as n, intake_actor(n) as actor:
        before = n.manager.generation()
        assert n.book.consent.ceilings.venue_key_intake() is None
        assert actor.handlers()["key.generate"](n.lease, COOKIE, {"v": Venue.BINANCE.value}) == {
            "refused": "KEY_ENTRY_UNAVAILABLE"
        }
        assert n.manager.generation() == before
        mirror = numbers_answer(n.book.consent)
        effective = mirror["effective"]
        assert isinstance(effective, dict)
        assert "venue_key_intake" not in effective


def test_numbers_mirror_projects_original_policy_without_rewriting_legacy_document(
    tmp_path: Path,
) -> None:
    image, _defaults = ceiling_owner.image_defaults()
    legacy = replace(image, venue_key_intake=None)
    with book(tmp_path, seed=legacy) as b:
        policy = b.consent.ceilings.venue_key_intake()
        assert policy is not None
        before = b.ledger.read("SELECT version,sha256,document,constants FROM ceiling_set")
        assert "venue_key_intake" not in json.loads(str(before[0][2]))
        shown = numbers_answer(b.consent)
        effective = shown["effective"]
        assert isinstance(effective, dict)
        assert effective["venue_key_intake"] == {
            "ttl_s": policy.ttl_s,
            "max_per_10min": policy.max_per_10min,
            "max_failures": policy.max_failures,
            "lockout_s": policy.lockout_s,
        }
        assert b.ledger.read("SELECT version,sha256,document,constants FROM ceiling_set") == before


def test_two_admitted_submit_failures_cannot_shorten_a_just_issued_lockout(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with native(world, tmp_path / "consent") as n, intake_actor(n) as actor:
        policy = n.book.consent.ceilings.venue_key_intake()
        assert policy is not None
        issued_policy = replace(policy, max_failures=1)
        n.book.consent.save_ceilings(
            replace(n.book.consent.ceilings.numbers(), venue_key_intake=issued_policy), peer="sbweb"
        )
        admitted = [threading.Event(), threading.Event()]
        release = [threading.Event(), threading.Event()]
        completed = [threading.Event(), threading.Event()]
        thread_data = threading.local()
        original_allowed = actor._submit_allowed
        outcomes: list[Mapping[str, object] | None] = []
        failures: list[list[BaseException]] = [[], []]

        def allowed(identity: DeviceIdentity) -> None:
            original_allowed(identity)  # Both real admissions succeed BEFORE any lock is issued.
            slot = thread_data.slot
            assert type(slot) is int
            admitted[slot].set()
            assert release[slot].wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        def submit(slot: int) -> None:
            thread_data.slot = slot
            try:
                outcomes.append(
                    actor.handlers()["key.submit"](n.lease, COOKIE, {"v": BY.value, "key_id": ""})
                )
            except BaseException as error:  # noqa: BLE001 -- Preserve actual worker/handler failures.
                failures[slot].append(error)
            finally:
                completed[slot].set()

        monkeypatch.setattr(actor, "_submit_allowed", allowed)
        with (
            _approval_worker(lambda: submit(0), release[0], failures[0]),
            _approval_worker(lambda: submit(1), release[1], failures[1]),
        ):
            assert all(event.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000) for event in admitted)
            release[0].set()
            assert completed[0].wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            with n.book.ledger.transaction() as tx:
                identity = n.devices.require_in(tx, COOKIE, n.book.clock.now_utc_ns())
            issued = actor._limits[identity.sha256]
            deadline, failure_count = issued.locked_until_ns, issued.failures
            assert deadline > n.book.clock.monotonic_ns()
            n.book.consent.save_ceilings(
                replace(
                    n.book.consent.ceilings.numbers(),
                    venue_key_intake=replace(issued_policy, lockout_s=1),
                ),
                peer="sbweb",
            )
            release[1].set()
            assert completed[1].wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            assert issued.locked_until_ns == deadline
            assert issued.failures == failure_count
        assert outcomes == [
            {"refused": "NATIVE_KEY_OPERATION_FAILED"},
            {"refused": "NATIVE_KEY_OPERATION_FAILED"},
        ]
