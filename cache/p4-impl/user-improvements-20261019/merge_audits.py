"""Merge the three immutable read audits without promoting plans into implementations."""
from __future__ import annotations

from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
PINS = {
    "audit-001-060.json": "4abd0a34304d12089bb47c33d913a629c7200eaf0931ce43577751d47402b559",
    "audit-061-120.json": "ce3906e9bbb1edef85a3aeaed19f8742528f50965f11ae5607cf0ed157fe4c0a",
    "audit-121-180.json": "8b9441684c8b849a57cf0d342e87001fd5acf14c6fa60ba7ccf6765662a72f9f",
}
ANNEX = ROOT / "docs/spec/decision-quality-requirements-2026-10-19.md"
MARKER = "\n## Implementation audit and acceptance map\n"


def normalize_status(value: str) -> str:
    mapped = {"PARTIAL": "PARTIAL", "PLANNED_ONLY": "planned-only", "planned-only": "planned-only", "missing": "missing", "MISSING": "missing", "implemented": "implemented"}
    return mapped[value]


def references(value: object) -> list[str]:
    result = []
    if isinstance(value, str) and re.fullmatch(r"(?:src|tests|docs|\.cache)/[^\n]+:[0-9]+", value):
        result.append(value)
    elif isinstance(value, dict):
        if isinstance(value.get("path"), str) and isinstance(value.get("line"), int):
            result.append(f"{value['path']}:{value['line']}")
        for child in value.values():
            result.extend(references(child))
    elif isinstance(value, list):
        for child in value:
            result.extend(references(child))
    return sorted(set(result))


