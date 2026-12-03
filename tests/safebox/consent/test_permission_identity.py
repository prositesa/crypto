"""FN16 original permission/read/consent/guard/backstop component composition.

Synthetic native FileVault and TLS exchange only. The TLS model verifies the actual
Ed25519 signature. ConsentActs exercises the original handler and durable ledger;
it does not claim real sbweb UID/device/HUMAN admission or the missing MV22
activation adapter. P6's original native IMAGE/UID acceptance remains separate.
No paid provider, production account, credential fixture or second guard is used.
"""

import base64
import json
import threading
from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import parse_qsl

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from tests.safebox.consent.support import RELEASE, Book, book
from tests.safebox.consent.test_sbx_si7 import rig_numbers
from tests.safebox.gate.fakes import BOOT_A, FakeClock, known_clocks, own_id, write_request
from tests.safebox.gate.loopback import HttpsFake, Seen, make_certs
from tests.safebox.gate.test_senders import opener_for
from tests.safebox.gate.wirepeer import lease_for
from tests.safebox.guard.test_shell import SYM, _advance, _held
from tests.safebox.guard.test_shell import World as ShellWorld
from tests.safebox.guard.test_shell import world as shell_world
from tests.safebox.vault.test_writer_runtime import World, world
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox import sbx
from trader_safebox.approve.fingerprints import ApprovalKind
from trader_safebox.codes import GuardCode
from trader_safebox.consent.acts import ConsentActs
from trader_safebox.consent.live import GuardPermits
from trader_safebox.consent.permissions import (
    FRESH_OFF_NS,
    NORMAL_NS,
    Outcome,
    PermissionBook,
    PermissionRead,
    classify,
)
from trader_safebox.gate.admission import AcceptedConnection, AdmissionError
from trader_safebox.gate.journal import Journal, StatusKind, WriteKey
from trader_safebox.gate.senders import Nonces, SignedReader, VaultKeys, read_pool
from trader_safebox.gate.server import GateWrite
from trader_safebox.gate.web import DEVICE_LIFETIME_NS, DeviceError, Devices
from trader_safebox.gate.weight import RateBook, WeightBook
from trader_safebox.guard.shell import (
    PERMISSION_READS,
    GuardReader,
    ReadAnswer,
    ReadRow,
    SignedGuardReader,
)
from trader_safebox.ledger import LedgerKind, LedgerTransaction, LedgerTx
from trader_safebox.vault.clock import SystemClock
from trader_safebox.vault.keys import GeneratedKey, KeyManager
from trader_safebox.wire import GateOutcome, GateOutcomeKind, PermissionState, Venue

if TYPE_CHECKING:
    import socket

__all__ = ("world",)

BN = Venue.BINANCE
BY = Venue.BYBIT
UID_A = 12345
COOKIE = "synthetic-fn16-device-cookie"
NS_PER_MS = 1_000_000
NS_PER_SECOND = 1_000_000_000
UUID_A = "3c90c3cc-0d44-4b50-8888-8dd25736052a"


def _bybit_read(uid: int, spki: str | None = None) -> PermissionRead:
    document = {
        "retCode": 0,
        "result": {
            "userID": uid,
            "ips": ["84.8.101.215"],
            "permissions": {"ContractTrade": ["Order", "Position"]},
        },
    }
    return classify(BY, 200, json.dumps(document), key_fingerprint_sha256=spki)


def _bind_identity(b: Book) -> PermissionBook:
    permissions = PermissionBook.boot({BY: True}, b.clock.monotonic_ns())
    permissions.observe(BY, _bybit_read(UID_A), b.clock.monotonic_ns())
    b.consent.bind_accounts(
        GuardPermits(permissions, lock=threading.RLock(), now_ns=b.clock.monotonic_ns)
    )
    return permissions


@contextmanager
def _paired_acts(
    b: Book,
    *,
    active: Collection[Venue] | None = None,
) -> Iterator[tuple[ConsentActs, AcceptedConnection, Devices]]:
    devices = Devices(b.path)
    peer: socket.socket | None = None
    lease: AcceptedConnection | None = None
    try:
        devices.add(COOKIE, "synthetic FN16 device", b.clock.now_utc_ns())
        peer, lease = lease_for("web.sock", "sbweb")
        yield (
            ConsentActs(
                b.consent, active=lambda: {BY} if active is None else active, devices=devices
            ),
            lease,
            devices,
        )
    finally:
        if lease is not None:
            lease.close()
        if peer is not None:
            peer.close()
        devices.close()


