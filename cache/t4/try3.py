import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.unit.domain.order_book_support import CASE_NAMES, load_case  # noqa: E402

for name in CASE_NAMES:
    case = load_case(name)
    ev = case.raw_events
    snap_id = case.snapshot_id
    consecutive = sum(1 for a, b in zip(ev, ev[1:], strict=False) if b["U"] == a["u"] + 1)
    chain_ok = all(b["pu"] == a["u"] for a, b in zip(ev, ev[1:], strict=False))
    first_ge = next((i for i, e in enumerate(ev) if e["u"] >= snap_id), None)
    cover = ev[first_ge] if first_ge is not None else None
    if cover is None:
        kind = "none"
    elif cover["U"] < snap_id < cover["u"]:
        kind = "straddle"
    elif cover["U"] == snap_id == cover["u"]:
        kind = "single_id"
    elif cover["u"] == snap_id:
        kind = "equal_end"
    elif cover["U"] == snap_id:
        kind = "U==L"
    elif cover["pu"] == snap_id:
        kind = "prev_id"
    else:
        kind = "other"
    spot_first = next((e for e in ev if e["u"] > snap_id), None)
    spot_ok = spot_first is not None and spot_first["U"] <= snap_id + 1 <= spot_first["u"]
    dup_prices = False
    for e in ev:
        for side in ("b", "a"):
            ps = [p for p, q in e[side]]
            if len({__import__("decimal").Decimal(p) for p in ps}) != len(ps):
                dup_prices = True
    print(
        name,
        "events",
        len(ev),
        "k",
        case.snapshot_after,
        "first_ge",
        first_ge,
        kind,
        "consecutive",
        consecutive,
        "chain_ok",
        chain_ok,
        "spot_ok",
        spot_ok,
        "dupprices",
        dup_prices,
    )
