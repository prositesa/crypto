"""The golden streams and the oracle's expected decisions (plan L10: never product output).

``build_goldens`` runs ONLY the oracle (``oracles/fraction_eval.py``) on the FX-3 shapes, the
G-T09 calm window and the captured G-T01 stream, with the plans renamed to their ``pln_`` ids, and
returns the document that ``data/goldens.json`` holds. A test rebuilds it and compares byte for
byte, so the file is reproducible from the oracle alone; other tests compare the product with it.

Write the file (from the project root):

    python -c "from tests.unit.trigger.support.goldens import write_goldens; write_goldens()"
"""

import gzip
import json
from decimal import Decimal
from pathlib import Path
from typing import Final

from tests.unit.trigger.oracles import fraction_eval as oracle
from tests.unit.trigger.support.bridge import World, oracle_run, paired
from tests.unit.trigger.support.plans import T0, oplan
from tests.unit.trigger.support.streams import (
    EPOCH,
    LINEAGE_REF,
    SHAPES,
    arming_sheet,
    expand,
    reference_plans,
)

DATA: Final = Path(__file__).resolve().parent.parent / "data"
GOLDENS_PATH: Final = DATA / "goldens.json"
GT01_PATH: Final = DATA / "gt01_btc_w1.json.gz"
FX3_WORLD: Final = World(
    sheets=(arming_sheet(),), catalogue=frozenset({LINEAGE_REF}), families={"ALTUSDT": "CRYPTO"}
)
CALM_SYMBOLS: Final = tuple(f"S{i:02d}USDT" for i in range(10))
CALM_EVENTS: Final = 20_000
CALM_PLANS: Final = 50
BTC: Final = "BTCUSDT"


def _cents(value: int) -> str:
    return f"{value // 100}.{value % 100:02d}"


class _Lcg:
    def __init__(self, seed: int) -> None:
        self.x = seed

    def next(self) -> int:
        self.x = (1103515245 * self.x + 12345) % 2**31
        return self.x


def calm_stream() -> list[oracle.Event]:
    """G-T09: 20,000 trades of 10 symbols around 100.00 (the self-test's seeded walk)."""
    rng = _Lcg(12345)
    price = dict.fromkeys(CALM_SYMBOLS, 10_000)
    events: list[oracle.Event] = []
    seq = 200_000
    for symbol in CALM_SYMBOLS:
        for row in oracle.ok_guards([symbol], T0, seq0=seq):
            events.append(row)
            seq += 1
    e = T0 + 1
    for _ in range(CALM_EVENTS):
        e += rng.next() % 7
        symbol = CALM_SYMBOLS[rng.next() % 10]
        price[symbol] += rng.next() % 7 - 3
        seq += 1
        rx = e + 100 + rng.next() % 80
        events.append(oracle.Event(seq, "trade", e, rx, symbol, p=_cents(price[symbol])))
    return events


def calm_plans() -> list[oracle.Plan]:
    """G-T09: 50 cross plans (alternating CROSS_UP LONG and CROSS_DOWN SHORT) on the 10 symbols."""
    plans: list[oracle.Plan] = []
    for i in range(CALM_PLANS):
        symbol = CALM_SYMBOLS[i % 10]
        level = _cents(10_000 + i % 7 - 3)
        op = "CROSS_UP" if i % 2 == 0 else "CROSS_DOWN"
        pred = oracle.Pred("PRICE_CROSS", op, level, "PRICE", source="LAST")
        plans.append(
            oplan(
                f"c{i:02d}",
                (pred,),
                symbol=symbol,
                side="LONG" if i % 2 == 0 else "SHORT",
                activated=T0 + (i * 997) % 20_000,
                until=T0 + 30_000 + (i * 7919) % 40_000,
            )
        )
    return [paired(plan)[0] for plan in plans]


def gt01_fixture() -> dict[str, object]:
    with gzip.open(GT01_PATH, "rt", encoding="utf-8") as handle:
        loaded: dict[str, object] = json.load(handle, parse_float=Decimal)
    return loaded


GT01_ACTIVATION: Final = 1_792_090_427_000
"""18:53:47.000 UTC, the start of the captured 20 s window."""


