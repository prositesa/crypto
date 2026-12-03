"""SI7 review fixes in the consent book (si-design task SI7, 4.5 and 6.B section 4).

- GO LIVE needs a fresh OFF permission read on every connected venue; START needs one on each
  venue it names (since the ON, for a venue that read ON); a refused act writes nothing.
- A release that changes a guard constant never makes his stored versions unattested: it writes
  a SYSTEM_RELEASE version (his numbers unchanged) in the transaction that voids LIVE.
- Two acts never interleave: memory ends in the order of sbox.db (a HALT is never lost).
- key.activate writes its switch row and receipt first; the swap is the transaction's last step.
- The root wrappers' phrase and mail identity, the release baseline of GO LIVE, the daily digest.
- A Save opens exactly one sbox.db transaction (the named mutation "consent rebinding written
  outside the ceiling_set transaction").
"""

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path

import pytest

from tests.safebox.consent import support
from tests.safebox.consent.support import RELEASE, Book, book, build
from tests.safebox.consent.test_ceilings_consent import looser
from tests.safebox.gate.fakes import FakeClock
from trader_safebox.approve.fingerprints import Approvals
from trader_safebox.consent.acts import ConsentActs, KeySwapError, RootActs
from trader_safebox.consent.ceilings import (
    ACTOR_RELEASE,
    CeilingError,
    CeilingStore,
    Direction,
    document_of,
    image_defaults,
    numbers_of,
)
from trader_safebox.consent.halt import halted_from
from trader_safebox.consent.live import ActRefusedError, Consent, GuardPermits
from trader_safebox.consent.permissions import (
    FRESH_OFF_NS,
    Outcome,
    PermissionBook,
    PermissionRead,
)
from trader_safebox.consent.venues import SwitchReason, VenueSwitches
from trader_safebox.ledger import Ledger, LedgerError, LedgerKind
from trader_safebox.mail import templates
from trader_safebox.mail.budget import DAY_NS
from trader_safebox.mail.identity import MailIdentity
from trader_safebox.mail.queue import Outbox
from trader_safebox.wire import PermissionState, Venue, VenueSwitchState

BN, BY, OK = Venue.BINANCE, Venue.BYBIT, Venue.OKX
D = Decimal
OFF = PermissionRead(outcome=Outcome.OFF, fingerprint="account:12345")
ON = PermissionRead(outcome=Outcome.ON, fingerprint="account:12345")


def outbox(b: Book, template_id: str) -> list[dict[str, object]]:
    rows = b.ledger.read(
        "SELECT fields FROM outbox WHERE template_id = ? ORDER BY id", (template_id,)
    )
    return [json.loads(str(row[0])) for row in rows]


def switch_rows(b: Book) -> int:
    return len(b.ledger.rows(LedgerKind.VENUE_SWITCH))


# --- GO LIVE and START need a fresh OFF permission read (4.5) ------------------------------------


