"""Offline analysis of a wscap capture: python -I -X utf8 analyze.py <name> [offset_ms]
offset_ms = server_time - local_time (estimated, REST /time); latency = recv_local + offset - E.
"""
import gzip
import json
import statistics
import sys
import os
from collections import defaultdict, Counter

HERE = os.path.dirname(os.path.abspath(__file__))


def pct(xs, p):
    if not xs:
        return None
    xs = sorted(xs)
    i = min(len(xs) - 1, max(0, int(round(p / 100 * (len(xs) - 1)))))
    return xs[i]


def tname(v):
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, str):
        return "str"
    if v is None:
        return "null"
    if isinstance(v, list):
        return "list"
    if isinstance(v, dict):
        return "obj"
    return type(v).__name__


def types_of(obj, prefix, acc):
    if isinstance(obj, dict):
        for k, v in obj.items():
            acc[prefix + k].add(tname(v))
            if isinstance(v, dict):
                types_of(v, prefix + k + ".", acc)
            elif isinstance(v, list) and v and isinstance(v[0], dict):
                for it in v[:3]:
                    types_of(it, prefix + k + "[].", acc)
            elif isinstance(v, list) and v and isinstance(v[0], list):
                acc[prefix + k + "[][]"].add(tname(v[0][0]) if v[0] else "empty")


def load(name):
    rows = []
    with gzip.open(f"{HERE}/{name}.jsonl.gz", "rt", encoding="utf-8") as f:
        for ln in f:
            rows.append(json.loads(ln))
    meta = json.load(open(f"{HERE}/{name}.meta.json", encoding="utf-8"))
    return rows, meta


def main(name, offset_ms=0):
    rows, meta = load(name)
    t0 = meta.get("t0_wall_ns")
    print(f"== {name}  url={meta['url'][:140]}")
    print(f"   connect_ms={meta.get('connect_ms'):.0f} status={meta.get('resp_status')} elapsed={meta.get('elapsed')} frames={meta.get('frames')} close={meta.get('close_code')} {meta.get('close_reason')!r} err={meta.get('error')}")
    h = meta.get("resp_headers", {})
    print("   resp headers:", {k: v for k, v in h.items() if k.lower() in ("server", "sec-websocket-extensions", "date", "via", "x-cache", "content-type")})
    print("   pings:", [(round(p['at'], 1), round(p['rtt_ms'], 1)) for p in meta.get("pings", [])])
    streams = defaultdict(lambda: {"recv": [], "n": [], "E": [], "T": [], "elems": [], "syms": Counter(), "types": defaultdict(set), "first": None, "lat": [], "sizes": []})
    ctrl = []
    other = []
    for r in rows:
        try:
            m = json.loads(r["m"])
        except Exception:
            other.append(("nonjson", r["m"][:200], r["r"]))
            continue
        rt = r["r"]
        if isinstance(m, dict) and "stream" in m and "data" in m:
            key = m["stream"]
            d = m["data"]
            env = True
        elif isinstance(m, dict) and ("result" in m or "code" in m or "error" in m) and "e" not in m:
            ctrl.append(((rt - t0) / 1e9 if t0 else None, m))
            continue
        else:
            env = False
            d = m
            if isinstance(d, dict):
                key = "RAW:" + str(d.get("e")) + ":" + str(d.get("s", ""))
            elif isinstance(d, list) and d and isinstance(d[0], dict):
                key = "RAWARR:" + str(d[0].get("e"))
            else:
                key = "RAW?"
        s = streams[key]
        s["recv"].append(rt)
        s["n"].append(r["n"])
        if s["first"] is None:
            s["first"] = (r["m"][:1500], r["n"], env)
        items = d if isinstance(d, list) else [d]
        s["elems"].append(len(items))
        Emax = None
        for it in items:
            if isinstance(it, dict):
                if "s" in it:
                    s["syms"][it["s"]] += 1
                elif "o" in it and isinstance(it["o"], dict) and "s" in it["o"]:
                    s["syms"][it["o"]["s"]] += 1
                if len(s["recv"]) <= 300:
                    types_of(it, "", s["types"])
                if "E" in it and isinstance(it["E"], int):
                    Emax = it["E"] if Emax is None else max(Emax, it["E"])
        if Emax is not None:
            s["lat"].append(rt / 1e6 + offset_ms - Emax)
    out = {}
    print(f"   control replies ({len(ctrl)}):")
    for at, m in ctrl[:80]:
        print(f"     t={at:6.1f}  {json.dumps(m)[:300]}")
    if other:
        print("   non-json frames:", other[:5])
    for key, s in sorted(streams.items(), key=lambda kv: -len(kv[1]["recv"])):
        rec = s["recv"]
        n = len(rec)
        span = (rec[-1] - rec[0]) / 1e9 if n > 1 else 0
        gaps = [(rec[i + 1] - rec[i]) / 1e6 for i in range(n - 1)]
        meansize = statistics.mean(s["n"])
        st = {
            "msgs": n,
            "span_s": round(span, 1),
            "msgs_per_s": round((n - 1) / span, 2) if span > 0 else None,
            "bytes_mean": round(meansize),
            "bytes_p95": pct(s["n"], 95),
            "bytes_max": max(s["n"]),
            "bytes_per_s": round(sum(s["n"]) / span) if span > 0 else None,
            "gap_ms_p50": round(pct(gaps, 50), 1) if gaps else None,
            "gap_ms_p95": round(pct(gaps, 95), 1) if gaps else None,
            "gap_ms_max": round(max(gaps), 1) if gaps else None,
            "elems_mean": round(statistics.mean(s["elems"]), 2),
            "elems_max": max(s["elems"]),
            "distinct_syms": len(s["syms"]),
            "lat_ms_p50": round(pct(s["lat"], 50), 0) if s["lat"] else None,
            "lat_ms_p95": round(pct(s["lat"], 95), 0) if s["lat"] else None,
            "lat_ms_min": round(min(s["lat"]), 0) if s["lat"] else None,
            "lat_ms_max": round(max(s["lat"]), 0) if s["lat"] else None,
        }
        out[key] = st
        print(f"   [{key}] " + json.dumps(st))
        print("       first(%dB,env=%s): %s" % (s["first"][1], s["first"][2], s["first"][0][:700]))
        if s["types"]:
            print("       types:", {k: "/".join(sorted(v)) for k, v in s["types"].items()})
        if len(s["syms"]) > 1:
            c = s["syms"]
            vals = sorted(c.values())
            print(f"       per-symbol counts: n={len(c)} min={vals[0]} p10={pct(vals,10)} median={pct(vals,50)} p90={pct(vals,90)} max={vals[-1]} top5={c.most_common(5)}")
    json.dump(out, open(f"{HERE}/{name}.summary.json", "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0.0)
