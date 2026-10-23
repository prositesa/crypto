"""P5-P2: build the FakeBinance wire_facts rows and the RC-FT / EX-T outcome tables as JSON.

Scratch tool for the P5 plan task E6 (and E19 campaigns); never imported by src or tests.
Run (from anywhere):  C:/Python314/python.exe -I build_tables.py [--check-only] [--cache=DIR] [--repo=DIR]

It reads the row data in rows_wire.py, rows_rc.py and rows_ex.py, resolves every citation by its
anchor text (so every line number is found, never typed), checks the tables for internal
consistency, writes wire_facts.json, rc_ft.json, ex_t.json and sources.json next to itself, and
refreshes the generated blocks of README.md (between <!-- gen:NAME --> and <!-- /gen:NAME -->).

Citations: {"file": "<ROOT>:<relative path>", "line": N, "anchor": "<exact substring of line N>"}.
ROOTS (found, never typed): CACHE = the first directory above this folder that holds
p5-design/PLAN.md, directly or in its .cache (the shared cache of the original checkout, so the
folder works both here and moved to CACHE:p5-design/tables/); REPO = CACHE's parent, the checkout
that holds that cache (its docs/ are cited). --cache= and --repo= override both.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
ROOTS: dict[str, Path] = {}


def find_cache(start: Path) -> Path | None:
    for p in (start, *start.parents):
        for c in (p, p / ".cache"):
            if (c / "p5-design" / "PLAN.md").is_file():
                return c
    return None


def resolve_roots(argv: list[str]) -> dict[str, Path]:
    opts = dict(a[2:].split("=", 1) for a in argv if a.startswith("--") and "=" in a)
    cache = Path(opts["cache"]).resolve() if "cache" in opts else find_cache(HERE)
    if cache is None:
        raise SystemExit(f"no directory holding p5-design/PLAN.md above {HERE}; pass --cache=DIR")
    repo = Path(opts["repo"]).resolve() if "repo" in opts else cache.parent
    for need in (cache / "p5-design" / "PLAN.md", repo / "docs" / "RECONCILIATION.md"):
        if not need.is_file():
            raise SystemExit(f"missing {need}; pass --cache=DIR / --repo=DIR")
    return {"CACHE": cache, "REPO": repo}

PLAN = "CACHE:p5-design/PLAN.md"
BXDOC = "REPO:docs/research/binance.md"
RCDOC = "REPO:docs/RECONCILIATION.md"
EXDOC = "REPO:docs/EXECUTION.md"
CAPTURES = {
    "um-err": "CACHE:p5-design/binance-orders/src-um-error-code.md",
    "cm-err": "CACHE:p5-design/binance-orders/src-cm-error-code.md",
    "um-gi": "CACHE:p5-design/binance-orders/src-um-general-info.md",
    "cm-gi": "CACHE:p5-design/binance-orders/src-cm-general-info.md",
    "um-uds": "CACHE:p5-design/binance-orders/src-um-user-data-streams.md",
    "cm-uds": "CACHE:p5-design/binance-orders/src-cm-user-data-streams.md",
    "um-def": "CACHE:p5-design/binance-orders/src-um-common-definition.md",
    "stp": "CACHE:p5-design/binance-orders/src-um-stp-faq.md",
    "chg": "CACHE:p5-design/binance-orders/src-change-log.md",
    "notes": "CACHE:p5-design/binance-orders/notes.md",
}
CAPTURE_SRC = {
    "um-err": "S2",
    "cm-err": "CM-ERR",
    "um-gi": "S1",
    "cm-gi": "CM-GI",
    "um-uds": "S5",
    "cm-uds": "CM-UDS",
    "um-def": "S3",
    "stp": "STP-FAQ",
    "chg": "S4",
    "notes": None,  # per section of notes.md: see NOTES_SECTIONS
}
# notes.md is the investigator's summary file; each of its sections summarises one official page
# (or the LIVE public GETs), so a notes line is credited to the page its section names.
NOTES_SECTIONS = (
    ("## Change log", "S4"),
    ("## CM-UM notice", "S9"),
    ("## General info UM", "S1"),
    ("## WS API UM", "S15"),
    ("## User data streams", "S5"),
    ("## UM trade endpoints", "S11"),
    ("## UDS events", "S5"),
    ("## LIVE", "LIVE-2026-10-15"),
    ("## Other docs", "BN-OTHER"),
)
# a citation is COIN-M evidence when its page is a COIN-M page (or the CM-UM notice), or when it is
# marked dapi=True (a joint page line that names /dapi, or a LIVE dapi measurement)
CM_SRCS = {"CM-ERR", "CM-GI", "CM-UDS", "S9"}
UM = "https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/"
CM = "https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/"
SOURCES = {
    "S1": {"title": "USD-M General Info", "url": UM + "general-info.md", "capture": "um-gi"},
    "S2": {"title": "USD-M Error Codes", "url": UM + "error-code.md", "capture": "um-err"},
    "S3": {"title": "USD-M Public Endpoints Info (enums, filters)", "url": UM + "common-definition.md",
           "capture": "um-def"},
    "S4": {"title": "Derivatives Change Log", "url": UM + "change-log.md", "capture": "chg"},
    "S5": {"title": "USD-M User Data Streams", "url": UM + "user-data-streams.md", "capture": "um-uds"},
    "S9": {"title": "Important CM-UM Integration Notice", "url": CM + "Important-CM-UM-Integration-Notice.md",
           "capture": None, "note": "no local capture; summary in notes.md lines 30-38 and BX-RL-01"},
    "S11": {"title": "USD-M REST Trade endpoints",
            "url": "https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api",
            "capture": None, "note": "FETCH class in binance.md"},
    "S12": {"title": "USD-M REST Account endpoints",
            "url": "https://developers.binance.com/docs/derivatives/usds-margined-futures/account/rest-api",
            "capture": None, "note": "FETCH class in binance.md"},
    "S13": {"title": "USD-M REST Market Data endpoints",
            "url": "https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api",
            "capture": None, "note": "FETCH class in binance.md"},
    "S14": {"title": "USD-M WebSocket API Trade methods",
            "url": "https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/websocket-api",
            "capture": None, "note": "FETCH class in binance.md"},
    "S15": {"title": "USD-M WebSocket API General Info", "url": UM + "websocket-api-general-info.md", "capture": None,
            "note": "RAW and FETCH in binance.md"},
    "S17": {"title": "Official connector binance-connector-js (USD-M client)",
            "url": "https://github.com/binance/binance-connector-js", "capture": None,
            "note": "CONN class in binance.md: may lag the site"},
    "S18": {"title": "Get API Key Permission",
            "url": "https://developers.binance.com/docs/wallet/account/api-key-permission", "capture": None},
    "CM-ERR": {"title": "COIN-M Error Codes", "url": CM + "error-code.md", "capture": "cm-err",
               "note": "URL by the S9 URL pattern; local capture 2026-10-15"},
    "CM-GI": {"title": "COIN-M General Info", "url": CM + "general-info.md", "capture": "cm-gi",
              "note": "URL by the S9 URL pattern; local capture 2026-10-15"},
    "CM-UDS": {"title": "COIN-M User Data Streams", "url": CM + "user-data-streams.md", "capture": "cm-uds",
               "note": "URL by the S9 URL pattern; local capture 2026-10-15"},
    "STP-FAQ": {"title": "USD-M Self Trade Prevention FAQ", "url": None, "capture": "stp",
                "note": "local capture 2026-10-15; the page URL is not recorded in the capture"},
    "LIVE-2026-10-15": {"title": "Public GET responses of the official API (exchangeInfo, tradingSchedule)",
                        "url": "https://fapi.binance.com/fapi/v1/exchangeInfo ; https://dapi.binance.com/dapi/v1/exchangeInfo",
                        "capture": "notes",
                        "note": "LIVE measurement by the P5 order-mechanics investigator, 2026-10-15 ~11:30 UTC (notes.md section '## LIVE')"},
    "BN-OTHER": {"title": "Other official pages summarised by the P5 order-mechanics investigator on 2026-10-15: STP FAQ; "
                          "USD-M forceOrders, adlQuantile, rateLimit/order, apiTradingStatus, orderAmendment and positionRisk v3 "
                          "pages; Delivery, Liquidation, Rate-limit and Quant-rules FAQs",
                 "url": None, "capture": "notes",
                 "note": "notes.md section '## Other docs': summary lines, not the page text"},
}

_lines: dict[str, list[str]] = {}


def path_of(ref: str) -> Path:
    root, rel = ref.split(":", 1)
    return ROOTS[root] / rel


def lines_of(ref: str) -> list[str]:
    if ref not in _lines:
        _lines[ref] = path_of(ref).read_text(encoding="utf-8").splitlines()
    return _lines[ref]


def sha256_of(ref: str) -> str:
    return hashlib.sha256(path_of(ref).read_bytes()).hexdigest()


class CiteError(LookupError):
    pass


def find(ref: str, anchor: str, near: int | None = None, at_start: bool = False) -> int:
    if at_start:
        hits = [i + 1 for i, line in enumerate(lines_of(ref)) if line.startswith(anchor)]
    else:
        hits = [i + 1 for i, line in enumerate(lines_of(ref)) if anchor in line]
    if not hits:
        raise CiteError(f"anchor not found in {ref}: {anchor!r}")
    if len(hits) == 1:
        return hits[0]
    if near is None:
        raise CiteError(f"anchor not unique in {ref} (lines {hits[:10]}): {anchor!r}")
    return min(hits, key=lambda n: abs(n - near))


def cite(ref: str, anchor: str, near: int | None = None, at_start: bool = False) -> dict:
    return {"file": ref, "line": find(ref, anchor, near, at_start), "anchor": anchor}


def P(anchor: str, near: int | None = None) -> dict:
    """A line of the P5 plan."""
    return cite(PLAN, anchor, near)


def notes_src(line_no: int) -> str:
    src: str | None = None
    for line in lines_of(CAPTURES["notes"])[:line_no]:
        if line.startswith("## "):
            hits = [sid for head, sid in NOTES_SECTIONS if line.startswith(head)]
            if len(hits) != 1:
                raise CiteError(f"notes.md heading not mapped to one source: {line!r}")
            src = hits[0]
    if src is None:
        raise CiteError(f"notes.md line {line_no} is above every section")
    return src


def C(key: str, anchor: str, near: int | None = None, dapi: bool = False) -> dict:
    """A line of a local capture of an official page (key from CAPTURES).

    dapi=True marks the line as COIN-M evidence although its page is a joint or USD-M page
    (a change-log entry that names /dapi, a LIVE dapi measurement)."""
    out = cite(CAPTURES[key], anchor, near)
    out["src"] = notes_src(out["line"]) if key == "notes" else CAPTURE_SRC[key]
    if dapi:
        out["dapi"] = True
    return out


def S(sid: str, via_bx: str | None = None) -> dict:
    """An official page with no local capture of the sentence; via_bx names the BX row that read it."""
    out: dict = {"src": sid}
    if via_bx:
        out.update(cite(BXDOC, f"| {via_bx} |", at_start=True))
    return out


def BX(bx_id: str) -> dict:
    n = find(BXDOC, f"| {bx_id} |", at_start=True)
    cells = [c.strip() for c in lines_of(BXDOC)[n - 1].strip().strip("|").split(" | ")]
    return {"id": bx_id, "file": BXDOC, "line": n, "status": cells[-2] if len(cells) >= 4 else ""}


def DOCROW(ref: str, row_id: str) -> dict:
    return cite(ref, f"| {row_id} |", at_start=True)


def DOCCELLS(ref: str, row_id: str) -> list[str]:
    """The cells of a markdown table row that starts with '| <row_id> |' (id cell included)."""
    n = find(ref, f"| {row_id} |", at_start=True)
    return [c.strip() for c in lines_of(ref)[n - 1].strip().strip("|").split(" | ")]


def ERR(key: str, code: int) -> dict | None:
    """Heading '### <code> NAME' of an error-code capture with its message bullets; None if absent."""
    lines = lines_of(CAPTURES[key])
    head = f"### {code} "
    for i, line in enumerate(lines):
        if line.startswith(head):
            msgs: list[str] = []
            for nxt in lines[i + 1 :]:
                if nxt.startswith("#"):
                    break
                if nxt.startswith("- "):
                    msgs.append(nxt[2:].strip())
                elif nxt.startswith("  ") and msgs:
                    msgs[-1] = msgs[-1] + " " + nxt.strip()
            return {"src": CAPTURE_SRC[key], "file": CAPTURES[key], "line": i + 1, "anchor": line.strip(),
                    "name": line[len(head) :].strip(), "msgs": msgs}
    return None


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


H = SimpleNamespace(P=P, C=C, S=S, BX=BX, DOCROW=DOCROW, DOCCELLS=DOCCELLS, ERR=ERR, RCDOC=RCDOC, EXDOC=EXDOC, find=find,
                    PLAN=PLAN, CiteError=CiteError)

STATUSES = ("VERIFIED", "VERIFIED_LIVE", "UNVERIFIED", "NOT_APPLICABLE")
GATES = ("P5", "P5_STATIC", "P6", "P19", "VOID", "OUTSIDE_P5_SET")
VENUES = ("FAPI", "DAPI", "BOTH", "SPOT")
BASES = ("EXCHANGE", "TRANSPORT_MODEL", "FAKE_RULE")
CODE_PAGES = {"FAPI": ("um-err",), "DAPI": ("cm-err",), "BOTH": ("um-err", "cm-err"), "SPOT": ()}


def cm_evidence(cites: list[dict]) -> bool:
    return any(d.get("src") in CM_SRCS or d.get("dapi") for d in cites)


def answer_codes(r: dict) -> list[tuple[str, int]]:
    """Every integer answer code a row asserts: expect.code, by_switch codes and case codes."""
    out: list[tuple[str, int]] = []
    exp = r.get("expect") or {}
    if isinstance(exp.get("code"), int):
        out.append(("expect", exp["code"]))
    for name, branch in (exp.get("by_switch") or {}).items():
        if isinstance(branch, dict) and isinstance(branch.get("code"), int):
            out.append((f"by_switch.{name}", branch["code"]))
    for i, case in enumerate(r.get("cases") or []):
        if isinstance(case, dict) and isinstance(case.get("code"), int):
            out.append((f"cases[{i}]", case["code"]))
    return out


def check_wire(table: dict) -> list[str]:
    errs: list[str] = []
    ids = [r["id"] for r in table["rows"]]
    if len(ids) != len(set(ids)):
        errs.append("duplicate wire row ids")
    switches = {s["name"] for s in table["switches"]}
    faults = {f["name"] for f in table["faults"]}
    killed: dict[str, list[str]] = {}
    for r in table["rows"]:
        rid = r["id"]
        if r["fact_status"] not in STATUSES:
            errs.append(f"{rid}: bad status")
        if r["fact_status"] == "UNVERIFIED" and not r.get("unverified"):
            errs.append(f"{rid}: UNVERIFIED without a reason")
        if r["fact_status"] == "VERIFIED_LIVE" and not any(d.get("src") == "LIVE-2026-10-15" for d in r["doc"]):
            errs.append(f"{rid}: VERIFIED_LIVE without a LIVE citation")
        if not r["plan"]:
            errs.append(f"{rid}: no plan citation")
        if not r["doc"] and not r["bx"]:
            errs.append(f"{rid}: no official doc source")
        if r["venue"] not in VENUES:
            errs.append(f"{rid}: bad venue")
        if r["basis"] not in BASES:
            errs.append(f"{rid}: bad basis")
        # BOTH promises that the /dapi twin answers the same: only with a COIN-M source (finding 3)
        if r["venue"] == "BOTH" and r["basis"] == "EXCHANGE" and not cm_evidence(r["doc"]):
            errs.append(f"{rid}: BOTH without a COIN-M source citation")
        dh = r.get("dapi_half")
        if dh is not None:
            if r["venue"] != "FAPI":
                errs.append(f"{rid}: dapi_half on a {r['venue']} row")
            if dh.get("status") != "UNVERIFIED" or not dh.get("why"):
                errs.append(f"{rid}: dapi_half must be UNVERIFIED with a reason")
        for sw in r.get("switch") or []:
            if sw["name"] not in switches:
                errs.append(f"{rid}: unknown switch {sw['name']}")
        for f in r.get("faults") or []:
            if f not in faults:
                errs.append(f"{rid}: unknown fault {f}")
        for m in r.get("kills") or []:
            killed.setdefault(m, []).append(rid)
        for d in r["doc"]:
            if d.get("src") and d["src"] not in SOURCES:
                errs.append(f"{rid}: unknown official source {d['src']}")
        # an answer code that the venue's error page does not list cannot be VERIFIED
        if r["fact_status"] != "UNVERIFIED":
            for where, code in answer_codes(r):
                for key in CODE_PAGES[r["venue"]]:
                    if code != 200 and ERR(key, code) is None:
                        errs.append(f"{rid}: {r['venue']} code {code} ({where}) absent from {key} but row is not UNVERIFIED")
    for m in ("F-01", "F-02", "F-03", "F-04", "F-05", "F-06", "F-07"):
        if m not in killed:
            errs.append(f"meta-mutation {m} is killed by no row")
    table["meta"]["mutation_killers"] = {k: sorted(v) for k, v in sorted(killed.items())}
    return errs


def check_scen(table: dict, prefix: str, wire_ids: set[str]) -> list[str]:
    errs: list[str] = []
    ids = [r["id"] for r in table["rows"]]
    if len(ids) != len(set(ids)):
        errs.append(f"{prefix}: duplicate ids")
    for r in table["rows"]:
        rid = r["id"]
        if r["gate"] not in GATES:
            errs.append(f"{rid}: bad gate {r['gate']}")
        if r["fact_status"] not in STATUSES:
            errs.append(f"{rid}: bad status")
        if r["fact_status"] == "UNVERIFIED" and not r.get("unverified"):
            errs.append(f"{rid}: UNVERIFIED without a reason")
        if not r["plan"]:
            errs.append(f"{rid}: no plan citation")
        if not r["doc"]:
            errs.append(f"{rid}: no doc row citation")
        if r["gate"] in ("P5",) and not r["expected"]:
            errs.append(f"{rid}: gate row without expected outcomes")
        for w in r.get("wire_facts") or []:
            if w not in wire_ids:
                errs.append(f"{rid}: unknown wire fact {w}")
    return errs


def dump(name: str, obj: dict) -> None:
    text = json.dumps(obj, indent=1, ensure_ascii=False) + "\n"
    (HERE / name).write_text(text, encoding="utf-8", newline="\n")


def _cell(v) -> str:
    return str(v).replace("|", "\\|").replace("\n", " ")


def readme_blocks(wire: dict, rc: dict, ex: dict) -> dict[str, str]:
    """The README parts that follow the data; build_tables.py rewrites them on every build."""
    from collections import Counter

    rows = wire["rows"]
    b: dict[str, str] = {}
    groups = Counter(r["group"] for r in rows)
    order = list(dict.fromkeys(r["group"] for r in rows))
    venues = Counter(r["venue"] for r in rows)
    statuses = Counter(r["fact_status"] for r in rows)
    bases = Counter(r["basis"] for r in rows)
    halves = [r for r in rows if r.get("dapi_half")]
    b["counts"] = (
        f"{len(rows)} rows. Groups: " + ", ".join(f"{g} {groups[g]}" for g in order) + ". Venues: "
        + ", ".join(f"{v} {venues[v]}" for v in VENUES if venues[v]) + ". Status: "
        + ", ".join(f"{s} {statuses[s]}" for s in STATUSES if statuses[s]) + ". Basis: "
        + ", ".join(f"{k} {bases[k]}" for k in BASES if bases[k])
        + f". FAPI rows whose /dapi half is UNVERIFIED: {len(halves)}. Switches: {len(wire['switches'])}."
    )
    killers = wire["meta"].get("mutation_killers", {})
    b["killers"] = "Meta-mutations of E6 and the rows that must kill them: " + "; ".join(
        f"{m}: {', '.join(v)}" for m, v in killers.items()) + "."
    lines = ["| Switch | Origin | Values (default first) | Rows |", "|---|---|---|---|"]
    for s in wire["switches"]:
        vals = [s["default"]] + [v for v in s["values"] if v != s["default"]]
        origin = "plan E6" if s["origin"] == "PLAN" else "proposed"
        lines.append(f"| {s['name']} | {origin} | {', '.join(vals)} | {', '.join(s['rows'])} |")
    b["switches"] = "\n".join(lines)
    lines = ["| Fault (E6 plan) | RC 9.1 name | Executed |", "|---|---|---|"]
    for f in wire["faults"]:
        ex_ = f.get("executed", "-")
        ex_ = {True: "yes", False: "no"}.get(ex_, ex_) if isinstance(ex_, bool) else ex_
        lines.append(f"| {f['name']} | {f.get('rc_9_1_name') or '-'} | {_cell(ex_)} |")
    b["faults"] = "\n".join(lines)
    lines = ["| Id | Gate | Owner tasks | Facts | UNVERIFIED wire rows (whole / dapi half) | Title |", "|---|---|---|---|---|---|"]
    for t in (rc, ex):
        for r in t["rows"]:
            wu = ", ".join(r["wire_unverified"]) or "-"
            wd = ", ".join(r["wire_dapi_unverified"]) or "-"
            lines.append(f"| {r['id']} | {r['gate']} | {', '.join(r['owners']) or '-'} | {r['fact_status']} | {wu} / {wd} | {_cell(r['title'])} |")
    n_rc = sum(len(r["expected"]) for r in rc["rows"])
    n_ex = sum(len(r["expected"]) for r in ex["rows"])
    lines.append("")
    lines.append(f"{n_rc + n_ex} expected assertions in all (RC {n_rc}, EX {n_ex}).")
    b["scenarios"] = "\n".join(lines)
    unv = [r for r in rows if r["fact_status"] in ("UNVERIFIED", "VERIFIED_LIVE")]
    lines = [f"UNVERIFIED and LIVE wire rows ({statuses['UNVERIFIED']} UNVERIFIED, {statuses['VERIFIED_LIVE']} VERIFIED_LIVE):", "",
             "| Row | Venue | Status | Why |", "|---|---|---|---|"]
    for r in unv:
        why = r["unverified"] or "LIVE measurement of the official API (2026-10-15)"
        lines.append(f"| {r['id']} | {r['venue']} | {r['fact_status']} | {_cell(why)} |")
    lines += ["", f"FAPI rows whose /dapi half is UNVERIFIED ({len(halves)}): the fake serves the row's answer on the /dapi twin "
              "too, but no COIN-M source states it.", "", "| Row | Row status | Why the /dapi half is UNVERIFIED |", "|---|---|---|"]
    for r in halves:
        lines.append(f"| {r['id']} | {r['fact_status']} | {_cell(r['dapi_half']['why'])} |")
    b["unverified"] = "\n".join(lines)
    return b


def put_blocks(text: str, blocks: dict[str, str]) -> str:
    for name, body in blocks.items():
        start, end = f"<!-- gen:{name} -->", f"<!-- /gen:{name} -->"
        i, j = text.find(start), text.find(end)
        if i < 0 or j < i:
            raise SystemExit(f"README.md lacks the markers {start} ... {end}")
        text = text[: i + len(start)] + "\n" + body.rstrip("\n") + "\n" + text[j:]
    return text


def main(argv: list[str]) -> int:
    global ROOTS
    ROOTS = resolve_roots(argv)
    check_only = "--check-only" in argv
    now = _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    H.scen = load("scen")
    wire_mod, rc_mod, ex_mod = load("rows_wire"), load("rows_rc"), load("rows_ex")
    wire = wire_mod.build(H)
    rc = rc_mod.build(H)
    ex = ex_mod.build(H)
    files = sorted({PLAN, BXDOC, RCDOC, EXDOC, *CAPTURES.values()})
    sources = {
        "meta": {
            "task": "P5-P2 (ROADMAP P5-P2; P5 PLAN section 16 P2)",
            "built_utc": now,
            "roots": {k: str(v).replace("\\", "/") for k, v in ROOTS.items()},
            "roots_rule": "CACHE = the first directory above the tables folder that holds p5-design/PLAN.md (directly or in "
                          "its .cache); REPO = CACHE's parent. The roots above are what this build found; check_tables.py "
                          "finds them again the same way and uses these only as a fallback.",
            "rule": "a citation is {file: ROOT:path, line, anchor}; line N of that file contains anchor exactly",
        },
        "files": {f: {"sha256": sha256_of(f), "lines": len(lines_of(f))} for f in files},
        "official_sources": SOURCES,
    }
    for t in (wire, rc, ex):
        t["meta"]["built_utc"] = now
        t["meta"]["plan_sha256"] = sha256_of(PLAN)
    errs = check_wire(wire)
    wire_ids = {r["id"] for r in wire["rows"]}
    wire_status = {r["id"]: r["fact_status"] for r in wire["rows"]}
    wire_half = {r["id"] for r in wire["rows"] if r.get("dapi_half")}
    for t in (rc, ex):
        for r in t["rows"]:
            r["wire_unverified"] = [w for w in r["wire_facts"] if wire_status.get(w) == "UNVERIFIED"]
            r["wire_dapi_unverified"] = [w for w in r["wire_facts"] if w in wire_half]
    errs += check_scen(rc, "rc_ft", wire_ids)
    errs += check_scen(ex, "ex_t", wire_ids)
    for e in errs:
        print("ERROR", e)
    counts = {
        "wire_rows": len(wire["rows"]),
        "wire_unverified": sum(r["fact_status"] == "UNVERIFIED" for r in wire["rows"]),
        "wire_verified_live": sum(r["fact_status"] == "VERIFIED_LIVE" for r in wire["rows"]),
        "wire_dapi_half_unverified": len(wire_half),
        "wire_by_venue": {v: sum(r["venue"] == v for r in wire["rows"]) for v in VENUES},
        "rc_rows": len(rc["rows"]),
        "ex_rows": len(ex["rows"]),
        "rc_unverified": sum(r["fact_status"] == "UNVERIFIED" for r in rc["rows"]),
        "ex_unverified": sum(r["fact_status"] == "UNVERIFIED" for r in ex["rows"]),
    }
    print(json.dumps(counts))
    if errs:
        return 1
    readme = HERE / "README.md"
    new_readme = put_blocks(readme.read_text(encoding="utf-8"), readme_blocks(wire, rc, ex))
    if not check_only:
        dump("wire_facts.json", wire)
        dump("rc_ft.json", rc)
        dump("ex_t.json", ex)
        dump("sources.json", sources)
        readme.write_text(new_readme, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