def test_go_live_without_a_fresh_off_read_everywhere_is_refused_and_writes_nothing(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        b.permits.live_ready = False
        with pytest.raises(ActRefusedError) as refused:
            b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
        assert refused.value.code == "PERMISSIONS"
        assert b.ledger.rows(LedgerKind.LIVE_GO) == []
        assert b.ledger.read("SELECT live_on FROM consent") == []
        assert outbox(b, "RECEIPT_GO_LIVE") == []
        assert b.consent.switch_state(BN) is VenueSwitchState.STOPPED
        assert not b.consent.live_on()


def test_go_live_answers_permissions_on_the_page(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        b.permits.live_ready = False
        acts = ConsentActs(b.consent, active=lambda: {BN}, release_sha256=lambda: RELEASE)
        assert acts.golive({}) == {"refused": "PERMISSIONS"}
        b.permits.live_ready = True
        assert acts.golive({}) == {"halt": False, "live_on": True}


def test_without_a_bound_permission_book_go_live_and_start_are_refused(tmp_path: Path) -> None:
    """Fail closed: before the guard binds G2's book there is no read: no GO LIVE, no START."""
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    try:
        numbers, defaults = image_defaults()
        consent = Consent(
            ledger, clock, ceilings=CeilingStore(ledger, clock, seed=numbers, defaults=defaults),
            outbox=Outbox(ledger, clock, templates.load()), identity=MailIdentity(ledger, clock),
            approvals=Approvals(ledger),
        )  # fmt: skip
        with pytest.raises(ActRefusedError):
            consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
        consent.venue_stop("BINANCE", actor="HUMAN", peer="sbweb", verb="venue.stop")
        with pytest.raises(ActRefusedError):
            consent.start("BINANCE", peer="sbweb", active={BN})
        assert consent.switch_record(BN).reason is SwitchReason.HIS_STOP
    finally:
        ledger.close()


def test_start_needs_a_fresh_off_read_on_each_venue_it_names(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        b.consent.key_activated(BN, first=True, peer="sbweb", masked_key="Ab...9z")
        b.consent.venue_stop("ALL", actor="HUMAN", peer="sbweb", verb="venue.stop")
        before = switch_rows(b)
        b.permits.not_ready = {BN}
        for target in ("BINANCE", "ALL"):
            with pytest.raises(ActRefusedError) as refused:
                b.consent.start(target, peer="sbweb", active={BN, OK})
            assert (refused.value.code, refused.value.venues) == ("PERMISSIONS", (BN,))
        assert switch_rows(b) == before
        assert outbox(b, "RECEIPT_VENUE_START") == []
        assert b.consent.switch_record(BN).reason is SwitchReason.HIS_STOP
        assert b.permits.started_venues == []
        acts = ConsentActs(b.consent, active=lambda: {BN})
        assert acts.start({"v": "BINANCE"}) == {"refused": "PERMISSIONS", "venues": ["BINANCE"]}
        b.permits.not_ready = set()
        assert b.consent.start("BINANCE", peer="sbweb", active={BN}) == 1
        assert b.consent.switch_state(BN) is VenueSwitchState.STARTED
        assert b.permits.started_venues == [BN]  # his START reached G2 (an ON clears there)


def test_guard_permits_reuse_the_permission_books_fresh_off_rules() -> None:
    """The real PermissionBook: GO LIVE needs a fresh OFF read on every connected venue; a venue
    that read ON starts only after a fresh OFF read since the ON, and his START clears the ON."""
    now = [10**18]
    permissions = PermissionBook.boot({BN: True, BY: True, OK: False, Venue.KRAKEN: False}, now[0])
    for venue in (BN, BY):
        permissions.baseline(venue, "account:12345")
    permits = GuardPermits(permissions, lock=threading.RLock(), now_ns=lambda: now[0])
    assert not permits.go_live_ready()  # no read yet: UNKNOWN
    permissions.observe(BN, OFF, now[0])
    assert not permits.go_live_ready()  # Bybit is connected and unread
    permissions.observe(BY, OFF, now[0])
    assert permits.go_live_ready()
    assert permits.start_ready(BN)
    assert not permits.start_ready(OK)  # not connected
    now[0] += FRESH_OFF_NS + 1
    assert not permits.go_live_ready()  # the OFF reads are no longer fresh
    assert not permits.start_ready(BN)
    permissions.observe(BN, ON, now[0])
    permissions.observe(BY, OFF, now[0])
    assert not permits.start_ready(BN)
    permits.started(BN)  # a START without the fresh OFF never clears the ON
    assert permissions.state(BN, now[0]) is PermissionState.ON
    now[0] += 1
    permissions.observe(BN, OFF, now[0])
    assert permissions.state(BN, now[0]) is PermissionState.ON  # human-only until his START
    assert permits.start_ready(BN)
    permits.started(BN)
    assert permissions.state(BN, now[0]) is PermissionState.OFF
    assert permits.go_live_ready()


# --- a release that changes a guard constant ----------------------------------------------------


def _with_constants(monkeypatch: pytest.MonkeyPatch, m_min: Decimal) -> None:
    numbers, defaults = image_defaults()
    changed = replace(defaults, m_min=m_min)
    monkeypatch.setattr(support, "image_defaults", lambda: (numbers, changed))


def test_a_guard_constant_change_writes_a_system_release_version_and_voids_live(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, defaults = image_defaults()
    with book(tmp_path) as b:
        b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
        saved = b.consent.save_ceilings(numbers_of(looser()), peer="sbweb")
        assert b.consent.live_on()
    _with_constants(monkeypatch, defaults.m_min + D("0.001"))
    with book(tmp_path) as upgraded:  # no CeilingError: the start goes on
        view = upgraded.consent.ceilings.current()
        assert (view.version, view.m_min) == (3, defaults.m_min + D("0.001"))
        assert document_of(upgraded.consent.ceilings.numbers()) == looser()  # his numbers stay
        notary = upgraded.ledger.rows(LedgerKind.CEILING_SET)[-1][1]
        assert (notary["actor"], notary["direction"]) == (ACTOR_RELEASE, Direction.RELEASE.value)
        assert notary["prev_sha256"] == saved.new.sha256
        assert not upgraded.consent.live_on()  # a new GO LIVE press binds the new hash
        assert upgraded.ledger.read("SELECT live_on FROM consent") == [(0,)]
        assert upgraded.ledger.rows(LedgerKind.SECURITY_EVENT) == []  # not unattested
        assert outbox(upgraded, "RELEASE_CONSTANTS") == [
            {"new_sha256": view.sha256, "old_sha256": saved.new.sha256, "version": "3"}
        ]
        upgraded.ledger.verify()
        upgraded.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
    with book(tmp_path) as again:  # the same image: attested, no second release version
        assert again.consent.ceilings.current().version == 3
        assert again.consent.live_on()
    monkeypatch.undo()
    with book(tmp_path) as rolled_back:  # the old image again: one more release version
        view = rolled_back.consent.ceilings.current()
        assert (view.version, view.m_min) == (4, defaults.m_min)
        assert not rolled_back.consent.live_on()


def test_mutation_a_system_release_version_that_changes_his_numbers_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SYSTEM_RELEASE may only re-hash his numbers with new constants, never raise them."""
    with book(tmp_path):
        pass
    numbers, defaults = image_defaults()
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    try:
        changed = replace(defaults, m_min=defaults.m_min + D("0.001"))
        store = CeilingStore(ledger, clock, seed=numbers, defaults=changed)
        raised = numbers_of(looser({"LEVERAGE": "50", "RISK_PER_TRADE": "1"}))
        monkeypatch.setattr(store, "_current", (store.current(), raised))
        with ledger.atomic() as tx:
            store.release(tx)  # a row and a notary row, both "attested", holding raised numbers
    finally:
        ledger.close()
    _with_constants(monkeypatch, defaults.m_min + D("0.001"))
    with pytest.raises(CeilingError):
        build(tmp_path / "sbox.db", FakeClock())


# --- two acts never interleave --------------------------------------------------------------------


@contextmanager
def paused_after_commit(
    b: Book, thread_name: str
) -> Iterator[tuple[threading.Event, threading.Event]]:
    """The act run by ``thread_name`` stops right after its COMMIT, before memory changes."""
    committed, go_on = threading.Event(), threading.Event()
    apply = b.consent.venues.apply

    def slow(changes: object) -> None:
        if threading.current_thread().name == thread_name:
            committed.set()
            go_on.wait(5)
        apply(changes)  # type: ignore[arg-type]

    b.consent.venues.apply = slow  # type: ignore[method-assign]
    try:
        yield committed, go_on
    finally:
        go_on.set()
        b.consent.venues.apply = apply  # type: ignore[method-assign]


def test_a_halt_landing_between_go_live_commit_and_memory_is_never_lost(tmp_path: Path) -> None:
    with book(tmp_path) as b, paused_after_commit(b, "golive") as (committed, go_on):
        golive = threading.Thread(
            name="golive",
            target=lambda: b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE),
        )
        golive.start()
        assert committed.wait(5)
        halt = threading.Thread(
            target=lambda: b.consent.halt(actor="HUMAN", peer="portal", verb="live.stop")
        )
        halt.start()
        halt.join(0.3)
        assert halt.is_alive()  # the HALT waits for GO LIVE to finish in memory
        go_on.set()
        golive.join(5)
        halt.join(5)
        assert halted_from(b.ledger)
        assert b.consent.halted
        assert not b.consent.live_on()
        assert not b.consent.state().live_on
        assert b.ledger.read("SELECT live_on FROM consent") == [(0,)]


def test_his_stop_landing_between_start_commit_and_memory_is_never_lost(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        b.consent.key_activated(BN, first=True, peer="sbweb", masked_key="Ab...9z")
        b.consent.venue_stop("BINANCE", actor="HUMAN", peer="sbweb", verb="venue.stop")
        with paused_after_commit(b, "start") as (committed, go_on):
            start = threading.Thread(
                name="start", target=lambda: b.consent.start("BINANCE", peer="sbweb", active={BN})
            )
            start.start()
            assert committed.wait(5)
            stop = threading.Thread(
                target=lambda: b.consent.venue_stop(
                    "BINANCE", actor="HUMAN", peer="portal", verb="venue.stop"
                )
            )
            stop.start()
            stop.join(0.3)
            assert stop.is_alive()
            go_on.set()
            start.join(5)
            stop.join(5)
        replayed = VenueSwitches(b.ledger).record(BN)
        assert b.consent.switch_record(BN) == replayed
        assert (replayed.state, replayed.reason) == (
            VenueSwitchState.STOPPED,
            SwitchReason.HIS_STOP,
        )


# --- key.activate: journal before effect ----------------------------------------------------------


@dataclass
class Keys:
    """MV22's two-phase seam, recording the order of everything around it."""

    staged: dict[Venue, tuple[bool, str]]
    calls: list[str] = field(default_factory=list)
    fail_swap: bool = False

    def checked(self, venue: Venue) -> tuple[bool, str] | None:
        return self.staged.get(venue)

    def swap(self, venue: Venue) -> None:
        if self.fail_swap:
            raise KeySwapError("no swap")
        self.calls.append(f"swap {venue.value}")

    def unswap(self, venue: Venue) -> None:
        self.calls.append(f"unswap {venue.value}")


def _recording(b: Book, keys: Keys, monkeypatch: pytest.MonkeyPatch) -> None:
    queue = b.consent.outbox.queue

    def recorded(*args: object, **kw: object) -> int:
        keys.calls.append(f"queue {args[1]}")
        return queue(*args, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(b.consent.outbox, "queue", recorded)


def test_the_switch_row_and_receipt_come_before_the_swap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with book(tmp_path) as b:
        keys = Keys({BY: (True, "Ab...9z")})
        _recording(b, keys, monkeypatch)
        acts = ConsentActs(b.consent, active=lambda: {BY}, activate=keys)
        assert acts.key_activate({"v": "BYBIT"}) == {"v": "BYBIT", "venue_switch": "STARTED"}
        assert keys.calls == ["queue RECEIPT_KEY", "swap BYBIT"]
        assert switch_rows(b) == 1


def test_a_bad_masked_id_refuses_before_any_swap_or_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with book(tmp_path) as b:
        keys = Keys({BY: (True, "a full key id, not masked")})
        _recording(b, keys, monkeypatch)
        acts = ConsentActs(b.consent, active=lambda: {BY}, activate=keys)
        assert acts.key_activate({"v": "BYBIT"}) == {"refused": "KEY_ID"}
        assert "swap BYBIT" not in keys.calls
        assert switch_rows(b) == 0
        assert outbox(b, "RECEIPT_KEY") == []
        assert b.consent.switch_record(BY).reason is SwitchReason.NOT_CONNECTED


def test_a_failed_swap_leaves_no_record(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        keys = Keys({BY: (True, "Ab...9z")}, fail_swap=True)
        acts = ConsentActs(b.consent, active=lambda: {BY}, activate=keys)
        assert acts.key_activate({"v": "BYBIT"}) == {"refused": "KEY_SWAP"}
        assert switch_rows(b) == 0
        assert outbox(b, "RECEIPT_KEY") == []
        assert b.consent.switch_state(BY) is VenueSwitchState.STOPPED


def test_a_commit_failing_after_the_swap_puts_the_old_key_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with book(tmp_path) as b:
        keys = Keys({BY: (True, "Ab...9z")})
        real = b.ledger.atomic

        @contextmanager
        def failing_commit() -> Iterator[object]:
            with real() as tx:
                yield tx
                raise LedgerError("ledger unavailable")  # rolls the transaction back

        monkeypatch.setattr(b.ledger, "atomic", failing_commit)
        with pytest.raises(LedgerError):
            b.consent.key_activated(BY, first=True, peer="sbweb", masked_key="Ab...9z", keys=keys)
        monkeypatch.undo()
        assert keys.calls == ["swap BYBIT", "unswap BYBIT"]
        assert switch_rows(b) == 0
        assert b.consent.switch_state(BY) is VenueSwitchState.STOPPED


# --- the root wrappers, the release baseline and the digest ------------------------------------


def test_phrase_set_writes_the_phrase_its_ledger_row_and_its_receipt(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        root = RootActs(b.consent)
        assert root.phrase_set({"text": "قمر فوق الجبل"}) == {"set": True}
        assert b.consent.phrase.current() == "قمر فوق الجبل"
        assert [f for _, f in b.ledger.rows(LedgerKind.PHRASE_SET)] == [{"actor": "ROOT_WRAPPER"}]
        assert outbox(b, "RECEIPT_PHRASE") == [{}]
        assert root.phrase_set({"text": "x"}) == {"refused": "PHRASE"}  # too short
        assert root.phrase_set({"text": "a\nb c"}) == {"refused": "PHRASE"}
        assert root.phrase_set({"text": 7}) == {"refused": "ARGS"}
        assert len(b.ledger.rows(LedgerKind.PHRASE_SET)) == 1
        assert b.consent.phrase.current() == "قمر فوق الجبل"


def test_mail_set_writes_the_identity_with_its_test_mail(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        root = RootActs(b.consent)
        args = {
            "sender": support.SENDER,
            "recipient": support.HIM,
            "smtp_host": support.SMTP_HOST,
            "smtp_port": 587,
        }
        assert root.mail_set(args) == {"version": 1}
        assert b.outbox_ids() == ["TEST_MAIL"]
        assert root.mail_set({**args, "recipient": "not an address"}) == {"refused": "IDENTITY"}
        assert root.mail_set({**args, "smtp_port": "587"}) == {"refused": "ARGS"}
        assert root.mail_set({**args, "extra": 1}) == {"refused": "ARGS"}
        assert root.mail_set({**args, "recipient": support.HIM_NEW}) == {"version": 2}
        assert b.outbox_ids() == ["TEST_MAIL", "TEST_MAIL", "RECEIPT_RECIPIENT"]


@pytest.mark.parametrize("release", ["", "A" * 64, "a" * 63, "g" * 64])
def test_go_live_needs_the_active_release_sha256(tmp_path: Path, release: str) -> None:
    with book(tmp_path) as b:
        with pytest.raises(ActRefusedError) as refused:
            b.consent.go_live(peer="sbweb", active={BN}, release_sha256=release)
        assert refused.value.code == "RELEASE"
        assert b.ledger.rows(LedgerKind.LIVE_GO) == []
        acts = ConsentActs(b.consent, active=lambda: {BN}, release_sha256=lambda: release)
        assert acts.golive({}) == {"refused": "RELEASE"}


def test_the_daily_digest_names_the_chain_head_once_a_day(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        seq, sha = b.ledger.head()
        assert b.consent.queue_digest(D("12.50"))
        assert outbox(b, "DAILY_DIGEST") == [
            {"gap_exposure_usd": "12.50", "sbox_head_seq": str(seq), "sbox_head_sha256": sha}
        ]
        b.clock.advance(DAY_NS - 1)
        assert not b.consent.queue_digest(D(0))
        b.clock.advance(1)
        assert b.consent.queue_digest(D(0))
        assert len(outbox(b, "DAILY_DIGEST")) == 2


# --- the named mutation: the rebinding outside the ceiling_set transaction ---------------------


def test_mutation_a_save_opens_exactly_one_transaction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The version and the consent rebinding share ONE transaction: a Save whose second
    transaction would fail still leaves both, and a restart finds LIVE attested."""
    with book(tmp_path) as b:
        b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
        real = b.ledger.atomic
        opened: list[int] = []

        @contextmanager
        def counted() -> Iterator[object]:
            opened.append(1)
            if len(opened) > 1:
                raise LedgerError("a second transaction")
            with real() as tx:
                yield tx

        monkeypatch.setattr(b.ledger, "atomic", counted)
        saved = b.consent.save_ceilings(numbers_of(looser()), peer="sbweb")
        monkeypatch.undo()
        assert opened == [1]
        assert b.ledger.read("SELECT ceiling_set_sha256 FROM consent") == [(saved.new.sha256,)]
    with book(tmp_path) as again:
        assert again.consent.ceilings.current().sha256 == saved.new.sha256
        assert again.consent.live_on()
        assert again.ledger.rows(LedgerKind.SECURITY_EVENT) == []
