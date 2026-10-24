"""Saved-artifact-only E0 terminal/R12 triage; never imports project or runs tests."""

import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/continuation-20261024"
ARCHIVE = CACHE / "linux-archives/P5-E0-INTEGRATED"
SOURCE = ARCHIVE / "source"
RUN = SOURCE / ".cache/linux-gate/P5-E0-FINAL/run-0001"
OUT = CACHE / "phase5-continuation/E0/final-gate-r12-diagnosis"
KR_REVIEW = CACHE / "kr6-foundation/final-gate-integrated/terminal-review.json"
KR_SOURCE = CACHE / "linux-archives/KR6-FOUNDATION-INTEGRATED/source"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pin(path: Path) -> dict[str, object]:
    data = path.read_bytes()
    return {"path": str(path), "sha256": sha(data), "bytes": len(data)}


manifest_file = ARCHIVE / "manifest.json"
manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
assert manifest["head"] == "1b1de34cb33b1271c7e53dedfa0841cb99e93599"
assert len(manifest["files"]) == 1283
terminal_file = ARCHIVE / "gate-P5-E0-FINAL-result.json"
terminal = json.loads(terminal_file.read_text(encoding="utf-8"))
assert terminal == {"head": manifest["head"], "exit": 1, "source_unchanged": True, "log_sha256": "4b1b5beb8665bd748db0706a53621b299233591b72ad343fcbadf49c6d0ab6a1"}
assert sha((ARCHIVE / "gate-P5-E0-FINAL.log").read_bytes()) == terminal["log_sha256"]
failure_doc = json.loads((RUN / "failures.json").read_text(encoding="utf-8"))
prefix = "tests/unit/ctl/test_risk_command.py::"
paper = prefix + "test_r12_check_computes_a_preview_on_one_native_public_graph[PAPER]"
book = prefix + "test_r12_check_native_calculation_reads_every_position_of_the_explicit_book"
selected = [row for row in failure_doc["failures"] if row["id"] in {paper, book}]
assert sorted((row["id"], row["leg"]) for row in selected) == sorted([(paper, "A"), (paper, "B"), (book, "A")])
raw = {name: pin(RUN / name) for name in ("summary.json", "failures.json", "observed-ledger.json", "pytest-A.log", "pytest-B.log", "tools.log")}
extracts = []
for leg, label, first, last, expected_node in [
    ("A", "PAPER", 620, 670, paper),
    ("B", "PAPER", 620, 670, paper),
    ("A", "explicit-book", 671, 709, book),
]:
    source_log = RUN / f"pytest-{leg}.log"
    lines = source_log.read_bytes().splitlines(keepends=True)
    data = b"".join(lines[first - 1:last])
    assert expected_node.split("::", 1)[1].split("[", 1)[0].encode() in data
    target = OUT / "traces" / f"{leg}-{label}.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        assert target.read_bytes() == data
    else:
        target.write_bytes(data)
    numbered = OUT / "traces" / f"{leg}-{label}.numbered.txt"
    numbered_data = "".join(f"{number}: {line.decode('utf-8')}" for number, line in enumerate(lines[first - 1:last], first)).encode("utf-8")
    if numbered.exists():
        assert numbered.read_bytes() == numbered_data
    else:
        numbered.write_bytes(numbered_data)
    extracts.append({"node": expected_node, "leg": leg, "raw_log": pin(source_log), "inclusive_lines": [first, last], "exact_raw_extract": pin(target), "numbered_derivative": pin(numbered)})
native_steps = {}
for leg in ("A", "B"):
    log = (RUN / f"pytest-{leg}.log").read_text(encoding="utf-8")
    final = next(line for line in log.splitlines() if line.startswith("LINUX-GATE-RESULT "))
    native = json.loads(final.removeprefix("LINUX-GATE-RESULT "))
    step = native["steps"][f"pytest-{leg}"]
    native_steps[leg] = {"machine": native["machine"], "python": native["python"], "elapsed_s": step["seconds"], "outcomes": step["report"]["outcomes"], "deselected": step["report"]["deselected"], "snapshot_files": native["steps"]["snapshot"]["files"]}
