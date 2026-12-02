"""SI7: the ceiling store, his LIVE consent, HALT and the venue switches (si-design task SI7).

The plan's tests: a looser Save keeps LIVE with no new GO LIVE press; a guard step-up keeps LIVE;
the venue-switch sequences (first connect then GO LIVE; connect, STOP, renew; a vaulted key then
GO LIVE; his STOP before GO LIVE; a HUMAN_ONLY_TRIP then GO LIVE); venue.stop {Bybit} leaves
halt false and live_on true; halt or venue.stop from uid 1007 is refused; GO LIVE clears HALT;
START never clears a HALT left by STOP LIVE; a HALT from core's peer sends the HALT e-mail naming
the source with the "press GO LIVE" line, and inside a halt-path watch window raises S1; a receipt
is queued for every act; there is no loosening verb on core.sock. Named mutations are killed by
the tests marked ``mutation:``.
"""

import json
import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest

from tests.safebox.consent.support import RELEASE, Book, book, build
from tests.safebox.gate.fakes import FakeClock
from trader_safebox.codes import GuardCode
from trader_safebox.consent.ceilings import (
    ACTOR_DEFAULTS,
    CeilingError,
    Direction,
    ceiling_sha256,
    document_of,
    image_defaults,
    numbers_of,
)
from trader_safebox.consent.halt import HaltPeerError
from trader_safebox.consent.live import ActPeerError
from trader_safebox.consent.venues import SwitchPeerError, SwitchReason
from trader_safebox.gate.peers import socket_policy
from trader_safebox.gate.stops import HALT_MAIL_LINE, Stops, UnstableLatch, latched
from trader_safebox.ledger import LedgerKind
from trader_safebox.wire import CeilingKey, GateEffect, Venue, VenueSwitchState

BN, BY, OK = Venue.BINANCE, Venue.BYBIT, Venue.OKX
D = Decimal


def looser(values: dict[str, object] | None = None) -> dict[str, object]:
    numbers, _ = image_defaults()
    document = document_of(numbers)
    table = dict(document["values"])  # type: ignore[call-overload]
    table.update(values or {"RISK_PER_TRADE": "0.15", "OPEN_POSITIONS": "12"})
    document["values"] = table
    return document


# --- the store: the guard's one production source ----------------------------------------------


