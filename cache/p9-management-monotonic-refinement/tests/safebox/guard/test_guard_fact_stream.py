"""A real SafeBox shell publishes GuardFacts over its owned subscription relay."""

import json
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.safebox.consent.support import book
from tests.safebox.gate.test_verbs import world as gate_fixture  # noqa: F401 - pytest fixture
from tests.safebox.gate.wirepeer import read_frame, request_frame, served
from trader_safebox import sbx
from trader_safebox.gate.relay import Relay, serve_sbox
from trader_safebox.gate.stops import UnstableLatch
from trader_safebox.gate.venueio import VenueIo

if TYPE_CHECKING:
    from trader_safebox.guard.backstops import SqliteStars


def test_registered_guard_subscription_pushes_each_original_shell_publication(
    request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    gw = request.getfixturevalue("gate_fixture")
    relay = Relay()
    (tmp_path / "consent").mkdir()
    with book(tmp_path / "consent") as consent:
        config = replace(
            sbx.production_guard_config(consent.consent.ceilings.current()),
            stars_path=tmp_path / "stars.db",
        )
        seams = sbx.guard_seams(sbx.default_seams(), config)
        io = VenueIo(
            keys=None,
            dispatcher=seams.dispatcher,
            probe=seams.probe,
            origins=seams.origins,
            context=seams.context,
            weights=gw.gate.weights,
            relay=relay,
            events=gw.ledger,
            clock=gw.clock,
        )
        shell = sbx._guard_shell(
            seams,
            journal=gw.gate.journal,
            io=io,
            clocks=gw.gate.clocks,
            weights=gw.gate.weights,
            relay=relay,
            ledger=gw.ledger,
            clock=gw.clock,
            consent=consent.consent,
        )
        assert shell is not None
        try:
            table = sbx._verbs(
                journal=gw.gate.journal,
                pipeline=gw.gate.pipeline,
                reads=gw.reads,
                stops=gw.stops,
                unstable=UnstableLatch(None, gw.clock),
                word=lambda: "KEY_MISSING",
                seams=seams,
                ledger=gw.ledger,
                clock=gw.clock,
                consent=consent.consent,
                shell=shell,
            )
            handler = serve_sbox(gw.gate.pipeline, relay, gw.clock, table)
            with served("sbox.sock", "core", handler) as peer:
                peer.stream.sendall(request_frame("guard.facts", {"subscribe": True}))
                first = read_frame(peer.stream)
                assert first == {
                    "v": 1,
                    "verb": "guard.facts",
                    "payload": {"subscribed": True},
                }
                for _ in range(2):
                    published = shell.tick()
                    observed = read_frame(peer.stream)
                    assert observed == {
                        "v": 1,
                        "verb": "guard.facts",
                        "payload": {
                            "facts": json.loads(published.raw),
                            "sha256": published.sha256,
                        },
                    }
        finally:
            cast("SqliteStars", shell.b1.stars()).close()


def test_guard_relay_reuses_the_existing_bounded_gap_and_retirement() -> None:
    from trader_safebox.gate.relay import SUBSCRIPTION_QUEUE  # noqa: PLC0415 - tested bound

    relay = Relay()
    subscription = relay.attach_guard()
    for _ in range(SUBSCRIPTION_QUEUE + 1):
        subscription.offer("frame")
    assert subscription.drain() == [None, "frame"]
    relay.detach(subscription)
    assert not relay._subscriptions[None]
