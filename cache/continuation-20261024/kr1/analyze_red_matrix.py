"""Read saved gate failures and Git blobs; no imports of product code or tests."""

import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-kr1-risk"
CACHE = ROOT / ".cache/continuation-20261024"
HEADS = {
    "KR1": "336f8432f63bfbf1e94616de4fec399db051876a",
    "MV8": "c41430baf15ee643f0516770597e8f04fb3e3cf8",
    "canonical": "0525a5d58",
}
GATES = {
    "KR1": CACHE / "kr1/gate-336f8432f/source/.cache/linux-gate/KR1/run-0001",
    "MV8": CACHE / "linux-archives/MV8-REPAIRED/source/.cache/linux-gate/MV8/run-0001",
}
PATHS = (
    "tests/unit/ctl/test_public_composition.py",
    "src/trader/adapters/base/transport/__init__.py",
    "src/trader/adapters/bybit/settings.py",
    "tests/unit/ctl/test_market_scope.py",
    "tests/unit/transport/test_surface.py",
    "tests/architecture/rules/scope.py",
    "tests/unit/risk/test_inputs.py",
    "tests/unit/risk/test_risk_math_properties.py",
    "tests/unit/scaffold/test_hypothesis.py",
    "tests/unit/config/test_defaults.py",
    "tests/unit/config/test_properties.py",
    "src/trader_domain/risk_inputs.py",
    "src/trader_domain/risk_money.py",
)


def git(*args: str) -> bytes | None:
    done = subprocess.run(
        ["git", "-c", "core.fsmonitor=false", *args],
        cwd=WT,
        check=False,
        capture_output=True,
    )
    if done.returncode == 0:
        return done.stdout
    if b"does not exist in" in done.stderr or b"exists on disk, but not in" in done.stderr:
        return None
    raise RuntimeError(done.stderr.decode("utf-8", errors="replace"))


def pin(head: str, path: str) -> dict[str, object]:
    blob = git("show", f"{head}:{path}")
    return {"exists": blob is not None, "sha256": None if blob is None else hashlib.sha256(blob).hexdigest()}


def cause(task: str, node: str) -> tuple[str, str]:
    if "test_every_text_open" in node:
        return "PUBLIC-UTF8", "Inherited PR4 public test: text=True lacks explicit encoding."
    if "test_step_1b" in node or "test_only_the_documented_libraries" in node:
        return "PUBLIC-LAZY-IMPORT", "Inherited PR4 dynamic signing import is disallowed."
    if "test_market_scope.py" in node:
        return "MARKET-HOST-SCOPE", "Legacy global two-Binance-host assumption rejects granted Bybit."
    if "test_inputs.py" in node:
        return "KR1-LEGACY-METADATA", "KR1's four explicit omitted-None legacy fields need exact guard coverage."
    if "test_risk_math_properties.py" in node:
        return "KR1-P5-ORACLE", "P5 draws Kraken but still uses Bybit equation and maintenance deduction."
    if "test_hypothesis.py" in node:
        if task == "KR1":
            return "KR1-P5-ORACLE", "Nested seed run fails only the same P5 Kraken oracle."
        return "KR4-PING-COVERAGE", "Nested seed run fails the two missing ws_ping_s type-table cases."
    if "tests/unit/config/" in node:
        return "KR4-PING-COVERAGE", "Existing Kraken ping key absent from explicit default/type tables."
    raise AssertionError((task, node))


pins = {
    path: {
        label: pin(head, path)
        for label, head in HEADS.items()
    }
    for path in PATHS
}
rows = []
saved = {}
for task, folder in GATES.items():
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    failures = json.loads((folder / "failures.json").read_text(encoding="utf-8"))
    saved[task] = {
        "summary": str(folder / "summary.json"),
        "summary_sha256": hashlib.sha256((folder / "summary.json").read_bytes()).hexdigest(),
        "verdict": summary["verdict"],
        "counts": summary["counts"],
        "ledger_findings": len(summary["findings"]),
    }
    node_ids = sorted({line.split(": ", 1)[1] for line in summary["findings"]})
    assert len(node_ids) == {"KR1": 10, "MV8": 7}[task]
    for node in node_ids:
        cluster, diagnosis = cause(task, node)
        lines = next(
            item["lines"]
            for item in failures["failures"]
            if item["leg"] == "A" and item["id"] == node
        )
        if isinstance(lines, str):
            lines = [lines]
        canonical = (
            "ALREADY_FIXED by adf1c6eb6: exact separately cited KR4 default/int rows; reuse, no new repair"
            if cluster == "KR4-PING-COVERAGE"
            else "NOT_FIXED: inherited byte-identical relevant source/test in 0525a5d58"
            if cluster in {"PUBLIC-UTF8", "PUBLIC-LAZY-IMPORT", "MARKET-HOST-SCOPE"}
            else "KR1 feature absent from canonical; unchanged generic tests still need KR1-specific integration"
        )
        rows.append({
            "task": task,
            "node": node,
            "cause": cluster,
            "diagnosis": diagnosis,
            "canonical_0525_status": canonical,
            "legs": ["A", "B"],
            "raw_leg_A_assertions": lines[:95],
        })

report = {
    "status": "READ_ONLY_CAUSAL_ANALYSIS_NO_TEST_EXECUTION_NO_SOURCE_OR_DOC_EDIT",
    "heads": HEADS,
    "saved_gates": saved,
    "task_node_findings": len(rows),
    "distinct_node_ids": len({row["node"] for row in rows}),
    "per_leg_ledger_findings": sum(item["ledger_findings"] for item in saved.values()),
    "cause_clusters": sorted({row["cause"] for row in rows}),
    "warning": "Identical seed node IDs have different causes in KR1 versus MV8; do not modify scaffold or conflate them.",
    "source_blob_sha256": pins,
    "rows": rows,
    "minimal_repairs_for_root_claim": {
        "MARKET-HOST-SCOPE": "Update only exact granted path/literal expectations; retain exact Binance hosts and copied-host/third-host negative controls; no directory wildcard exemptions.",
        "KR1-LEGACY-METADATA": "Pin precisely the four optional None/exclude-if fields; assert all other fields remain required/no-float; preserve pristine input bytes/hash and strict default validation.",
        "KR1-P5-ORACLE": "Keep every venue sampled; give Kraken its independent Fraction maintenance equation, valid zero-cum NOTIONAL input, and explicit long/short/fee/extra cases; preserve rejection controls for nonzero cum.",
        "KR4-PING-COVERAGE": "Reuse existing adf1c6eb6 two-row repair; no fresh config/scaffold implementation.",
        "PUBLIC-UTF8": "Peer handoff_audit diagnosis owns this inherited public file.",
        "PUBLIC-LAZY-IMPORT": "Peer handoff_audit diagnosis owns this inherited lazy-export seam; prefer normal local import, no new grant or allowlist widening.",
    },
}
out = CACHE / "kr1/red-causal-overlap-matrix.json"
out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"report": str(out), "task_nodes": len(rows), "distinct_node_ids": report["distinct_node_ids"], "ledger_findings": report["per_leg_ledger_findings"], "causes": report["cause_clusters"]}))
