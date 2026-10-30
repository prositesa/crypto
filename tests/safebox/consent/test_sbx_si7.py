"""SI7 in sbox: his ceiling store is the guard's production source (task SI7).

``bind_guard`` puts the store's CeilingView, his LIVE consent and HALT into the guard runtime and
keeps them there after every committed act: his Save applies at once in both directions and keeps
LIVE; a guard step-up keeps LIVE; HALT voids LIVE. ``main`` serves ``production_seams``, whose
GuardConfig is built from the store's CeilingView. An unattested ceiling version refuses the
start of sbox.
"""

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

import pytest

from tests.safebox import guard_support as gs
from tests.safebox.consent.support import RELEASE, book
from tests.safebox.consent.test_ceilings_consent import looser
from tests.safebox.gate.fakes import BOOT_A, FakeClock
from tests.safebox.guard import support
from trader_safebox.codes import GuardCode
from trader_safebox.consent.ceilings import CeilingSet, document_of, numbers_of
from trader_safebox.wire import Ladder, LadderScope

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="sbx is the Linux entry point")
if sys.platform == "linux":
    from trader_safebox import sbx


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
        consent_id = b.consent.go_live(peer="sbweb", active=set(), release_sha256=RELEASE)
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
        b.consent.go_live(peer="sbweb", active=set(), release_sha256=RELEASE)
        before = rig.runtime.steps.step(LadderScope.GLOBAL, Ladder.FAST)
        rig.runtime.steps = gs.steps_at(fast="0.06")
        assert rig.runtime.steps.step(LadderScope.GLOBAL, Ladder.FAST) != before
        assert b.consent.live_on()
        assert rig.runtime.switches.live_on
        assert rig.publish().facts.live_on


def test_halt_voids_live_in_the_guard_and_go_live_restores_it(tmp_path: Path) -> None:
    rig = support.rig()
    with book(tmp_path, seed=rig_numbers()) as b:
        sbx.bind_guard(b.consent, SimpleNamespace(runtime=rig.runtime, publisher=rig.publisher))  # type: ignore[arg-type]
        b.consent.go_live(peer="sbweb", active=set(), release_sha256=RELEASE)
        b.consent.halt(actor="HUMAN", peer="portal", verb="live.stop")
        facts = rig.publish().facts
        assert (facts.halt, facts.live_on) == (True, False)
        assert (rig.runtime.switches.halt, rig.runtime.switches.live_on) == (True, False)
        b.consent.go_live(peer="sbweb", active=set(), release_sha256=RELEASE)
        assert (rig.runtime.switches.halt, rig.runtime.switches.live_on) == (False, True)


def test_main_serves_the_production_seams_built_from_the_store(tmp_path: Path) -> None:
    assert "seams=production_seams()" in inspect.getsource(sbx.main)
    assert "default_seams()" not in inspect.getsource(sbx.main)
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

        db.execute(
            "INSERT INTO ceiling_set (version, sha256, document, actor, at_ns) "
            "VALUES (2, ?, ?, 'HUMAN_SAFEBOX', 1)",
            ("e" * 64, json.dumps(raised, sort_keys=True, separators=(",", ":"))),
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
