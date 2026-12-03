"""The registered SafeBox guard fact channel carries the actual published snapshot."""

import hashlib
import json
from pathlib import Path

import pytest

from tests.safebox.consent.support import book
from tests.safebox.gate.test_verbs import world as gate_fixture  # noqa: F401 - pytest fixture
from tests.safebox.gate.wirepeer import served
from tests.safebox.guard.test_shell import world as guard_world
from trader_safebox import sbx
from trader_safebox.gate.relay import Relay, serve_sbox
from trader_safebox.gate.stops import UnstableLatch


def test_registered_guard_facts_delivers_the_original_published_snapshot(
    request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    gw = request.getfixturevalue("gate_fixture")
    guard = guard_world(journal=gw.gate.journal)
    (tmp_path / "consent").mkdir()
    with book(tmp_path / "consent") as consent:
        table = sbx._verbs(
            journal=gw.gate.journal,
            pipeline=gw.gate.pipeline,
            reads=gw.reads,
            stops=gw.stops,
            unstable=UnstableLatch(None, gw.clock),
            word=lambda: "KEY_MISSING",
            seams=sbx.default_seams(),
            ledger=gw.ledger,
            clock=gw.clock,
            consent=consent.consent,
            shell=guard.shell,
        )
        handler = serve_sbox(gw.gate.pipeline, Relay(), gw.clock, table)
        with served("sbox.sock", "core", handler) as peer:
            assert peer.ask("guard.facts", {}) is None  # no publication yet
        published = guard.shell.tick()
        assert hashlib.sha256(published.raw).hexdigest() == published.sha256
        with served("sbox.sock", "core", handler) as peer:
            assert peer.ask("guard.facts", {"unexpected": True}) is None
        with served("sbox.sock", "core", handler) as peer:
            answer = peer.ask("guard.facts", {})
    assert answer is not None
    assert answer["facts"] == json.loads(published.raw)
    assert answer["sha256"] == published.sha256
    facts = answer["facts"]
    assert isinstance(facts, dict)
    assert facts["facts_seq"] == published.facts.facts_seq