@contextmanager
def _approval_worker(
    target: Callable[[], None], release: threading.Event, failures: list[BaseException]
) -> Iterator[None]:
    worker = threading.Thread(target=target)
    worker.start()
    primary: BaseException | None = None
    interrupted: list[BaseException] = []
    try:
        yield
    except BaseException as error:  # noqa: BLE001 -- Preserve the subject error through physical retirement.
        primary = error
    finally:
        release.set()
        # Retire this exact worker before the borrowed device, ledger and key
        # contexts can close. Functional waits retain their original deadline.
        while True:
            try:
                worker.join()
            except BaseException as error:  # noqa: BLE001 -- An interrupted join is debt, not retirement.
                interrupted.append(error)
            else:
                break
    debt = [error for error in (*failures, *interrupted) if error is not primary]
    if primary is not None:
        cause = primary.__cause__
        if cause is not None and all(cause is not error for error in debt):
            debt.insert(0, cause)
        if debt:
            raise primary from BaseExceptionGroup("approval worker retirement", debt)
        raise primary
    if debt:
        raise BaseExceptionGroup("approval worker retirement", debt)
    assert not worker.is_alive()


class PermissionReads:
    """Use the real signed reader for permissions and the original fake data reader otherwise."""

    def __init__(self, signed: SignedGuardReader, original: GuardReader) -> None:
        self.signed, self.original = signed, original

    def read(self, venue: Venue, row: ReadRow) -> ReadAnswer | None:
        return (
            self.signed.read(venue, row)
            if row == PERMISSION_READS[venue]
            else self.original.read(venue, row)
        )


@dataclass
class PermissionRig:
    shell: ShellWorld
    manager: KeyManager
    keys: VaultKeys
    public: list[GeneratedKey]
    pipeline: GateWrite
    journal: Journal

    def read_again(self) -> None:
        _advance(self.shell, NORMAL_NS / NS_PER_SECOND)
        self.shell.rig.read_all()
        self.shell.shell.tick()

    def rotate_public_pair(self) -> str:
        self.manager.generate("binance", staged=True)
        self.manager.set_api_key_id("binance", "A" * 64, staged=True)
        self.public[0] = self.manager.activate_next(
            "binance", expected_generation=self.public_generation()
        )
        self.keys.drop(BN)
        return "key:sha256:" + self.public[0].fingerprint_sha256

    def public_generation(self) -> int:
        return self.manager.public_key("binance", staged=True).generation

    def entry(self, serial: int) -> GateOutcome:
        self.shell.rig.publish()
        client_id = own_id("ent", serial)
        request = write_request(
            "BN-UM-ORDER-NEW",
            {
                "symbol": SYM,
                "side": "BUY",
                "type": "LIMIT",
                "timeInForce": "GTC",
                "quantity": "0.1",
                "price": "100",
                "newClientOrderId": client_id,
                "selfTradePreventionMode": "EXPIRE_MAKER",
            },
            client_id=client_id,
            request_id=f"permission-entry-{serial}",
            envelope=replace(
                self.shell.rig.envelope(),
                ceiling_set_sha256=self.shell.rig.runtime.ceilings.sha256,
            ),
        )
        return self.pipeline.handle(request, role="core")


