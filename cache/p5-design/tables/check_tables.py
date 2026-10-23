"""Independent checker for the P5-P2 tables (reads only the JSON files and the cited files).

Run:  C:/Python314/python.exe -I check_tables.py [--cache=DIR] [--repo=DIR]
Exit 0 when every citation resolves (line N of the cited file contains the anchor), every row has
the required fields, and every cross-reference exists. Prints counts. Shares no code with build_tables.py.
Roots: it looks upward from its own folder for the first directory holding p5-design/PLAN.md (directly or
in its .cache) as CACHE, with REPO = CACHE's parent; sources.json's recorded roots are only a fallback.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TABLES = ("wire_facts.json", "rc_ft.json", "ex_t.json")
WIRE_REQUIRED = ("id", "group", "venue", "basis", "dapi_half", "title", "bx", "request", "state", "expect", "fact_status",
                 "plan", "doc", "kills")
SCEN_REQUIRED = ("id", "title", "gate", "owners", "expected", "fact_status", "plan", "doc", "doc_text", "wire_facts",
                 "wire_unverified", "wire_dapi_unverified")
STATUSES = {"VERIFIED", "VERIFIED_LIVE", "UNVERIFIED", "NOT_APPLICABLE"}
GATES = {"P5", "P5_STATIC", "P6", "P19", "VOID", "OUTSIDE_P5_SET"}
VENUES = {"FAPI", "DAPI", "BOTH", "SPOT"}
BASES = {"EXCHANGE", "TRANSPORT_MODEL", "FAKE_RULE"}
COINM_PAGES = {"CM-ERR", "CM-GI", "CM-UDS", "S9"}


def load(name: str) -> dict:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def roots_for(argv: list[str], recorded: dict[str, str]) -> dict[str, Path]:
    opts = dict(a[2:].split("=", 1) for a in argv if a.startswith("--") and "=" in a)
    cache = Path(opts["cache"]) if "cache" in opts else None
    if cache is None:
        for p in (HERE, *HERE.parents):
            hit = next((c for c in (p, p / ".cache") if (c / "p5-design" / "PLAN.md").is_file()), None)
            if hit is not None:
                cache = hit
                break
    if cache is None:
        print("WARN no p5-design/PLAN.md above this folder; using the roots recorded in sources.json")
        return {k: Path(v) for k, v in recorded.items()}
    repo = Path(opts["repo"]) if "repo" in opts else cache.parent
    return {"CACHE": cache, "REPO": repo}


def walk_citations(node, path="$"):
    if isinstance(node, dict):
        if {"file", "line", "anchor"} <= node.keys():
            yield path, node
        for k, v in node.items():
            yield from walk_citations(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk_citations(v, f"{path}[{i}]")


def main(argv: list[str]) -> int:
    errs: list[str] = []
    warns: list[str] = []
    sources = load("sources.json")
    roots = roots_for(argv, sources["meta"]["roots"])
    cache: dict[str, list[str]] = {}

    def lines(ref: str) -> list[str]:
        if ref not in cache:
            root, rel = ref.split(":", 1)
            cache[ref] = (roots[root] / rel).read_text(encoding="utf-8").splitlines()
        return cache[ref]

    for ref, info in sources["files"].items():
        root, rel = ref.split(":", 1)
        data = (roots[root] / rel).read_bytes()
        if hashlib.sha256(data).hexdigest() != info["sha256"]:
            warns.append(f"{ref} changed since the build (citations are still checked by anchor below)")

    tables = {n: load(n) for n in TABLES}
    n_cites = 0
    for name, table in tables.items():
        for path, c in walk_citations(table):
            n_cites += 1
            ls = lines(c["file"])
            n = c["line"]
            if not (1 <= n <= len(ls)) or c["anchor"] not in ls[n - 1]:
                errs.append(f"{name} {path}: line {n} of {c['file']} does not contain {c['anchor']!r}")

    wire = tables["wire_facts.json"]
    wire_ids = [r["id"] for r in wire["rows"]]
    if len(wire_ids) != len(set(wire_ids)):
        errs.append("wire_facts: duplicate ids")
    switch_names = {s["name"] for s in wire["switches"]}
    fault_names = {f["name"] for f in wire["faults"]}
    official = set(sources["official_sources"])
    for r in wire["rows"]:
        for f in WIRE_REQUIRED:
            if f not in r:
                errs.append(f"{r.get('id')}: missing {f}")
        if r["fact_status"] not in STATUSES - {"NOT_APPLICABLE"}:
            errs.append(f"{r['id']}: bad status {r['fact_status']}")
        if r["fact_status"] == "UNVERIFIED" and not r.get("unverified"):
            errs.append(f"{r['id']}: UNVERIFIED without reason")
        if not r["plan"]:
            errs.append(f"{r['id']}: no plan citation")
        if not r["doc"] and not r["bx"]:
            errs.append(f"{r['id']}: no official source")
        for d in r["doc"]:
            if "src" in d and d["src"] not in official:
                errs.append(f"{r['id']}: unknown source {d['src']}")
        if r["venue"] not in VENUES:
            errs.append(f"{r['id']}: bad venue {r['venue']}")
        if r["basis"] not in BASES:
            errs.append(f"{r['id']}: bad basis {r['basis']}")
        if r["venue"] == "BOTH" and r["basis"] == "EXCHANGE" and not any(
                d.get("src") in COINM_PAGES or d.get("dapi") for d in r["doc"]):
            errs.append(f"{r['id']}: BOTH row cites no COIN-M source")
        if r["dapi_half"] is not None:
            if r["venue"] != "FAPI":
                errs.append(f"{r['id']}: dapi_half on a {r['venue']} row")
            if r["dapi_half"].get("status") != "UNVERIFIED" or not r["dapi_half"].get("why"):
                errs.append(f"{r['id']}: dapi_half without UNVERIFIED status and reason")
        if r["fact_status"] == "VERIFIED_LIVE" and not any(d.get("src") == "LIVE-2026-10-15" for d in r["doc"]):
            errs.append(f"{r['id']}: VERIFIED_LIVE without a LIVE citation")
        rq = r["request"]
        if rq and "recvWindow" in rq["params"]:
            want = "5000" if rq["method"] == "GET" else "3000"
            if rq["params"]["recvWindow"] != want:
                errs.append(f"{r['id']}: recvWindow {rq['params']['recvWindow']} on {rq['method']} (C-04 wants {want})")
        for sw in r.get("switch") or []:
            if sw["name"] not in switch_names:
                errs.append(f"{r['id']}: unknown switch {sw['name']}")
        for f in r.get("faults") or []:
            if f not in fault_names:
                errs.append(f"{r['id']}: unknown fault {f}")
    killers = Counter(m for r in wire["rows"] for m in r["kills"])
    for m in ("F-01", "F-02", "F-03", "F-04", "F-05", "F-06", "F-07"):
        if not killers[m]:
            errs.append(f"meta-mutation {m} has no killing row")

    wire_status = {r["id"]: r["fact_status"] for r in wire["rows"]}
    wire_half = {r["id"] for r in wire["rows"] if r["dapi_half"] is not None}
    for name in ("rc_ft.json", "ex_t.json"):
        t = tables[name]
        ids = [r["id"] for r in t["rows"]]
        if len(ids) != len(set(ids)):
            errs.append(f"{name}: duplicate ids")
        for r in t["rows"]:
            for f in SCEN_REQUIRED:
                if f not in r:
                    errs.append(f"{r.get('id')}: missing {f}")
            if r["gate"] not in GATES:
                errs.append(f"{r['id']}: bad gate")
            if r["fact_status"] not in STATUSES:
                errs.append(f"{r['id']}: bad status")
            if r["fact_status"] == "UNVERIFIED" and not r.get("unverified"):
                errs.append(f"{r['id']}: UNVERIFIED without reason")
            if r["gate"] == "P5" and not r["expected"]:
                errs.append(f"{r['id']}: P5 row without expected outcomes")
            for w in r["wire_facts"]:
                if w not in wire_ids:
                    errs.append(f"{r['id']}: unknown wire fact {w}")
            want_unv = [w for w in r["wire_facts"] if wire_status.get(w) == "UNVERIFIED"]
            if r["wire_unverified"] != want_unv:
                errs.append(f"{r['id']}: wire_unverified {r['wire_unverified']} != {want_unv}")
            want_half = [w for w in r["wire_facts"] if w in wire_half]
            if r["wire_dapi_unverified"] != want_half:
                errs.append(f"{r['id']}: wire_dapi_unverified {r['wire_dapi_unverified']} != {want_half}")

    rc_ids = [r["id"] for r in tables["rc_ft.json"]["rows"]]
    ex_ids = [r["id"] for r in tables["ex_t.json"]["rows"]]
    if rc_ids != [f"RC-FT{i:02d}" for i in range(1, 32)]:
        errs.append("rc_ft: ids are not exactly RC-FT01..RC-FT31 in order")
    if ex_ids != [f"EX-T{i:02d}" for i in range(1, 19)]:
        errs.append("ex_t: ids are not exactly EX-T01..EX-T18 in order")

    for w in warns:
        print("WARN", w)
    for e in errs:
        print("ERROR", e)
    summary = {
        "citations_checked": n_cites,
        "wire_rows": len(wire["rows"]),
        "wire_by_status": dict(Counter(r["fact_status"] for r in wire["rows"])),
        "wire_by_group": dict(Counter(r["group"] for r in wire["rows"])),
        "wire_by_venue": dict(Counter(r["venue"] for r in wire["rows"])),
        "wire_by_basis": dict(Counter(r["basis"] for r in wire["rows"])),
        "wire_dapi_half_unverified": sorted(wire_half),
        "roots": {k: str(v) for k, v in roots.items()},
        "rc_by_gate": dict(Counter(r["gate"] for r in tables["rc_ft.json"]["rows"])),
        "ex_by_gate": dict(Counter(r["gate"] for r in tables["ex_t.json"]["rows"])),
        "rc_expected_assertions": sum(len(r["expected"]) for r in tables["rc_ft.json"]["rows"]),
        "ex_expected_assertions": sum(len(r["expected"]) for r in tables["ex_t.json"]["rows"]),
        "scenario_unverified": [r["id"] for n in ("rc_ft.json", "ex_t.json") for r in tables[n]["rows"] if r["fact_status"] == "UNVERIFIED"],
        "errors": len(errs),
        "warnings": len(warns),
    }
    print(json.dumps(summary, indent=1))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
