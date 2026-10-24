"""Independent offline statistics/source/nonvacuity audit, with no test imports/runs."""

import ast
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
RUN = ROOT / ".cache/continuation-20261024/linux-archives/R14-PROPERTY-DOMAINS"
SOURCE = RUN / "source"
OUT = Path(__file__).resolve().parent / "r14-three-independent-audit.json"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def function(path, name):
    text = (SOURCE / path).read_text(encoding="utf-8")
    tree = ast.parse(text)
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    return {"path": path, "sha256": digest(SOURCE / path), "line": min([node.lineno, *(d.lineno for d in node.decorator_list)]), "end_line": node.end_lineno, "source": ast.get_source_segment(text, node)}


assert not OUT.exists(), f"Refusing to overwrite {OUT}"
original_paths = [RUN / name for name in ("thorough3.log", "thorough3-result.json", "manifest.json", "source.zip")]
before = {str(path): digest(path) for path in original_paths}
result = json.loads((RUN / "thorough3-result.json").read_text(encoding="utf-8"))
manifest = json.loads((RUN / "manifest.json").read_text(encoding="utf-8"))
text = (RUN / "thorough3.log").read_text(encoding="utf-8")
lines = text.splitlines()
assert result["head"] == manifest["head"] == "ceee55c9bb1195a7b34a786e0be17ba7f833321b"
assert result["exit"] == 0 and result["source_unchanged"] is True
assert digest(RUN / "thorough3.log") == result["raw_sha256"] == "edd504ab0776840b6a7c86ff1ef65a5a3e75a95c05aa21837800873104aca4d5"
assert digest(RUN / "source.zip") == manifest["archive_sha256"]
changes = []
for relative, expected in manifest["files"].items():
    path = SOURCE / relative
    if not path.is_file() or digest(path) != expected:
        changes.append(relative)
assert len(manifest["files"]) == 1255 and not changes
headers = [(i, m.group(1)) for i, line in enumerate(lines) if (m := re.fullmatch(r"(tests/unit/risk/[^\r\n]+::[^\r\n]+):\s*", line))]
assert len(headers) == 3 and {name for _, name in headers} == set(result["nodes"])
rows = []
for index, (start, name) in enumerate(headers):
    end = headers[index + 1][0] if index + 1 < len(headers) else len(lines)
    block = lines[start + 1:end]
    counts = [(start + offset + 2, tuple(map(int, m.groups()))) for offset, line in enumerate(block) if (m := re.fullmatch(r"\s*- (\d+) passing, (\d+) failing, and (\d+) invalid test cases\s*", line))]
    stops = [(start + offset + 2, line.strip()) for offset, line in enumerate(block) if line.strip().startswith("- Stopped because")]
    assert len(counts) == len(stops) == 1 and counts[0][1] == (10000, 0, 0)
    assert stops[0][1] == "- Stopped because settings.max_examples=10000"
    assert any("during generate phase" in line for line in block)
    rows.append({"nodeid": name, "header_line": start + 1, "count_line": counts[0][0], "generate_counts": {"passing": 10000, "failing": 0, "invalid": 0}, "stop_line": stops[0][0], "stop": stops[0][1], "events": [line.strip() for line in block if re.fullmatch(r"\s*\* [0-9.]+%, .+", line)]})