assert native_steps["A"]["outcomes"] == {"collect": 3, "failed": 7, "passed": 33673, "skipped": 115}
assert native_steps["B"]["outcomes"] == {"collect": 3, "failed": 6, "passed": 33674, "skipped": 115}
assert sha(KR_REVIEW.read_bytes()) == "2fc2b6fa249708ffae7f980b1412659923dc4da0cc1f5812ee62f1461fb11d98"
kr_review = json.loads(KR_REVIEW.read_text(encoding="utf-8"))
source_pins = {}
for relative in (
    "tests/unit/ctl/test_risk_command.py",
    "tests/unit/ctl/risk_support.py",
    "tests/unit/ctl/test_stage_a_wiring.py",
    "src/trader/admin/ctl/risk_wiring.py",
    "src/trader/risk/stage_a.py",
    "src/trader/admin/ctl/virtual_account.py",
    "src/trader/risk/virtual_account.py",
    "src/trader/risk/inputs.py",
    "src/trader_domain/risk_evaluate.py",
    "tests/integration/risk/data/book_four_longs.json",
    "tests/integration/risk/data/intent_btc_long.json",
):
    actual = pin(SOURCE / relative)
    assert actual["sha256"] == manifest["files"][relative]
    other = pin(KR_SOURCE / relative)
    source_pins[relative] = {"E0": actual, "KR6": other, "same_bytes": actual["sha256"] == other["sha256"]}
snippets = []
for relative, first, last, purpose in (
    ("src/trader/risk/virtual_account.py", 238, 260, "Exact native account None paths; branch not preserved in the failure trace"),
    ("src/trader/risk/virtual_account.py", 108, 159, "Native bracket projection and fail-closed corrected-time path, not evidence which condition failed"),
    ("src/trader_domain/risk_evaluate.py", 1324, 1350, "Normal gate account absence/age adds CALC_FAILURE"),
    ("src/trader_domain/risk_evaluate.py", 1579, 1616, "Normal liquidity gate reasons include absent/unadmitted/aged volume/top/depth and missing onboard evidence"),
    ("tests/unit/ctl/risk_support.py", 274, 303, "Measured fixture supplies volume/last only when native quote exists; native top and stored depth age retained"),
):
    lines = (SOURCE / relative).read_bytes().splitlines(keepends=True)
    payload = b"".join(lines[first - 1:last])
    target = OUT / "source-snippets" / f"{Path(relative).stem}-{first}-{last}.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    assert not target.exists()
    target.write_bytes(payload)
    snippets.append({"source": relative, "inclusive_lines": [first, last], "purpose": purpose, "extract": pin(target)})
