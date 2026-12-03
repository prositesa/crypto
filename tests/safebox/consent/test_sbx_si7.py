"""SI7 in sbox: his ceiling store is the guard's production source (task SI7).

``bind_guard`` puts the store's CeilingView, his LIVE consent and HALT into the guard runtime and
keeps them there after every committed act: his Save applies at once in both directions and keeps
LIVE; a guard step-up keeps LIVE; HALT voids LIVE. ``main`` serves ``production_seams``, whose
GuardConfig is built from the store's CeilingView. An unattested ceiling version refuses the
start of sbox. The review fixes: each venue's switch record reaches G3 and GuardFacts (state and
reason); GO LIVE and START read the guard's own PermissionBook; a withdrawal permission ON trips
the venue until a fresh OFF read and his START; the digest, the release sha256, SMTP over the
vault password and the root verbs are composed.
"""

import hashlib
import inspect
import io
import sqlite3
import sys
import tempfile
import threading
import uuid
from contextlib import redirect_stderr
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.safebox import guard_support as gs
from tests.safebox.consent.support import RELEASE, Book, book
from tests.safebox.consent.test_ceilings_consent import looser
from tests.safebox.gate.fakes import BOOT_A, FakeClock
from tests.safebox.guard import support
from trader_safebox.codes import GuardCode
from trader_safebox.consent.acts import RootActs
from trader_safebox.consent.ceilings import CeilingSet, document_of, numbers_of
from trader_safebox.consent.live import ActRefusedError
from trader_safebox.consent.permissions import FRESH_OFF_NS, Outcome, PermissionRead
from trader_safebox.guard.facts import FactsPublisher
from trader_safebox.ledger import LedgerKind
from trader_safebox.mail.smtp import SmtpTransport
from trader_safebox.wire import Ladder, PermissionState, Venue, VenueSwitchState

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="sbx is the Linux entry point")
if sys.platform == "linux":
    from trader_safebox import sbx
    from trader_safebox.gate.rootsock import root_handlers, root_verbs

OFF_READ = PermissionRead(outcome=Outcome.OFF, fingerprint="key:sha256:" + "a" * 64)
ON_READ = PermissionRead(outcome=Outcome.ON, fingerprint="key:sha256:" + "a" * 64)


def rig_numbers() -> CeilingSet:
    """His numbers as the guard rig's CeilingView holds them (spread 20 bps, slippage 15)."""
    view = gs.ceilings()
    return CeilingSet(
        values=view.values,
        gap_budget_on=view.gap_budget_on,
        liquidity=view.liquidity,
        max_slippage_bps=view.max_slippage_bps,
        allowed_families=view.allowed_families,
    )


def tight(numbers: CeilingSet) -> CeilingSet:
    document = document_of(numbers)
    values = dict(document["values"])  # type: ignore[call-overload]
    values["RISK_PER_TRADE"] = "0.0001"
    return numbers_of({**document, "values": values})


def live(rig: support.Rig) -> bool:
    return rig.runtime.switches.live_on


def judge(rig: support.Rig, sha: str, size: str = "0.1") -> GuardCode | None:
    rig.publish()
    envelope = replace(rig.envelope(), ceiling_set_sha256=sha)
    return rig.runtime.judge(support.entry(size=size), envelope)[1]


def test_the_store_is_the_guards_source_and_his_save_applies_at_once(tmp_path: Path) -> None:
    rig = support.rig()
    with book(tmp_path, seed=rig_numbers()) as b:
        shell = SimpleNamespace(runtime=rig.runtime, publisher=rig.publisher)
        sbx.bind_guard(b.consent, shell)  # type: ignore[arg-type]
        first = b.consent.ceilings.current()
        assert rig.runtime.ceilings == first
        assert not live(rig)  # no GO LIVE press yet
        assert judge(rig, first.sha256) is GuardCode.LIVE_OFF
        consent_id = b.consent.go_live(peer="sbweb", active={Venue.BINANCE}, release_sha256=RELEASE)
        assert live(rig)
        assert judge(rig, first.sha256) is None
        assert rig.published[-1].facts.consent_id == consent_id
        assert rig.published[-1].facts.ceiling_set_sha256 == first.sha256

        saved = b.consent.save_ceilings(tight(b.consent.ceilings.numbers()), peer="sbweb")
        assert rig.runtime.ceilings == saved.new  # at once, with no restart
        assert judge(rig, saved.new.sha256) is not None  # the tighter ceiling refuses it
        assert rig.runtime.switches.live_on  # LIVE stays
        assert rig.published[-1].facts.ceiling_set_sha256 == saved.new.sha256
        assert rig.published[-1].facts.consent_id == consent_id

        loosened = b.consent.save_ceilings(rig_numbers(), peer="sbweb")
        assert judge(rig, loosened.new.sha256) is None  # and at once the other way
        assert rig.runtime.switches.live_on