def gt01_stream() -> list[oracle.Event]:
    """G-T01: the captured BTCUSDT bars (each at its close, the 18:53 bar at the WebSocket close
    event's E) and the captured aggTrades (receipt = the local receive time, cut to ms)."""
    doc = gt01_fixture()
    rows, trades, closed = doc["kline_rows"], doc["trades"], doc["closed_kline"]
    assert isinstance(rows, list)
    assert isinstance(trades, list)
    assert isinstance(closed, dict)
    timed: list[tuple[int, int, oracle.Event]] = []
    for row in rows:
        open_ms, close_ms = int(row[0]), int(row[6])
        e = int(closed["E"]) if open_ms == closed["open_ms"] else close_ms + 1
        bar = oracle.Event(
            0,
            "bar",
            e,
            e,
            BTC,
            q=str(row[7]),
            tf="1m",
            open_ms=open_ms,
            close_ms=close_ms,
            Q=str(row[10]),
        )
        timed.append((e, 0, bar))
    for e, _t, p, _q, rt in trades:
        timed.append((int(e), 1, oracle.Event(0, "trade", int(e), int(rt), BTC, p=str(p))))
    events = oracle.ok_guards([BTC], GT01_ACTIVATION - 1, seq0=1)
    seq = len(events)
    for _e, _order, row in sorted(timed, key=lambda item: (item[0], item[1])):
        seq += 1
        events.append(
            oracle.Event(
                seq,
                row.type,
                row.E,
                row.rx,
                row.symbol,
                p=row.p,
                q=row.q,
                tf=row.tf,
                open_ms=row.open_ms,
                close_ms=row.close_ms,
                Q=row.Q,
            )
        )
    return events


def gt01_plans() -> list[oracle.Plan]:
    """VR_LE: CROSS_UP 82332.0 while VOLUME_RATIO(1m, 1 bar) <= 0.5 (TRUE only once the 18:53 bar
    closed); VR_GE: the same cross while it is >= 0.5 (TRUE only before)."""
    cross = oracle.Pred("PRICE_CROSS", "CROSS_UP", "82332.0", "PRICE", source="LAST")
    plans = [
        oplan(
            name,
            (cross, oracle.Pred("VOLUME_RATIO", op, "0.5", "RATIO", tf="1m", window_s=60)),
            symbol=BTC,
            activated=GT01_ACTIVATION,
            until=GT01_ACTIVATION + 600_000,
        )
        for name, op in (("VR_LE", "LE"), ("VR_GE", "GE"))
    ]
    return [paired(plan)[0] for plan in plans]


def _rows(decisions: list[oracle.Decision]) -> list[list[object]]:
    return oracle.decision_rows(decisions)


def build_goldens() -> dict[str, object]:
    fx3: dict[str, object] = {}
    plans = [paired(plan)[0] for plan in reference_plans()]
    names = dict(zip((p.plan_id for p in plans), ("PUMP_LONG", "PUMP_REDUCE"), strict=True))
    for name, shape in SHAPES.items():
        events = expand(shape)
        decisions = oracle_run(plans, events, FX3_WORLD)
        fx3[name] = {
            "events": len(events),
            "decision_hash": oracle.decisions_hash(decisions),
            "decisions": _rows(decisions),
            "t_ms": [events[d.seq - 1].E - EPOCH for d in decisions],
        }
    calm = oracle_run(calm_plans(), calm_stream(), World())
    gt01_events = gt01_stream()
    gt01 = oracle_run(gt01_plans(), gt01_events, World())
    return {
        "label": "SYNTHETIC (FX-3, G-T09) and CAPTURED (G-T01); expected decisions of the oracle only",
        "fx3": {"plans": names, "shapes": fx3},
        "gt09": {
            "decision_hash": oracle.decisions_hash(calm),
            "fires": sum(1 for d in calm if d.kind == "FIRE"),
            "decisions": len(calm),
        },
        "gt01": {
            "events": len(gt01_events),
            "decision_hash": oracle.decisions_hash(gt01),
            "decisions": _rows(gt01),
        },
    }


def goldens_text() -> str:
    return json.dumps(build_goldens(), indent=1, sort_keys=True) + "\n"


def write_goldens() -> None:
    GOLDENS_PATH.write_text(goldens_text(), encoding="utf-8", newline="\n")