receipt = {
    "status": "TERMINAL_RED_TWO_UNIQUE_RAW_TRIAGE_COMPLETE_EXACT_INNER_CAUSES_UNRESOLVED",
    "gate": "P5-E0-FINAL",
    "original_exec_session": 53913,
    "head": manifest["head"],
    "host_exit": 1,
    "source_file_count": 1283,
    "source_unchanged": True,
    "terminal": pin(terminal_file),
    "manifest": pin(manifest_file),
    "outer_log": pin(ARCHIVE / "gate-P5-E0-FINAL.log"),
    "native_steps": native_steps,
    "raw_artifacts": raw,
    "two_unique_three_leg_findings": selected,
    "extracts": extracts,
    "source_pins": source_pins,
    "source_snippets": snippets,
    "findings": [
        {"node": paper, "legs": ["A", "B"], "actual_leaf": "test_risk_command.py:1540 assert code == EXIT_OK; actual1 rather than0", "observed": "Normal native CheckResult REJECTED; GateReport CALC_FAILURE+LIQUIDITY_UNKNOWN, no approval/quantity, public_data_gaps=(), stderr empty. used_request_weight125(A)/130(B).", "causal_boundary": "Command reached normal dry-run raw-input gate verdict; not command setup/exception or missing production-gap label. Neither raw packet nor which failed gate condition/age/availability is retained.", "exact_inner_cause": "UNRESOLVED: gate codes are intentionally many-to-one; cannot choose missing account, aged component, absent quote/depth, source admission or another CALC gate from this trace.", "not_proven": ["CPU/load cause", "clock cause", "test-fixture defect", "quota exhaustion", "E0 scanner/guardrail regression"]},
        {"node": book, "legs": ["A"], "actual_leaf": "test_risk_command.py:1899 assert account is not None; actualNone", "observed": "After command returns, stderr empty, wiring.results present, code matches the native verdict's exit, runtime exists. Test then performs runtime.account.account(PAPER,BINANCE), which returnsNone. B did not fail this node.", "causal_boundary": "POST-command account-reader availability assertion. Does not prove account was unavailable in the actual decision packet or before resource teardown.", "exact_inner_cause": "UNRESOLVED: native account reader returnsNone for wrong configured book/venue, not-owned/pending virtual state, VirtualGenesisUnavailable from owned corrected bracket, or corrected time earlier than genesis. Request is PAPER/BINANCE, but internal configured-book/virtual/clock branch evidence is absent.", "not_proven": ["account/source financial bug", "which native corrected-clock predicate failed", "host-clock fallback needed", "load cause", "configuration/default relaxation justified"]},
    ],
    "KR6_comparison": {"review": pin(KR_REVIEW), "unique_rows": kr_review["new_unique_failures"], "actual_boundary_difference": "KR6 has four history-preparation report.complete refusals, one after-derive callback not reached, one native owner bracket preflight refusal before attack; E0 has normal computed raw-gate rejection and a post-command virtual account None. Shared selected native source bytes are explicitly pinned above, but no identical causal refusal path or root cause is proved.", "common_root_cause": "NOT_ESTABLISHED; no donated clock/load diagnosis and no additional six-trace rereview/replay."},
    "minimal_next_diagnostic_scope": {"proposed_owned_paths_only": ["tests/unit/ctl/test_risk_command.py", "tests/unit/ctl/risk_support.py (only if a native read-only observation seam is required)"], "exact_target_cases": [paper, book], "purpose": ["PAPER failure only: retain actual original collected raw inputs, policy/gate settings and evaluated timestamp/age operands at the native dry_run boundary, plus existing verdict. Need identify which CALC and liquidity gate requirements failed; do not synthesize refreshed data or merely print a later snapshot as historical truth.", "Explicitbook failure only: retain native owned virtual root state and original account-read refusal/clock bracket projection branch at the actual failing read, distinguishing post-teardown context from decision-time inputs. Catch/rethrow exact native diagnostics unchanged; never replace clock or reader with a passing donor."], "oracle_and_runtime_constraints": "Keep all existing positive exit/account/position/financial assertions, native identity/freshness/publication fences, profiles/budgets/deadlines unchanged. ROOT must claim any new test seam before edits/native; no full gate retry or unrelated component replay from this proposal.", "production_source_fix": "NONE JUSTIFIED BY RETAINED TRACES"},
    "no_source_imports_edits_tests_network_or_Git_mutations": True,
    "cache_helper_attempt1": "Initial helper named absent admin/ctl/stage_a_wiring.py, stopped before final receipt; existing raw extracts preserved byte-exact. Actual StageA location discovered from imports is risk/stage_a.py and inputs.NativeStageA. No test/process/source or financial inference came from this cache path error.",
    "no_waiver_or_relabel_or_acceptance": True,
    "helper_sha256": sha(Path(__file__).read_bytes()),
}
destination = OUT / "terminal-review.json"
assert not destination.exists()
destination.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"path": str(destination), "sha256": sha(destination.read_bytes()), "status": receipt["status"], "selected_failures": len(selected), "unique": 2, "source_pins_exact": len(source_pins), "same_with_KR6": sum(bool(row["same_bytes"]) for row in source_pins.values())}))
