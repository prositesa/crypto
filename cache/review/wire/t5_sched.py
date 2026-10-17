import collections, json, sys, datetime
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/wire")
from frames import all_frames
from trader_domain.market_models import SessionState, SessionType, TradingSchedule, parse_session_type
from trader_domain.contract_family import SessionGroup, parse_session_group
D = "C:/Users/NSDAA/CRYPTO/.cache/design"
for path in (f"{D}/usdm-rest/out/43_tradingSchedule.json", f"{D}/dq-rules/fapi_tradingSchedule.json"):
    body = json.load(open(path, encoding="utf-8"))
    print("==", path.split("/")[-1], "keys", list(body), "updateTime", body.get("updateTime"))
    states = []; types = collections.Counter(); groups = collections.Counter(); bad = 0
    for g, v in body["marketSchedules"].items():
        grp = parse_session_group(g)
        groups[(g, grp.value if grp else None, len(v["sessions"]))] += 1
        for s in v["sessions"]:
            types[s["type"]] += 1
            try:
                states.append(SessionState(group=grp, session_type=parse_session_type(s["type"]), start_ms=s["startTime"], end_ms=s["endTime"]))
            except Exception as exc:
                bad += 1; print("  BAD", g, s, exc)
    print("  groups:", dict(groups)); print("  types:", dict(types), "unknown types:", [t for t in types if parse_session_type(t) is SessionType.UNKNOWN])
    sched = TradingSchedule(sessions=tuple(states), fetched_utc_ns=1, update_ms=body.get("updateTime"))
    # ambiguity census at every 10 minutes across the window
    lo = min(s.start_ms for s in states); hi = max(s.end_ms for s in states)
    amb = collections.Counter(); none = collections.Counter(); one = collections.Counter()
    for g in {s.group for s in states}:
        gs = [s for s in states if s.group is g]
        for m in range(lo, hi, 600_000):
            hit = [s for s in gs if s.contains(m)]
            (amb if len(hit) > 1 else none if not hit else one)[g.value] += 1
    print("  state_at over the window: single", dict(one), "none", dict(none), "ambiguous", dict(amb))
    # contiguity check
    for g in sorted({s.group for s in states}, key=lambda x: x.value):
        gs = sorted((s for s in states if s.group is g), key=lambda s: s.start_ms)
        overl = sum(1 for a, b in zip(gs, gs[1:]) if b.start_ms < a.end_ms); gaps = sum(1 for a, b in zip(gs, gs[1:]) if b.start_ms > a.end_ms)
        print(f"    {g.value:10s} sessions {len(gs):3d} overlaps {overl} gaps {gaps}")
# stream tradingSession vs REST schedule
body = json.load(open(f"{D}/usdm-rest/out/43_tradingSchedule.json", encoding="utf-8"))
rest = {(g, s["startTime"], s["endTime"], s["type"]) for g, v in body["marketSchedules"].items() for s in v["sessions"]}
EVT = {"EquityUpdate": "EQUITY", "CommodityUpdate": "COMMODITY", "KR_EquityUpdate": "KR_EQUITY", "HK_EquityUpdate": "HK_EQUITY", "CN_EquityUpdate": "CN_EQUITY", "FXUpdate": "FX"}
seen = collections.Counter()
for fr in all_frames():
    if "tradingSession" not in fr.text: continue
    try: d = json.loads(fr.text)
    except Exception: continue
    if d.get("stream") != "tradingSession": continue
    x = d["data"]
    key = (EVT[x["e"]], x["t"], x["T"], x["S"])
    seen[(key in rest, key)] += 1
for (inrest, key), n in sorted(seen.items(), key=str):
    print("  stream session", key, "in REST schedule:", inrest, "x", n, [datetime.datetime.fromtimestamp(key[1]/1000, datetime.UTC).strftime('%m-%d %H:%M'), datetime.datetime.fromtimestamp(key[2]/1000, datetime.UTC).strftime('%m-%d %H:%M')])