def cell(value: object) -> str:
    if isinstance(value, list):
        value = "; ".join(str(item) for item in value)
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def main() -> None:
    request_raw = (HERE / "requested.tsv").read_bytes()
    assert hashlib.sha256(request_raw).hexdigest() == "6639153033f642f117e11cbc28782424488ae4a98a5839f3a008a3ada6d7158c"
    required = {int(row["id"]): row["requirement"] for row in csv.DictReader(request_raw.decode("utf-8").splitlines(), delimiter="\t")}
    rows = []
    originals = []
    source_bytes = {}
    for filename, expected in PINS.items():
        raw = (HERE / filename).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == expected, filename
        document = json.loads(raw)
        originals.append(document)
        source_bytes[filename] = raw
        for item in document["rows"]:
            identifier = int(item["id"])
            assert item["requirement"] == required[identifier], identifier
            status = normalize_status(item["status"])
            assert status != "implemented", "a complete-group acceptance claim needs explicit review"
            refs = references(item)
            assert refs, identifier
            for reference in refs:
                path, line = reference.rsplit(":", 1)
                target = ROOT / path
                assert target.is_file() and 1 <= int(line) <= len(target.read_text(encoding="utf-8").splitlines()), reference
            rows.append({
                "id": identifier, "requirement": required[identifier], "status": status,
                "phases": item.get("phases", item.get("owning_phases", [])),
                "references_at_original_audit_snapshot": refs,
                "source_audit": filename, "source_audit_sha256": expected,
                "missing_acceptance": item["missing_acceptance"],
                "related_ids": sorted({int(v) for field in ("duplicate_ids", "overlap_ids") for v in item.get(field, [])}),
                "original_row": item,
            })
    rows.sort(key=lambda item: item["id"])
    assert [row["id"] for row in rows] == sorted(required)
    assert len(rows) == 179 and 36 not in required
    assert all(set(row["related_ids"]) <= set(required) for row in rows)
    counts = dict(Counter(row["status"] for row in rows))
    assert counts == {"PARTIAL": 113, "planned-only": 57, "missing": 9}, counts
    record = {
        "schema": "numbered-improvement-integration-audit-v1", "at_utc": datetime.now(timezone.utc).isoformat(),
        "source_audit_sha256": PINS, "request_sha256": hashlib.sha256(request_raw).hexdigest(),
        "counts": counts, "supplied_groups": 179, "unprovided_original_ids": [36],
        "direct_whole_group_acceptance": 0,
        "scope": "Requirement/code read audit only; no feature or deployment acceptance. Related IDs include partial overlaps, never unconditional equivalence.",
        "reference_scope": "Original immutable audits carry exact byte hashes. R10 fixture/contract repairs happened during the read audit; local line references are snapshot references, not a claim that every file still has the old hash.",
        "rows": rows,
    }
    output = HERE / "integration-audit.json"
    with output.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    original = ANNEX.read_bytes()
    text = original.decode("utf-8")
    assert MARKER not in text
    intro = """
## Implementation audit and acceptance map

اكتمل فحص179مجموعة مرقمة:113جزئية،57في الخطط فقط،9فجوات محددة، ولا مجموعة
مقبولة بالكامل من طرف إلى طرف. الجزئي يعني وجود مكونات عاملة، ولا يعني اكتمال
التحكم والتكامل والقياس والنشر. لا تُعاد كتابة المكونات الصحيحة لمجرد تكرار الطلب.

Three immutable read audits cover every supplied number exactly once. Full component
findings, explicit test scope, snapshot hashes and every reference remain in the SAME
project at `.cache/p4-impl/user-improvements-20261019/integration-audit.json` and its
three source audits (mirrored by `sync-state:cache/`). Related numbers below include
overlapping subrequirements; they are not permission to discard distinct obligations.
References name the original hashed audit snapshot. Existing tests were read, not
rerun for this audit; R10 repair receipts are separate. No new feature acceptance or
runtime deployment is claimed by this table.

### Concrete reconciliation and missing contracts

| Items | Finding and required integration |
| --- | --- |
|1,15,75|Old pure quorum permits FINAL+RISK+only one BULL/BEAR, and DiscussionOutcome omits PORTFOLIO votes. Required critique fields alone do not enforce semantic sufficiency/bias review or retain an alternative. Amend the brain/decision pipeline explicitly: independent opposition, all material dissent and the alternative must be bound to the actual decision/evidence. Missing required review prevents new risk; deterministic Risk veto remains final.|
|66|The new aggregate OPEN unrealized-loss reduction ceiling conflicts with the earlier cancellation of aggregate market-loss trips (Amendment7). Design a separately governed open-loss policy with an explicit configurable activation value and safety/reconciliation path. Do not silently resurrect cancelled daily/drawdown/consecutive/velocity trips or invent the value. The new requested behavior remains unfinished.|
|86|Global position count and cluster exposure/open-risk caps exist; a separate correlated-cluster POSITION COUNT policy does not. Specify its grouping/count/limit and test it independently of notional caps.|
|95,147|The existing planned m_symbol is execution-only. Skill ranking and drawdown-contributor review need explicit separate attribution/validated allocation contracts, rather than changing that metric's meaning or feeding raw recent PnL directly into live sizing.|
|67,94,97,113|Specific absent contracts: luck/windfall discount; win-sequence caution; simultaneous rolling temporal budgets; per-symbol exposure-growth speed. Select and validate the policy/units/thresholds in the owning phase. Existing loss/daily caps are not proof of these features.|
|162,170,174|Specific absent contracts: narrow-hour edge versus operational availability bias; capital-time efficiency accounting; evidence-based cooling after clustered correlated decisions. Define causal samples/units and release conditions; protection continues during entry cooling.|
|21,55,59,79|Use Lab/PAPER/no-money comparison first and preserve existing staged LIVE qualification. Research-only is an outer no-order posture; shadow policy is a comparison, not a new execution book or a waiver to gamble.|
|71,128,54|Test gaps, optional omissions and delay realistically; critical insufficiency still refuses risk increases. Passing degraded-data research never authorizes invented current facts.|
|27,84,94,97,166|Example counts,24–72h windows and observation timing are not selected global constants. Define evidence-driven/versioned strategy policies within hard limits; never delay urgent reduction/protection or revive a stale signal.|
|98,132,172|Stricter ADD admission preserves existing no-martingale/no-losing-ADD constraints and independent new-risk checks; the wording is not permission to average down.|
|60,68,80,180|One shared change-control rule: added complexity needs demonstrable net-cost performance, resilience or stability benefit. Trading-policy promotion also retains the stricter return AND drawdown requirement. Fix observed bottlenecks before increasing activity.|

### Shared mechanisms, preserving distinct scenarios

| Mechanism | Closely related requested items |
| --- | --- |
|Full cost/funding and continued-hold viability|3,11,14,30–32,44,50,83,92,101–102,109,116,118,122–123,139,143,145–146,153,176|
|Hourly liquidity, execution context and symbol profiles|2,11,44,70,76,81–82,85,103–106,111,115,124–125,138,158,162,168|
|Thesis, holding, time and partial-exit review|18,31,46,52,58,72,78,83,87,91,99,109,116,127,131,145,152–153,155–156,167,171,176,178|
|Correlation/factor concentration and constrained size|4,12,19,26–27,39–40,53,57,63,66,77,86,94,97–98,108,110,113,126,129,133,138,140,142,147,149,151,159–160,163,172,174,177|
|Lessons, alternative actions, attribution and validation|5–6,8,13,21–22,34,37–38,42,47–49,54–55,59–60,65,67–68,73–75,80,88,93,95,100,112,114,118–119,128,134,136,139,149,154,158,165,170,173,175,179|
|Regimes, structural changes and false-recovery evidence|2,17,28,35,45,48,76,102,105,107,114,121,125,135,150,154,157,161,164|
|Safety, health, provider drift and disciplined resource use|7,20,23–25,41,45,51,56,58,61–62,69,79,96,108,117,120,127,140,144,146,150,160,171,174,180|

The suggested priorities from item10 apply within dependencies and existing phase
gates. Implement one shared mechanism with tests for every distinct scenario rather
than180 disconnected rules. Phase4 supplies numeric limits and admission; Phase5
execution/reconciliation; Phase9 decision/evidence; Phase10 market intelligence;
Phase11 holding; Phases12–13 realistic Lab/Paper; Phases14–16 learning/attribution/
validation/promotion; Phase17 honest presentation; Phase19 operational recovery.
Existing approved early brain/learning kernels remain foundations, not completed
runtime integration. Current R10 acceptance and router performance debt stay open.

### Every original item: current state and missing acceptance

| Item | State | Owning phases | Related items | Acceptance still required |
| --- | --- | --- | --- | --- |
"""
    names = {"PARTIAL": "جزئي", "planned-only": "مخطط فقط", "missing": "فجوة محددة"}
    table = "".join(
        f"| {row['id']} | {names[row['status']]} | {cell(row['phases'])} | {cell(row['related_ids'])} | {cell(row['missing_acceptance'])} |\n"
        for row in rows
    )
    temporary = ANNEX.with_name(ANNEX.name + ".integration.tmp")
    temporary.write_text(text + intro + table, encoding="utf-8", newline="\n")
    if ANNEX.read_bytes() != original:
        temporary.unlink()
        raise RuntimeError("Concurrent annex edit; retained existing bytes")
    temporary.replace(ANNEX)
    assert all((HERE / name).read_bytes() == raw for name, raw in source_bytes.items())
    print(json.dumps({"groups": len(rows), "counts": counts, "audit_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
                      "annex_sha256": hashlib.sha256(ANNEX.read_bytes()).hexdigest(), "fully_accepted": 0}))


if __name__ == "__main__":
    main()