def test_a_guard_step_up_keeps_live(tmp_path: Path) -> None:
    rig = support.rig()
    with book(tmp_path, seed=rig_numbers()) as b:
        sbx.bind_guard(b.consent, SimpleNamespace(runtime=rig.runtime, publisher=rig.publisher))  # type: ignore[arg-type]
        b.consent.go_live(peer="sbweb", active={Venue.BINANCE}, release_sha256=RELEASE)
        before = rig.runtime.steps.step(Venue.BINANCE, Ladder.FAST)
        rig.runtime.steps = gs.steps_at(fast="0.06")
        assert rig.runtime.steps.step(Venue.BINANCE, Ladder.FAST) != before
        assert b.consent.live_on()
        assert rig.runtime.switches.live_on
        assert rig.publish().facts.live_on


def test_halt_voids_live_in_the_guard_and_go_live_restores_it(tmp_path: Path) -> None:
    rig = support.rig()
    with book(tmp_path, seed=rig_numbers()) as b:
        sbx.bind_guard(b.consent, SimpleNamespace(runtime=rig.runtime, publisher=rig.publisher))  # type: ignore[arg-type]
        b.consent.go_live(peer="sbweb", active={Venue.BINANCE}, release_sha256=RELEASE)
        b.consent.halt(actor="HUMAN", peer="portal", verb="live.stop")
        facts = rig.publish().facts
        assert (facts.halt, facts.live_on) == (True, False)
        assert (rig.runtime.switches.halt, rig.runtime.switches.live_on) == (True, False)
        b.consent.go_live(peer="sbweb", active={Venue.BINANCE}, release_sha256=RELEASE)
        assert (rig.runtime.switches.halt, rig.runtime.switches.live_on) == (False, True)


def test_main_serves_the_production_seams_built_from_the_store(tmp_path: Path) -> None:
    # SI9 (1c7ed9bcb) routes main's normal serve through _serve_main, which hands the seams on.
    assert "_serve_main(layout, clock, production_seams())" in inspect.getsource(sbx.main)
    assert "default_seams()" not in inspect.getsource(sbx.main)
    assert "seams=seams)" in inspect.getsource(sbx._serve_main)
    assert "default_seams()" not in inspect.getsource(sbx._serve_main)
    seams = sbx.production_seams()
    assert seams.guard_config is sbx.production_guard_config
    with book(tmp_path) as b:
        view = b.consent.ceilings.current()
        config = sbx.production_guard_config(view)
        assert config.ceilings is view
        assert not config.switches.live_on
        assert config.meta == {}  # no instrument row authorized yet: entries fail closed
        assert config.steps.entries


def test_serve_refuses_to_start_on_an_unattested_ceiling_version() -> None:
    root = Path(tempfile.mkdtemp(prefix="si7-sbx-"))
    (root / "state").mkdir()
    layout = sbx.Layout(
        state=root / "state",
        local_run=root,
        gate_address="\0si7-peer-" + uuid.uuid4().hex,
        root_address="\0si7-peer-" + uuid.uuid4().hex,
    )
    with book(root / "state"):
        pass  # version 1, attested
    db = sqlite3.connect(root / "state" / "sbox.db")
    try:
        raised = document_of(numbers_of(looser({"LEVERAGE": "50", "RISK_PER_TRADE": "1"})))
        import json  # noqa: PLC0415 - local to this one tamper

        constants = db.execute("SELECT constants FROM ceiling_set WHERE version = 1").fetchone()
        db.execute(
            "INSERT INTO ceiling_set (version, sha256, document, constants, actor, at_ns) "
            "VALUES (2, ?, ?, ?, 'HUMAN_SAFEBOX', 1)",
            ("e" * 64, json.dumps(raised, sort_keys=True, separators=(",", ":")), constants[0]),
        )
        db.commit()
    finally:
        db.close()
    errors = io.StringIO()
    with redirect_stderr(errors):
        code = sbx.serve(
            layout, clock=FakeClock(), boot_id=BOOT_A, stop=threading.Event(),
            seams=sbx.production_seams(),
        )  # fmt: skip
    assert code == sbx.EXIT_FAILED
    assert "CONSENT_UNATTESTED" in errors.getvalue()
    assert not (layout.local_run / "status.json").exists()  # no socket was ever served


# --- review fixes: the venue switch in the guard, G2 for GO LIVE and START, the composition ---


def bound(b: Book, rig: support.Rig) -> None:
    sbx.bind_guard(b.consent, SimpleNamespace(runtime=rig.runtime, publisher=rig.publisher))  # type: ignore[arg-type]


def switch_fact(rig: support.Rig) -> tuple[VenueSwitchState, str | None]:
    found = rig.publish().facts.venues[Venue.BINANCE].venue_switch
    return found.state, found.reason