@contextmanager
def permission_rig(native: World, path: Path) -> Iterator[PermissionRig]:
    manager = KeyManager(native.vault, native.clock)
    public = [manager.generate("binance")]
    manager.set_api_key_id("binance", "A" * 64)
    keys = VaultKeys(manager)
    clock = FakeClock()
    journal_dir, tls_dir = path / "journal", path / "tls"
    journal_dir.mkdir(mode=0o700)
    tls_dir.mkdir(mode=0o700)
    with ExitStack() as owned:
        owned.callback(keys.drop, BN)
        journal = Journal(journal_dir, boot_id=BOOT_A, clock=clock)
        owned.callback(journal.close)
        shell = shell_world(journal=journal)
        account = shell.rig.fakes[BN]

        def response(seen: Seen) -> tuple[int, list[tuple[str, str]], bytes]:
            assert (seen.method, seen.path) == ("GET", "/sapi/v1/account/apiRestrictions")
            verifier = load_pem_public_key(public[0].public_key_pem.encode("ascii"))
            assert isinstance(verifier, Ed25519PublicKey)
            payload, signature = seen.query.rsplit("&signature=", 1)
            decoded = dict(parse_qsl("s=" + signature))["s"]
            verifier.verify(base64.b64decode(decoded, validate=True), payload.encode("ascii"))
            status, body = account.permission()
            assert status is not None
            return status, [], body.encode("ascii")

        certs = make_certs(tls_dir)
        server = HttpsFake(certs, response)
        owned.callback(server.stop)
        pool = read_pool()
        owned.callback(pool.stop)
        reader = SignedReader(
            keys=keys,
            opener=opener_for(certs, {"api.binance.com": server.port}, clock),
            pool=pool,
            nonces=Nonces(),
        )
        signed = SignedGuardReader(
            reader=reader, clocks=known_clocks(clock), weights=WeightBook(), clock=clock
        )
        shell.shell.reader = PermissionReads(signed, shell.reader)
        shell.rig.runtime.permissions.connect(BN, shell.rig.clock.now_ns)
        pipeline = GateWrite(
            journal=journal,
            clocks=known_clocks(clock),
            weights=WeightBook(),
            rates=RateBook(),
            guard=shell.rig.runtime,
            dispatcher=shell.exchange,
            view=shell.rig.runtime,
            entries=shell.rig.runtime,
            events=shell.events,
            clock=clock,
        )
        shell.shell.tick()
        yield PermissionRig(shell, manager, keys, public, pipeline, journal)


def assert_permission_refused(answer: GateOutcome) -> None:
    assert answer.outcome is GateOutcomeKind.REFUSED
    assert answer.refusal is not None
    assert answer.refusal.code is GuardCode.PERMISSION


def test_actual_signed_flip_blocks_gate_and_original_b1_still_protects(
    world: World, tmp_path: Path
) -> None:
    consent_path = tmp_path / "consent"
    consent_path.mkdir()
    with (
        permission_rig(world, tmp_path) as rig,
        book(consent_path, seed=rig_numbers()) as b,
        ExitStack() as owned,
    ):
        permissions = rig.shell.rig.runtime.permissions
        assert permissions.state(BN, rig.shell.rig.clock.now_ns) is PermissionState.OFF
        assert not permissions.approved(BN)
        assert_permission_refused(rig.entry(101))  # OFF with no HUMAN baseline is held.
        sbx.bind_guard(b.consent, rig.shell.shell)
        acts, lease, _devices = owned.enter_context(_paired_acts(b, active={BN}))
        identity = "key:sha256:" + rig.public[0].fingerprint_sha256
        assert acts.account_approve(lease, COOKIE, {"v": BN.value, "fingerprint": identity}) == {
            "v": BN.value,
            "approved": True,
        }
        b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
        assert rig.entry(102).outcome is GateOutcomeKind.SENT
        account = rig.shell.rig.fakes[BN]
        account.permission_on = True
        rig.read_again()
        assert permissions.state(BN, rig.shell.rig.clock.now_ns) is PermissionState.ON
        assert_permission_refused(rig.entry(103))
        assert sbx.trip_on_permission(b.consent, rig.shell.shell) == (BN,)
        _held(rig.shell)
        posts = rig.shell.exchange.algo_posts()
        assert len(posts) == 1
        stop = posts[0]
        assert stop["closePosition"] == "true"
        assert stop["triggerPrice"] == "99"
        assert stop["clientAlgoId"].startswith("gps")
        assert "BACKSTOP_SENT" in rig.shell.events.kinds()
        key = WriteKey(venue=BN.value, segment="USD_M", symbol=SYM, client_id=stop["clientAlgoId"])
        assert rig.journal.status_scoped(key, BOOT_A).kind is StatusKind.SENT
        # A later authentication refusal does not remove the exchange-side stop.
        # It is not evidence that a revoked key could place a NEW protective order.
        kept = list(account.open_stops)
        account.permission_status = 401
        rig.read_again()
        assert account.open_stops == kept
        assert len(rig.shell.exchange.algo_posts()) == 1