def test_version_1_is_the_image_defaults_attested_by_the_ledger(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        numbers, defaults = image_defaults()
        view = b.consent.ceilings.current()
        assert view.version == 1
        assert view.sha256 == ceiling_sha256(numbers, defaults)
        assert view.values[CeilingKey.LEVERAGE] == D(50)
        assert view.f_v[Venue.KRAKEN] == defaults.f_v[Venue.KRAKEN]
        rows = b.ledger.rows(LedgerKind.CEILING_SET)
        assert [(f["version"], f["sha256"], f["actor"]) for _, f in rows] == [
            (1, view.sha256, ACTOR_DEFAULTS)
        ]
    with book(tmp_path) as again:  # a restart reads the same version, no second seed
        assert again.consent.ceilings.current().sha256 == view.sha256
        assert len(again.ledger.rows(LedgerKind.CEILING_SET)) == 1


def test_his_save_applies_at_once_and_rebinds_the_consent_in_the_same_transaction(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        consent_id = b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
        old = b.consent.ceilings.current()
        saved = b.consent.save_ceilings(numbers_of(looser()), peer="sbweb")
        assert saved.direction is Direction.LOOSER
        assert saved.new.version == 2
        assert b.consent.ceilings.current().values[CeilingKey.RISK_PER_TRADE] == D("0.15")
        state = b.consent.state()
        assert state.consent_id == consent_id  # no new GO LIVE press
        assert state.ceiling_set_sha256 == saved.new.sha256 != old.sha256
        assert b.consent.live_on()
        rows = b.ledger.read("SELECT ceiling_set_sha256, live_on FROM consent")
        assert rows == [(saved.new.sha256, 1)]
        receipt = b.ledger.read("SELECT fields FROM outbox WHERE template_id = 'RECEIPT_CEILINGS'")
        fields = json.loads(str(receipt[0][0]))
        assert (fields["old_sha256"], fields["new_sha256"]) == (old.sha256, saved.new.sha256)
        assert fields["direction"] == "LOOSER"
        notary = b.ledger.rows(LedgerKind.CEILING_SET)[-1][1]
        assert notary["consent_rebound"] == consent_id
        assert notary["prev_sha256"] == old.sha256
    with book(tmp_path) as again:
        assert again.consent.live_on()  # the rebinding survived the restart
        assert again.consent.ceilings.current().version == 2


def test_a_tighter_save_also_keeps_live(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
        saved = b.consent.save_ceilings(
            numbers_of(looser({"RISK_PER_TRADE": "0.05", "LEVERAGE": "20"})), peer="sbweb"
        )
        assert saved.direction is Direction.TIGHTER
        assert b.consent.live_on()


def test_mutation_consent_rebinding_written_outside_the_ceiling_set_transaction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failure after the rebinding (here: the receipt) rolls back the version AND the
    rebinding: neither exists without the other."""
    with book(tmp_path) as b:
        b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
        before = b.consent.ceilings.current()

        def broken(*_args: object, **_kw: object) -> int:
            raise sqlite3.OperationalError("disk full")

        monkeypatch.setattr(b.consent.outbox, "queue", broken)
        with pytest.raises(sqlite3.OperationalError):
            b.consent.save_ceilings(numbers_of(looser()), peer="sbweb")
        assert b.consent.ceilings.current() == before
        assert b.ledger.read("SELECT version FROM ceiling_set") == [(1,)]
        assert b.ledger.read("SELECT ceiling_set_sha256 FROM consent") == [(before.sha256,)]
        assert len(b.ledger.rows(LedgerKind.CEILING_SET)) == 1
        b.ledger.verify()


def test_mutation_a_safe_box_loosening_voids_the_lva(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        consent_id = b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
        b.consent.save_ceilings(numbers_of(looser()), peer="sbweb")
        assert b.consent.state().live_on
        assert b.consent.state().consent_id == consent_id
        assert not b.consent.halted


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("LEVERAGE", "51"),
        ("LEVERAGE", "10.5"),
        ("RISK_PER_TRADE", "1.5"),
        ("TOTAL_LOSS", "0"),
        ("OPEN_POSITIONS", "0"),
        ("MARGIN_MODE", "CROSSED"),
        ("DAILY_LOSS", "NaN"),
    ],
)
def test_the_image_hard_limits_refuse_the_whole_set(tmp_path: Path, key: str, value: str) -> None:
    with book(tmp_path) as b:
        with pytest.raises(CeilingError):
            b.consent.save_ceilings(numbers_of(looser({key: value})), peer="sbweb")
        assert b.consent.ceilings.current().version == 1


def test_a_family_outside_the_built_ones_is_refused() -> None:
    document = looser()
    document["allowed_families"] = ["CRYPTO_PERPETUAL", "UNKNOWN"]
    with pytest.raises(CeilingError):
        numbers_of(document)


@pytest.mark.parametrize("peer", ["core", "portal", "deploy", "root", "sictl"])
def test_only_his_page_saves_his_numbers(tmp_path: Path, peer: str) -> None:
    with book(tmp_path) as b:
        with pytest.raises(ActPeerError):
            b.consent.save_ceilings(numbers_of(looser()), peer=peer)
        with pytest.raises(ActPeerError):
            b.consent.go_live(peer=peer, active={BN}, release_sha256=RELEASE)
        assert b.consent.ceilings.current().version == 1


def _tamper(path: Path, sql: str, params: tuple[object, ...]) -> None:
    db = sqlite3.connect(path)
    try:
        db.execute(sql, params)
        db.commit()
    finally:
        db.close()


def test_nothing_raises_a_ceiling_without_his_consent_record(tmp_path: Path) -> None:
    """A version written straight into sbox.db (no CEILING_SET row of the notary) refuses the
    start: it never reaches the guard."""
    with book(tmp_path) as b:
        _, defaults = image_defaults()
        raised = numbers_of(looser({"LEVERAGE": "50", "RISK_PER_TRADE": "1"}))
        sha = ceiling_sha256(raised, defaults)
        document = json.dumps(document_of(raised), sort_keys=True, separators=(",", ":"))
        assert b.consent.ceilings.current().version == 1
        constants = b.ledger.read("SELECT constants FROM ceiling_set WHERE version = 1")[0][0]
    _tamper(
        tmp_path / "sbox.db",
        "INSERT INTO ceiling_set (version, sha256, document, constants, actor, at_ns) "
        "VALUES (2, ?, ?, ?, ?, 1)",
        (sha, document, constants, "HUMAN_SAFEBOX"),
    )
    with pytest.raises(CeilingError):
        build(tmp_path / "sbox.db", FakeClock())


def test_an_edited_stored_version_is_refused(tmp_path: Path) -> None:
    with book(tmp_path):
        pass
    raised = looser({"RISK_PER_TRADE": "1"})
    _tamper(
        tmp_path / "sbox.db",
        "UPDATE ceiling_set SET document = ? WHERE version = 1",
        (json.dumps(raised, sort_keys=True, separators=(",", ":")),),
    )
    with pytest.raises(CeilingError):
        build(tmp_path / "sbox.db", FakeClock())


def test_an_unattested_consent_hash_voids_live_at_start(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
    _tamper(tmp_path / "sbox.db", "UPDATE consent SET ceiling_set_sha256 = ?", ("0" * 64,))
    with book(tmp_path) as again:
        assert not again.consent.live_on()
        assert not again.consent.state().live_on
        reasons = [f["reason"] for _, f in again.ledger.rows(LedgerKind.SECURITY_EVENT)]
        assert reasons == ["CONSENT_UNATTESTED"]


def halted(b: Book) -> bool:
    return b.consent.halted


# --- HALT --------------------------------------------------------------------------------------


def test_go_live_clears_halt_and_start_never_does(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
        b.consent.halt(actor="HUMAN", peer="portal", verb="live.stop")  # STOP LIVE
        assert b.consent.halted
        assert not b.consent.live_on()
        b.consent.venue_stop("BINANCE", actor="HUMAN", peer="sbweb", verb="venue.stop")
        b.consent.start("ALL", peer="sbweb", active={BN})
        assert b.consent.halted  # START never clears a HALT left by STOP LIVE
        assert not b.consent.live_on()
    with book(tmp_path) as again:
        assert halted(again)  # restored from the ledger
        again.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
        assert not halted(again)
        assert again.consent.live_on()
        assert again.ledger.rows(LedgerKind.LIVE_GO)[-1][1]["halt_cleared"] is True


def test_mutation_halt_cleared_without_his_act(tmp_path: Path) -> None:
    """Only a LIVE_GO row clears HALT: no restart, no START, no Save, no key act does."""
    with book(tmp_path) as b:
        b.consent.halt(actor="HUMAN", peer="core", verb="emergency.stop")
        b.consent.save_ceilings(numbers_of(looser()), peer="sbweb")
        b.consent.key_activated(BY, first=True, peer="sbweb", masked_key="ab...yz")
        b.consent.start("BYBIT", peer="sbweb", active={BY})
        assert b.consent.halted
    for _ in range(2):
        with book(tmp_path) as again:
            assert again.consent.halted
            assert Stops(again.ledger, again.clock).halted


def test_legacy_stops_restore_halt_until_a_live_go(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        b.consent.halt(actor="HUMAN", peer="root", verb="halt")
        assert Stops(b.ledger, b.clock).halted
        b.consent.go_live(peer="sbweb", active=set(), release_sha256=RELEASE)
        assert not Stops(b.ledger, b.clock).halted


def test_a_halt_from_core_sends_the_halt_mail_naming_the_source_and_s1_in_a_watch_window(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        b.consent._watched = lambda: True  # a release that changed the halt path is watched
        b.consent.halt(actor="HUMAN", peer="core", verb="emergency.stop")
        assert b.ledger.rows(LedgerKind.ROLLBACK_S1)[-1][1] == {"trigger": "HALT_IN_WATCH"}
        rows = b.ledger.read("SELECT template_id, fields, urgent FROM outbox")
        assert len(rows) == 1
        template_id, fields, urgent = rows[0]
        assert (template_id, urgent) == ("HALT", 1)
        assert json.loads(str(fields)) == {"source_peer": "core", "source_verb": "emergency.stop"}
        halt = b.consent.outbox.templates.get("HALT")
        assert HALT_MAIL_LINE in halt.lines
        b.consent._watched = lambda: False
        b.consent.halt(actor="HUMAN", peer="sbweb", verb="halt")
        assert len(b.ledger.rows(LedgerKind.ROLLBACK_S1)) == 1


@pytest.mark.parametrize("peer", ["sictl", "attestd", "brain"])
def test_halt_or_venue_stop_from_another_peer_is_refused(tmp_path: Path, peer: str) -> None:
    with book(tmp_path) as b:
        with pytest.raises(HaltPeerError):
            b.consent.halt(actor="HUMAN", peer=peer, verb="halt")
        with pytest.raises(HaltPeerError):
            b.consent.venue_stop("ALL", actor="HUMAN", peer=peer, verb="venue.stop")
        assert not b.consent.halted
        assert b.outbox_ids() == []


def test_uid_1007_has_no_halt_and_no_venue_stop_on_sbox_sock() -> None:
    sictl = socket_policy("sbox.sock").peers[1007]
    assert sictl.role == "sictl"
    assert {"halt", "venue.stop"}.isdisjoint(sictl.verbs | sictl.forward_only)


LOOSENING: frozenset[str] = frozenset(
    {
        "ceilings.save", "limits.save", "golive", "start", "key.activate", "key.submit",
        "mail.recipient.save", "sb.approve", "charter.approve", "si.unfreeze", "si.loosen",
        "resume", "others_fine", "account.approve", "device.add", "live.go",
    }
)  # fmt: skip


def test_there_is_no_loosening_verb_on_core_sock_or_any_sbox_sock_peer() -> None:
    for uid, peer in socket_policy("sbox.sock").peers.items():
        assert LOOSENING.isdisjoint(peer.verbs | peer.forward_only), (uid, peer.role)
    sbweb = socket_policy("web.sock").peers[1012]
    assert LOOSENING - {"live.go"} <= sbweb.verbs  # his acts live on web.sock only


# --- the venue switches (CA-02) ----------------------------------------------------------------


def test_the_first_value_of_every_venue_is_stopped_not_connected(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        for venue in Venue:
            record = b.consent.venues.record(venue)
            assert (record.state, record.reason) == (
                VenueSwitchState.STOPPED,
                SwitchReason.NOT_CONNECTED,
            )


def _drill_admitted(b: object, venue: Venue) -> bool:
    """The DRILL's risk-increasing write through the latches (G3's venue switch)."""
    consent = b.consent  # type: ignore[attr-defined]
    stops = Stops(b.ledger, b.clock, book=consent)  # type: ignore[attr-defined]
    unstable = UnstableLatch(None, b.clock)  # type: ignore[attr-defined]
    return latched(GateEffect.RISK_INCREASING, None, venue, stops, unstable) is None


def test_first_connect_then_go_live_the_drill_passes_with_no_start_press(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        b.consent.key_activated(BN, first=True, peer="sbweb", masked_key="Ab...9z")
        assert b.consent.venues.state(BN) is VenueSwitchState.STARTED
        assert b.consent.venues.record(BN).actor == "HUMAN_SAFEBOX_CONNECT"
        b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
        assert _drill_admitted(b, BN)
        assert b.consent.live_on()


def test_mutation_a_first_connect_leaves_stopped(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        b.consent.key_activated(OK, first=True, peer="sbweb", masked_key="Ab...9z")
        assert b.consent.venues.state(OK) is VenueSwitchState.STARTED
        assert _drill_admitted(b, OK)


def test_connect_his_stop_then_renew_stays_stopped(tmp_path: Path) -> None:
    """mutation: a renewal sets STARTED."""
    with book(tmp_path) as b:
        b.consent.key_activated(BY, first=True, peer="sbweb", masked_key="Ab...9z")
        b.consent.venue_stop("BYBIT", actor="HUMAN", peer="portal", verb="venue.stop")
        b.consent.key_activated(BY, first=False, peer="sbweb", masked_key="Cd...8y")
        record = b.consent.venues.record(BY)
        assert (record.state, record.reason) == (VenueSwitchState.STOPPED, SwitchReason.HIS_STOP)
    with book(tmp_path) as again:
        assert again.consent.venues.state(BY) is VenueSwitchState.STOPPED


def test_a_key_in_the_vault_before_si9_then_go_live_starts_the_venue(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        b.consent.go_live(peer="sbweb", active={OK, BN}, release_sha256=RELEASE)
        assert b.consent.venues.state(OK) is VenueSwitchState.STARTED
        assert b.consent.venues.state(BN) is VenueSwitchState.STARTED
        assert b.consent.venues.state(BY) is VenueSwitchState.STOPPED  # no key: NOT_CONNECTED
        assert b.consent.venues.record(BY).reason is SwitchReason.NOT_CONNECTED


def test_his_stop_before_go_live_survives_go_live(tmp_path: Path) -> None:
    """mutation: GO LIVE clears HIS_STOP."""
    with book(tmp_path) as b:
        b.consent.venue_stop("OKX", actor="HUMAN", peer="sbweb", verb="venue.stop")
        b.consent.go_live(peer="sbweb", active={OK, BN}, release_sha256=RELEASE)
        assert b.consent.venues.record(OK).reason is SwitchReason.HIS_STOP
        assert not _drill_admitted(b, OK)
        assert _drill_admitted(b, BN)


def test_a_human_only_trip_survives_go_live_and_his_start_clears_it(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        b.consent.key_activated(BN, first=True, peer="sbweb", masked_key="Ab...9z")
        b.consent.trip(BN, actor="SBOX_GUARD")
        b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE)
        assert b.consent.venues.record(BN).reason is SwitchReason.HUMAN_ONLY_TRIP
        assert b.consent.start("BINANCE", peer="sbweb", active={BN}) == 1
        assert b.consent.venues.state(BN) is VenueSwitchState.STARTED


def test_venue_stop_bybit_leaves_halt_false_and_live_on_true(tmp_path: Path) -> None:
    """mutations: venue.stop sets HALT; Stop all voids consent."""
    with book(tmp_path) as b:
        b.consent.go_live(peer="sbweb", active={BY, BN}, release_sha256=RELEASE)
        b.consent.venue_stop("BYBIT", actor="HUMAN", peer="core", verb="venue.stop")
        assert not b.consent.halted
        assert b.consent.live_on()
        assert not _drill_admitted(b, BY)
        assert _drill_admitted(b, BN)
        b.consent.venue_stop("ALL", actor="HUMAN", peer="sbweb", verb="venue.stop")
        assert not b.consent.halted
        assert b.consent.live_on()
        assert b.consent.state().live_on
        assert all(b.consent.venues.state(v) is VenueSwitchState.STOPPED for v in Venue)
        stops = Stops(b.ledger, b.clock, book=b.consent)
        assert (
            latched(GateEffect.RISK_INCREASING, None, BN, stops, UnstableLatch(None, b.clock))
            is GuardCode.VENUE_STOPPED
        )


@pytest.mark.parametrize("peer", ["portal", "core", "deploy", "root"])
def test_start_and_key_activate_only_from_sbweb(tmp_path: Path, peer: str) -> None:
    """mutations: START accepted from the portal; key.activate accepted from another peer."""
    with book(tmp_path) as b:
        b.consent.venue_stop("BINANCE", actor="HUMAN", peer="sbweb", verb="venue.stop")
        with pytest.raises(SwitchPeerError):
            b.consent.start("BINANCE", peer=peer, active={BN})
        with pytest.raises(SwitchPeerError):
            b.consent.key_activated(BY, first=True, peer=peer, masked_key="Ab...9z")
        assert b.consent.venues.record(BN).reason is SwitchReason.HIS_STOP
        assert b.consent.venues.record(BY).reason is SwitchReason.NOT_CONNECTED


# --- the notary: a receipt for every act -------------------------------------------------------


def test_a_receipt_is_queued_for_every_act(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        acts = [
            (lambda: b.consent.set_identity(
                sender="bot@example.com", recipient="him@example.org",
                smtp_host="smtp.example.com", smtp_port=587, actor="ROOT_WRAPPER"),
             ["TEST_MAIL"]),
            (lambda: b.consent.key_activated(BN, first=True, peer="sbweb", masked_key="Ab...9z"),
             ["RECEIPT_KEY"]),
            (lambda: b.consent.go_live(peer="sbweb", active={BN}, release_sha256=RELEASE),
             ["RECEIPT_GO_LIVE"]),
            (lambda: b.consent.save_ceilings(numbers_of(looser()), peer="sbweb"),
             ["RECEIPT_CEILINGS"]),
            (lambda: b.consent.venue_stop("OKX", actor="HUMAN", peer="sbweb", verb="venue.stop"),
             ["RECEIPT_VENUE_STOP"]),
            (lambda: b.consent.start("OKX", peer="sbweb", active={OK}),
             ["RECEIPT_VENUE_START"]),
            (lambda: b.consent.set_recipient("him.main@example.net", peer="sbweb"),
             ["TEST_MAIL", "RECEIPT_RECIPIENT"]),
            (lambda: b.consent.halt(actor="HUMAN", peer="sbweb", verb="halt"), ["HALT"]),
        ]  # fmt: skip
        for act, expected in acts:
            before = b.outbox_ids()
            act()  # type: ignore[no-untyped-call]
            assert b.outbox_ids() == before + expected


def test_the_ceiling_values_are_decimal_strings_in_the_receipt_store(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        rows = b.ledger.read("SELECT document FROM ceiling_set WHERE version = 1")
        document = json.loads(str(rows[0][0]))
        assert document["values"]["LEVERAGE"] == "50"
        assert numbers_of(document) == b.consent.ceilings.numbers()