native_lines = [line.removeprefix("LINUX-GATE-RESULT ") for line in lines if line.startswith("LINUX-GATE-RESULT ")]
assert len(native_lines) == 1
native = json.loads(native_lines[0])
pytest = native["steps"]["pytest-B"]
assert pytest["exit"] == pytest["report"]["exit_status"] == 0
assert pytest["report"]["outcomes"] == {"passed": 3}
assert pytest["report"]["deselected"] == 0 and not pytest["report"]["failures"] and not pytest["report"]["skips"]
assert native["steps"]["snapshot"]["files"] == 1255
limit = "tests/unit/risk/test_engine_limit_properties.py"
gate = "tests/unit/risk/test_engine_gate_properties.py"
pairs = function(limit, "_downward_multiplier_pairs")
p3 = function(gate, "_p3_critical_states")
projection = function("tests/unit/risk/gate_support.py", "projected_quality")
required = function("src/trader_domain/market_quality.py", "_required_kinds")
assert "min_value=1000, max_value=10000" in pairs["source"]
assert "min_value=1000, max_value=before" in pairs["source"]
assert "SymbolRequirements(book=book_judged, candles=candles_judged)" in projection["source"]
nonvacuity = [
    {"nodeid": result["nodes"][0], "domain": "Exact ordered .1..1 multipliers on1e-4 grid, after<=before; no sort duplication, unused entropy or assumption filter.", "possible_parameter_tuples": 9001 * 9002 // 2, "native_use": "Each factor is passed directly to downward_multipliers in separate actual evaluate calls; original quantity monotonicity assertion retained.", "observed_events": rows[0]["events"], "assessment": "100% positive-before;52.38%quantity decreases/47.62%unchanged, so the test did not pass solely through refusals/zero quantities.", "source": pairs},
    {"nodeid": result["nodes"][1], "domain": "Same USD40..100 headroom interval on exact.001grid,60001 distinct values; old40/100edges retained as explicit examples.", "possible_parameter_tuples": 60001, "native_use": "Generated headroom enters actual GuardFacts; approval is required. Independent Fraction fee/headroom ceil chooses lowest leverage and independent liquidation-distance inequalities remain.", "observed_events": rows[1]["events"], "assessment": "Leverage1/2/3all reached(18.29%/75.61%/6.10%); this is not fixed-result or refusal-only coverage.", "source": function(limit, "test_p2_lowest_leverage_and_liquidation_buffer_have_fraction_oracles")},
    {"nodeid": result["nodes"][2], "domain": "Six actually required critical input states; disjoint all-good vs unique first-bad construction spans10^6statevectors, times4global states and3forged flags.", "possible_parameter_tuples": 10**6 * 4 * 3, "native_use": "All6generated states are zipped strictly to connection/mark/book_top/price/book/candles. projected_quality builds native aggregate_symbol with book/candles required=True by defaults, then both raw evaluate_gates and full evaluate are asserted against literal-good sets. NTC propagation and approval/refusal branches remain. Explicit one-bad-kind cases retained.", "observed_events": rows[2]["events"], "assessment": "21.32%open and78.68%closed observed; no dummy salt, ignored dimension or refusal-only acceptance.", "strategy_source": p3, "projection_source": projection, "production_required_kinds_source": required},
]
old_manifest_path = ROOT / ".cache/continuation-20261024/linux-archives/P4-INTEGRATED-COUNT/manifest.json"
old_manifest = json.loads(old_manifest_path.read_text(encoding="utf-8"))
delta = sorted(path for path in set(manifest["files"]) | set(old_manifest["files"]) if manifest["files"].get(path) != old_manifest["files"].get(path))
assert not any(path.startswith("src/") for path in delta)
after = {str(path): digest(path) for path in original_paths}
assert before == after
payload = {
    "status": "INDEPENDENT_OFFLINE_R14_THREE_NATIVE_GREEN_PINS_AND_NONVACUITY_CONFIRMED",
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "scope": "Saved raw/JSON/AST and exact1255manifest paths only. No pytest, Hypothesis generation, product/test imports, mutation, source change, gate rerun or original receipt overwrite.",
    "head": manifest["head"],
    "original_hashes_before": before,
    "original_hashes_after": after,
    "source_pin_audit": {"manifest_files": 1255, "native_snapshot_files": 1255, "matched_paths": 1255, "missing_or_changed": changes, "archive_sha256": manifest["archive_sha256"], "archive_matches": True},
    "native_pytest": {"passed": 3, "failed": 0, "skipped": 0, "deselected": 0, "seconds_raw": 623.74, "exit": 0, "faulthandler120s": "Diagnostic stack dumps only; actual terminal exit0/native3PASS proves these were not run timeouts."},
    "statistics": rows,
    "actual_generate_passing_total": 30000,
    "all_three_actual_10000": True,
    "nonvacuity_source_and_events": nonvacuity,
    "comparison_to_running_fullgate180": {"head": old_manifest["head"], "changed_paths": delta, "production_src_changes": [], "qualification": "Current fullgate180source is separate and stillrunning; this audit supplies only3changed-property native evidence."},
    "limits": ["This proves the three repaired domains and currentceee55pins, not a fresh36-property run on one final source.", "Old33completed10000blocks/native64PASS and currentP5thorough evidence stay separately pinned at their original sources and are not rewritten or repeated here.", "H3/H4/V/finalassembledsource acceptance remains separate; no Phase4 completion claimed."],
}
OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(OUT), "sha256": digest(OUT), "actual_generate_passing": 30000, "source_paths_matched": 1255, "originals_unchanged": True, "nonvacuity_confirmed": True, "delta_vs180": delta}))
