"""DIAGNOSTIC ONLY (never merged): the REST timeline of one captured case replay."""

import json

from tests.integration.marketdata.cases import case_recording
from tests.integration.marketdata.replay import Replay
from tests.unit.domain.order_book_support import load_case


def test_diag_case_rest_timeline() -> None:
    case = load_case("btcusdt_straddle")
    recording = case_recording(case)
    speed = int(case.stream.rsplit("@", 1)[1].removesuffix("ms"))
    replay = Replay(
        recording,
        settings_overrides={
            "book_snapshot_limit": case.requested_limit,
            "book_min_levels": 3,
            "depth_speed_ms": speed,
        },
        policy_overrides={"verify_interval_s": 10},
    )
    result = replay.run()
    rest = replay.rest
    origin = replay.rig.clock
    del origin
    calls = [(c.name, repr(c.argument)[:48], c.at_mono_ns // 1_000_000) for c in rest.calls]
    inner = replay.rig.owned_clock.metered._inner  # noqa: SLF001 - diagnostic read only
    diagnostics = getattr(inner, "diagnostics", None)
    faults = None if diagnostics is None else repr(diagnostics())[:1500]
    record = {
        "inner": type(inner).__name__,
        "books": sorted(result.books),
        "captured_served": rest.captured_served,
        "derived_served": rest.derived_served[:20],
        "calls_total": len(calls),
        "calls": calls[:120],
        "client": faults,
        "watched": list(replay.rig.hub.watched),
        "requested_limit": case.requested_limit,
    }
    raise AssertionError("CLKREAL-DIAG " + json.dumps(record, default=str))