def test_actual_new_public_pair_holds_until_approved_and_survives_reopen(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    consent_path = tmp_path / "consent"
    consent_path.mkdir()
    with permission_rig(world, tmp_path) as rig:
        original = "key:sha256:" + rig.public[0].fingerprint_sha256
        with book(consent_path, seed=rig_numbers()) as b, ExitStack() as owned:
            sbx.bind_guard(b.consent, rig.shell.shell)
            acts, lease, _devices = owned.enter_context(_paired_acts(b, active={BN}))
            decide = b.consent.approvals.decide

            def fail_after_decide(
                tx: LedgerTx,
                approval_id: object,
                *,
                content: Mapping[str, object],
                shown_fingerprint: object,
                approve: bool,
                now_ns: int,
            ) -> tuple[ApprovalKind, str]:
                decide(
                    tx,
                    approval_id,
                    content=content,
                    shown_fingerprint=shown_fingerprint,
                    approve=approve,
                    now_ns=now_ns,
                )
                raise RuntimeError("synthetic approval rollback")

            with monkeypatch.context() as controlled:
                controlled.setattr(b.consent.approvals, "decide", fail_after_decide)
                with pytest.raises(RuntimeError, match="synthetic approval rollback"):
                    acts.account_approve(lease, COOKIE, {"v": BN.value, "fingerprint": original})
            assert b.ledger.rows(LedgerKind.APPROVAL_DECIDED) == []
            assert b.ledger.read("SELECT approval_id FROM approval") == []
            assert not rig.shell.rig.runtime.permissions.approved(BN)
            assert acts.account_approve(
                lease, COOKIE, {"v": BN.value, "fingerprint": original}
            ) == {
                "v": BN.value,
                "approved": True,
            }
            b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
            assert rig.entry(111).outcome is GateOutcomeKind.SENT
            changed = rig.rotate_public_pair()  # Original data swap; not MV22 admission.
            assert changed != original
            rig.read_again()
            assert_permission_refused(rig.entry(112))
            before = b.ledger.rows(LedgerKind.APPROVAL_DECIDED)
            assert acts.account_approve(
                lease, COOKIE, {"v": BN.value, "fingerprint": original}
            ) == {"refused": "IDENTITY"}
            assert b.ledger.rows(LedgerKind.APPROVAL_DECIDED) == before
            assert acts.account_approve(lease, COOKIE, {"v": BN.value, "fingerprint": changed}) == {
                "v": BN.value,
                "approved": True,
            }
            assert rig.entry(113).outcome is GateOutcomeKind.SENT
            assert len(b.ledger.rows(LedgerKind.APPROVAL_DECIDED)) == 2
            b.ledger.verify()
        fresh = PermissionBook.boot({BN: True}, rig.shell.rig.clock.now_ns)
        fresh_permits = GuardPermits(
            fresh, lock=threading.RLock(), now_ns=lambda: rig.shell.rig.clock.now_ns
        )
        with book(consent_path, seed=rig_numbers()) as reopened:
            reopened.consent.bind_accounts(fresh_permits)
            assert not fresh.approved(BN)  # Restored approval is not an observed identity.
            row = PERMISSION_READS[BN]
            assert row is not None
            answer = rig.shell.shell.reader.read(BN, row)
            assert answer is not None
            fresh.observe(
                BN,
                classify(
                    BN,
                    answer.status,
                    answer.body,
                    key_fingerprint_sha256=answer.signing_fingerprint_sha256,
                ),
                rig.shell.rig.clock.now_ns,
            )
            assert fresh.approved(BN)
            assert reopened.consent.account_change(BN) is None


def test_approval_commit_racing_a_new_actual_signed_identity_remains_held(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    consent_path = tmp_path / "consent"
    consent_path.mkdir()
    with (
        permission_rig(world, tmp_path) as rig,
        book(consent_path, seed=rig_numbers()) as b,
        ExitStack() as owned,
    ):
        sbx.bind_guard(b.consent, rig.shell.shell)
        acts, lease, _devices = owned.enter_context(_paired_acts(b, active={BN}))
        original = "key:sha256:" + rig.public[0].fingerprint_sha256
        written, release = threading.Event(), threading.Event()
        real_clock = SystemClock()
        deadline = real_clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

        def remaining_s() -> float:
            return max(0, deadline - real_clock.monotonic_ns()) / NS_PER_SECOND

        decide = b.consent.approvals.decide

        def hold_decision(
            tx: LedgerTx,
            approval_id: object,
            *,
            content: Mapping[str, object],
            shown_fingerprint: object,
            approve: bool,
            now_ns: int,
        ) -> tuple[ApprovalKind, str]:
            result = decide(
                tx,
                approval_id,
                content=content,
                shown_fingerprint=shown_fingerprint,
                approve=approve,
                now_ns=now_ns,
            )
            written.set()
            assert release.wait(remaining_s())
            return result

        monkeypatch.setattr(b.consent.approvals, "decide", hold_decision)
        results: list[Mapping[str, object] | None] = []
        failures: list[BaseException] = []

        def approve_original() -> None:
            try:
                results.append(
                    acts.account_approve(lease, COOKIE, {"v": BN.value, "fingerprint": original})
                )
            except BaseException as error:  # noqa: BLE001 -- Retire the worker, then propagate its actual failure.
                failures.append(error)

        with _approval_worker(approve_original, release, failures):
            assert written.wait(remaining_s())
            changed = rig.rotate_public_pair()
            rig.read_again()
        assert results == [{"v": BN.value, "approved": True}]
        permissions = rig.shell.rig.runtime.permissions
        assert not permissions.approved(BN)
        assert permissions.observed_identity(BN, rig.shell.rig.clock.now_ns) == changed
        assert b.consent.account_change(BN) == {"old": original, "new": changed}
        assert len(b.ledger.rows(LedgerKind.APPROVAL_DECIDED)) == 1
        b.ledger.verify()


@pytest.mark.parametrize(
    ("venue", "document", "identity"),
    [
        (
            Venue.BYBIT,
            {
                "retCode": 0,
                "result": {
                    "userID": 12345,
                    "ips": ["84.8.101.215"],
                    "permissions": {
                        "ContractTrade": ["Order", "Position"],
                        "FiatP2P": [],
                        "FiatConvertBroker": [],
                        "FiatBitPay": [],
                        "FiatGlobalPay": [],
                        "BitCard": [],
                        "ByXPost": [],
                        "Compliance": [],
                    },
                },
            },
            "account:12345",
        ),
        (
            Venue.OKX,
            {
                "code": "0",
                "data": [
                    {
                        "uid": "12345",
                        "mainUid": "45678",
                        "perm": "read_only,trade",
                        "ip": "84.8.101.215",
                    }
                ],
            },
            "account:12345",
        ),
        (
            Venue.KRAKEN,
            {
                "accountUid": UUID_A,
                "permissions": {"general": "FULL_ACCESS", "transfer": "NO_ACCESS"},
                "allowedCidrBlock": None,
                "allowedCidrBlocks": ["84.8.101.215/32"],
            },
            "account:" + UUID_A,
        ),
    ],
)
def test_original_signed_account_fields_supply_identity_without_credential_hash(
    venue: Venue, document: dict[str, object], identity: str
) -> None:
    read = classify(venue, 200, json.dumps(document))
    assert read == PermissionRead(outcome=Outcome.OFF, ip_bound=True, fingerprint=identity)
    permissions = PermissionBook.boot({venue: True}, 0)
    permissions.observe(venue, read, 0)
    assert not permissions.approved(venue)
    permissions.baseline(venue, identity)
    assert permissions.approved(venue)
    permissions.observe(venue, PermissionRead(outcome=Outcome.OFF), 1)
    assert not permissions.approved(venue)
    assert permissions.observed_identity(venue, FRESH_OFF_NS + 2) is None


def test_kraken_original_nesting_and_legacy_cidr_are_not_silently_dropped() -> None:
    wrong = {
        "general": "FULL_ACCESS",
        "transfer": "NO_ACCESS",
        "accountUid": UUID_A,
        "allowedCidrBlocks": ["84.8.101.215/32"],
    }
    assert classify(Venue.KRAKEN, 200, json.dumps(wrong)).outcome is Outcome.UNPARSEABLE
    nested = {
        "permissions": {"general": "FULL_ACCESS", "transfer": "NO_ACCESS"},
        "accountUid": UUID_A,
        "allowedCidrBlock": "1.2.3.4/32",
        "allowedCidrBlocks": ["84.8.101.215/32"],
    }
    assert not classify(Venue.KRAKEN, 200, json.dumps(nested)).ip_bound


@pytest.mark.parametrize("change", ["current", "removed", "expired", "lease_closed"])
def test_account_approval_rechecks_device_and_lease_after_actual_ledger_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    with book(tmp_path, seed=rig_numbers()) as b, _paired_acts(b) as (acts, lease, devices):
        permissions = _bind_identity(b)
        original_transaction = b.ledger.transaction
        waiting, release = threading.Event(), threading.Event()
        real_clock = SystemClock()
        deadline = real_clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

        def remaining_s() -> float:
            return max(0, deadline - real_clock.monotonic_ns()) / NS_PER_SECOND

        @contextmanager
        def observed_transaction(*, database: Path | None = None) -> Iterator[LedgerTransaction]:
            waiting.set()
            with original_transaction(database=database) as transaction:
                yield transaction

        results: list[Mapping[str, object] | None] = []
        refused: list[BaseException] = []
        failures: list[BaseException] = []

        def approve() -> None:
            try:
                results.append(
                    acts.account_approve(
                        lease, COOKIE, {"v": BY.value, "fingerprint": f"account:{UID_A}"}
                    )
                )
            except (DeviceError, AdmissionError) as error:
                refused.append(error)
            except BaseException as error:  # noqa: BLE001 -- Retain failures until the actual worker join.
                failures.append(error)

        device_id = devices.listing(b.clock.now_utc_ns())[0]["id"]
        # ExitStack owns the worker outside the actual blocking transaction:
        # release that writer FIRST, then drain the worker before any store closes.
        with ExitStack() as retirement, original_transaction() as blocking:
            monkeypatch.setattr(b.ledger, "transaction", observed_transaction)
            retirement.enter_context(_approval_worker(approve, release, failures))
            assert waiting.wait(remaining_s())
            if change == "removed":
                blocking.change(
                    "UPDATE device SET removed_ns = ? WHERE rowid = ?",
                    (b.clock.now_utc_ns(), device_id),
                )
            elif change == "expired":
                b.clock.advance(DEVICE_LIFETIME_NS)
            elif change == "lease_closed":
                lease.close()
        if change == "current":
            assert results == [{"v": BY.value, "approved": True}]
            assert refused == []
            assert permissions.approved(BY)
            assert len(b.ledger.rows(LedgerKind.APPROVAL_DECIDED)) == 1
        else:
            assert results == []
            assert len(refused) == 1
            assert isinstance(
                refused[0], AdmissionError if change == "lease_closed" else DeviceError
            )
            assert not permissions.approved(BY)
            assert b.ledger.rows(LedgerKind.APPROVAL_DECIDED) == []
            assert b.ledger.read("SELECT approval_id FROM approval") == []
            assert (
                b.ledger.read("SELECT id FROM outbox WHERE template_id = 'RECEIPT_APPROVAL'") == []
            )
        b.ledger.verify()


@pytest.mark.parametrize("change", ["expired", "lease_closed"])
def test_final_device_or_lease_loss_rolls_back_written_approval_and_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    with book(tmp_path, seed=rig_numbers()) as b, _paired_acts(b) as (acts, lease, _devices):
        permissions = _bind_identity(b)
        decide = b.consent.approvals.decide

        def lose_admission(
            tx: LedgerTx | LedgerTransaction,
            approval_id: object,
            *,
            content: Mapping[str, object],
            shown_fingerprint: object,
            approve: bool,
            now_ns: int,
        ) -> tuple[ApprovalKind, str]:
            result = decide(
                tx,
                approval_id,
                content=content,
                shown_fingerprint=shown_fingerprint,
                approve=approve,
                now_ns=now_ns,
            )
            if change == "expired":
                b.clock.advance(DEVICE_LIFETIME_NS)
            else:
                lease.close()
            return result

        monkeypatch.setattr(b.consent.approvals, "decide", lose_admission)
        error_type = DeviceError if change == "expired" else AdmissionError
        with pytest.raises(error_type):
            acts.account_approve(lease, COOKIE, {"v": BY.value, "fingerprint": f"account:{UID_A}"})
        assert not permissions.approved(BY)
        assert b.ledger.rows(LedgerKind.APPROVAL_DECIDED) == []
        assert b.ledger.read("SELECT approval_id FROM approval") == []
        assert b.ledger.read("SELECT id FROM outbox WHERE template_id = 'RECEIPT_APPROVAL'") == []
        b.ledger.verify()


def test_account_approval_alone_moves_to_original_lease_handler_table(tmp_path: Path) -> None:
    with book(tmp_path, seed=rig_numbers()) as b:
        acts = ConsentActs(b.consent, active=lambda: {BY})
        assert set(acts.handlers()) == {
            "ceilings.save",
            "golive",
            "start",
            "key.activate",
            "mail.recipient.save",
            "sb.approve",
            "sb.reject",
        }
        assert set(acts.lease_handlers()) == {"account.approve"}


def test_interrupted_join_is_reported_only_after_actual_worker_retirement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release, completed = threading.Event(), threading.Event()
    real_join = threading.Thread.join
    interrupted = [False]
    wait = FUNCTIONAL_JOURNAL_WAIT_MS / 1000

    def work() -> None:
        assert release.wait(wait)
        completed.set()

    def join(worker: threading.Thread, timeout: float | None = None) -> None:
        if not interrupted[0]:
            interrupted[0] = True
            raise KeyboardInterrupt("synthetic owned join interruption")
        real_join(worker, timeout)

    monkeypatch.setattr(threading.Thread, "join", join)
    with (
        pytest.raises(BaseExceptionGroup, match="approval worker retirement") as caught,
        _approval_worker(work, release, []),
    ):
        pass
    assert completed.is_set()
    assert len(caught.value.exceptions) == 1
    assert isinstance(caught.value.exceptions[0], KeyboardInterrupt)


def test_signed_uid_precedes_rotated_spki_and_other_uid_with_same_spki_stays_held(
    tmp_path: Path,
) -> None:
    original, changed = f"account:{UID_A}", "account:54321"
    first_spki, rotated_spki = "a" * 64, "b" * 64
    with book(tmp_path, seed=rig_numbers()) as b, _paired_acts(b) as (acts, lease, _devices):
        permissions = _bind_identity(b)
        initial = _bybit_read(UID_A, first_spki)
        assert initial.fingerprint == original
        assert initial.signing_fingerprint_sha256 == first_spki
        permissions.observe(BY, initial, b.clock.monotonic_ns())
        assert acts.account_approve(lease, COOKIE, {"v": BY.value, "fingerprint": original}) == {
            "v": BY.value,
            "approved": True,
        }
        before = b.ledger.rows(LedgerKind.APPROVAL_DECIDED)
        rotated = _bybit_read(UID_A, rotated_spki)
        assert rotated.fingerprint == original
        assert rotated.signing_fingerprint_sha256 == rotated_spki
        permissions.observe(BY, rotated, b.clock.monotonic_ns())
        assert permissions.approved(BY)
        assert b.consent.account_change(BY) is None
        assert b.ledger.rows(LedgerKind.APPROVAL_DECIDED) == before
        other = _bybit_read(54321, rotated_spki)
        assert other.fingerprint == changed
        assert other.signing_fingerprint_sha256 == rotated_spki
        permissions.observe(BY, other, b.clock.monotonic_ns())
        assert not permissions.approved(BY)
        assert b.consent.account_change(BY) == {"old": original, "new": changed}
        assert b.ledger.rows(LedgerKind.APPROVAL_DECIDED) == before


def test_signed_binance_spki_fallback_is_a_key_baseline_not_same_account_proof() -> None:
    status, body = (
        200,
        json.dumps(
            {
                "enableWithdrawals": False,
                "enableReading": True,
                "enableFutures": True,
                "ipRestrict": True,
            }
        ),
    )
    missing = classify(BN, status, body)
    assert missing.fingerprint is None
    assert missing.signing_fingerprint_sha256 is None
    first = classify(BN, status, body, key_fingerprint_sha256="a" * 64)
    changed = classify(BN, status, body, key_fingerprint_sha256="b" * 64)
    assert first.fingerprint == "key:sha256:" + "a" * 64
    assert first.signing_fingerprint_sha256 == "a" * 64
    permissions = PermissionBook.boot({BN: True}, 0)
    permissions.baseline(BN, first.fingerprint)
    permissions.observe(BN, first, 0)
    assert permissions.approved(BN)
    permissions.observe(BN, changed, 1)
    assert not permissions.approved(BN)
    assert permissions.identity_change(BN, 1) == {
        "old": first.fingerprint,
        "new": changed.fingerprint,
    }