def test_the_guard_holds_his_venue_switch_and_g3_refuses_a_stopped_venue(tmp_path: Path) -> None:
    rig = support.rig()
    with book(tmp_path, seed=rig_numbers()) as b:
        bound(b, rig)
        sha = b.consent.ceilings.current().sha256
        assert switch_fact(rig) == (VenueSwitchState.STOPPED, "NOT_CONNECTED")
        b.consent.go_live(peer="sbweb", active=set(), release_sha256=RELEASE)
        assert judge(rig, sha) is GuardCode.VENUE_STOPPED  # LIVE, but Binance has no key yet
        b.consent.go_live(peer="sbweb", active={Venue.BINANCE}, release_sha256=RELEASE)
        assert switch_fact(rig) == (VenueSwitchState.STARTED, None)
        assert judge(rig, sha) is None
        b.consent.venue_stop("BINANCE", actor="HUMAN", peer="portal", verb="venue.stop")
        assert rig.runtime.switches.live_on  # his STOP never voids LIVE ...
        assert judge(rig, sha) is GuardCode.VENUE_STOPPED  # ... and G3 refuses at once
        assert switch_fact(rig) == (VenueSwitchState.STOPPED, "HIS_STOP")
        b.consent.start("BINANCE", peer="sbweb", active={Venue.BINANCE})
        assert switch_fact(rig) == (VenueSwitchState.STARTED, None)
        assert judge(rig, sha) is None


def test_go_live_reads_the_guards_own_permission_book(tmp_path: Path) -> None:
    rig = support.rig()
    with book(tmp_path, seed=rig_numbers()) as b:
        bound(b, rig)
        rig.clock.advance(FRESH_OFF_NS / 1e9 + 1)  # the last OFF read is no longer fresh
        with pytest.raises(ActRefusedError):
            b.consent.go_live(peer="sbweb", active={Venue.BINANCE}, release_sha256=RELEASE)
        assert not rig.runtime.switches.live_on
        rig.runtime.permissions.observe(Venue.BINANCE, OFF_READ, rig.clock.now_ns)
        b.consent.go_live(peer="sbweb", active={Venue.BINANCE}, release_sha256=RELEASE)
        assert rig.runtime.switches.live_on


def test_a_withdrawal_permission_on_trips_the_venue_until_a_fresh_off_and_his_start(
    tmp_path: Path,
) -> None:
    rig = support.rig()
    bn = Venue.BINANCE
    with book(tmp_path, seed=rig_numbers()) as b:
        bound(b, rig)
        shell: Any = SimpleNamespace(runtime=rig.runtime, publisher=rig.publisher)
        b.consent.go_live(peer="sbweb", active={bn}, release_sha256=RELEASE)
        assert sbx.trip_on_permission(b.consent, shell) == ()
        rig.runtime.permissions.observe(bn, ON_READ, rig.clock.now_ns)
        assert sbx.trip_on_permission(b.consent, shell) == (bn,)
        assert sbx.trip_on_permission(b.consent, shell) == ()  # once per ON
        assert switch_fact(rig) == (VenueSwitchState.STOPPED, "HUMAN_ONLY_TRIP")
        assert b.ledger.rows(LedgerKind.VENUE_SWITCH)[-1][1]["actor"] == sbx.TRIP_PERMISSION_ON
        with pytest.raises(ActRefusedError):  # no OFF read since the ON
            b.consent.start("BINANCE", peer="sbweb", active={bn})
        rig.clock.advance(1)
        rig.runtime.permissions.observe(bn, OFF_READ, rig.clock.now_ns)
        assert b.consent.start("BINANCE", peer="sbweb", active={bn}) == 1
        assert switch_fact(rig) == (VenueSwitchState.STARTED, None)
        now = rig.clock.now_ns
        assert rig.runtime.permissions.state(bn, now) is PermissionState.OFF  # START cleared it
        assert sbx.trip_on_permission(b.consent, shell) == ()


def test_the_daily_digest_waits_for_guard_facts(tmp_path: Path) -> None:
    rig = support.rig()
    with book(tmp_path, seed=rig_numbers()) as b:
        assert not sbx.queue_digest(b.consent, None)
        unpublished: Any = SimpleNamespace(publisher=FactsPublisher(rig.runtime))
        assert not sbx.queue_digest(b.consent, unpublished)  # no GuardFacts yet
        rig.publish()
        published: Any = SimpleNamespace(publisher=rig.publisher)
        assert sbx.queue_digest(b.consent, published)
        assert b.outbox_ids()[-1] == "DAILY_DIGEST"


def test_production_seams_carry_the_image_release_sha256() -> None:
    manifest = Path(sbx.__file__).resolve().parent / "data" / "MANIFEST.toml"
    expected = hashlib.sha256(manifest.read_bytes()).hexdigest()
    assert sbx.production_seams().release_sha256() == expected
    assert sbx.default_seams().release_sha256() == ""  # refused by GO LIVE


def test_the_mailer_is_smtp_over_the_vault_password_and_the_root_verbs_are_composed(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        seams = replace(sbx.default_seams(), mail_password=lambda: "not-a-real-password")
        consent, mailer = sbx.compose_consent(b.ledger, b.clock, seams)
        assert mailer is not None
        assert isinstance(mailer._transport, SmtpTransport)  # the composed seam
        assert sbx.compose_consent(b.ledger, b.clock, sbx.default_seams())[1] is None
        table = root_handlers(RootActs(consent).handlers())
        assert set(table) == {"mail.set", "phrase.set"}
        assert set(table) <= root_verbs()
