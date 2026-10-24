"""Targeted offline H4 input inventory. Does not run/import project code or mutants."""

import ast
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OLD = ROOT / ".claude/worktrees/project-status-remaining-dd262f/.cache"
OUT = Path(__file__).resolve().parent / "result.json"


def pin(path):
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    return {"path": str(path), "exists": path.exists(), "kind": "file" if path.is_file() else "directory" if path.is_dir() else "missing", **({"bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} if path.is_file() else {})}


def read(path):
    return json.loads(Path(pin(path)["path"]).read_text(encoding="utf-8"))


def table(path, key=None):
    value = read(path)
    rows = value if key is None else value[key]
    assert isinstance(rows, list)
    return {"file": pin(path), "rows": len(rows), "ids": [row["id"] for row in rows], "target_paths": sorted({row["path"] for row in rows if "path" in row})}


def plain_log(path):
    p = Path(pin(path)["path"])
    if not p.is_file():
        return {"file": pin(path), "note": "No log at this exact path; absence is not a claim that no execution exists elsewhere."}
    rows = re.findall(r"^([^|\n]+)\|[^\n]+?\| (KILLED|SURVIVED|INFRA) \|", p.read_text(encoding="utf-8"), re.M)
    return {"file": pin(path), "raw_append_rows": len(rows), "raw_verdict_counts": dict(Counter(verdict for _, verdict in rows)), "note": "Append-log counts are historical rows, not a new unique-kill acceptance or fresh H4 execution."}


assert not OUT.exists(), f"Refusing to overwrite {OUT}"
legacy = []
for name in ("R0", "R1", "R2", "R3", "R4", "R5", "R6", "R7"):
    legacy.append({"task": name, "table": table(f".cache/p4-impl/{name}/mutations.json"), "retained_log": plain_log(f".cache/p4-impl/{name}/mutations.log"), "credit": "Retained historical task evidence only; no current H4 replay performed."})

r8 = read(".cache/p4-impl/R8/mutation-final/results.json")
r9 = read(".cache/p4-impl/R9/acceptance-review.json")
r10 = read(".cache/p4-impl/R10/resume-20261019/r10-final-evidence.json")
r11 = read(".cache/p4-impl/R11/acceptance.json")
kr1_path = ".cache/continuation-20261024/kr1-independent/campaign-336f8432f63b/result.json"
kr1 = read(kr1_path)
h3_path = ".cache/continuation-20261024/h3-recovery/saved-partial-inventory.json"
h3 = read(h3_path)
r13_table = OLD / "p4-impl/R13/mutations.json"
r13_raw = OLD / "claude-85437152/mutroot-b/.cache/p4-impl/R13"
mv14 = OLD / "mv-impl/MV14/mutations.json"
mv14b = OLD / "claude-85437152/mut/MV14b"
mv14c = OLD / "claude-85437152/mut/MV14c"
frozen = read(".cache/continuation-20261024/linux-archives/P4-INTEGRATED-COUNT/manifest.json")

payload = {
    "status": "READ_ONLY_H4_INPUT_INVENTORY_COMPLETE_EXECUTION_AND_ACCEPTANCE_NOT_STARTED",
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "scope": "Only explicitly named Phase4 plan/report/table/runner paths, shallow inventories and saved receipts were read. No whole-tree/broad JSON search, project imports, tests, mutants, Git, product/docs edits, installs, or gate launches.",
    "reference_source": {"head": frozen["head"], "file_count": len(frozen["files"]), "manifest": pin(".cache/continuation-20261024/linux-archives/P4-INTEGRATED-COUNT/manifest.json"), "qualification": "This is the existing immutable full-gate source, not the eventual H4 source: H3 repairs and R14 property-domain changes are being reviewed separately. H4 must freeze the later approved assembled source."},
    "requirements": {
        "plan": pin(".cache/p4-design/PLAN.md"),
        "governing_lines": {"339-347": "Back up, exact edit, named Linux leg-B tests, restore and hash-check; interrupted recovery; report mutation and failing test; fix survivors.", "1383-1391": "Hardening after R14, independent tree/plan review; H4 may receive mutation lists; own P4-H4 gate GREEN; finding/before-node/fix report; no new property file.", "1432-1436": "Re-apply every task mutation list from scratch; >=20 own mutations on comparisons/min-max/rounding/signs/clamps/each cap/verifier; every survivor gets a killing test; full kill table. About100 is an estimate, not permission to truncate the now-larger lists.", "1604": "Adds MV mutation list.", "1621": "Removes escalation and contagion; supersedes M14-9/M14-10, not M14-1..8.", "1724-1730,1750-1761,1792": "Include guard-state M54/M55/M55b/M56/M57/M57b and fence M97..M107; guard's own separate mutations belong to frozen safebox suites.", "1819": "Reapply collateral double-count/drop/sign/>= boundary mutations.", "1850-1907": "Kraken amendment binds H1-H4; settlement, hourly funding, account modes and native Kraken risk rows are applicable inputs."},
        "h4_fresh_own_mutations_credit_from_existing_runs": 0,
    },
    "legacy_R0_R7": legacy,
    "R8": {"older_table_18": table(".cache/p4-impl/R8/mutations.json"), "final_table_27": table(".cache/p4-impl/R8/mutation-final/mutations.json"), "result": pin(".cache/p4-impl/R8/mutation-final/results.json"), "recorded_summary": r8["summary"], "runner": pin(".cache/p4-impl/R8/run_mutation_final.py"), "source_pins": r8["source_sha256"], "credit": "Final retained27-row campaign supersedes an incomplete18-row inventory; historical cloud Python3.14.8 evidence, not new H4 executions."},
    "R9": {"catalogue": table(".cache/p4-impl/R9/mutation-catalogue-linux.json", "mutants"), "acceptance": pin(".cache/p4-impl/R9/acceptance-review.json"), "source": r9["source_checkpoint"], "accepted_kills": 130, "proved_equivalents_zero_kill_credit": 12, "native_previous129_13_preserved": True, "accepted_result": pin(".cache/p4-impl/R9/linux-mutations/run-0002/results.json"), "runner": pin(".cache/p4-impl/R9/run_linux_mutations.py"), "inner": pin(".cache/p4-impl/R9/linux_mutations_inner.py"), "notes": pin(".cache/p4-impl/R9/mutation-runner-notes.md"), "credit": "Retain accepted142-input universe and reviewed equivalents separately. Do not relabel equivalents as kills or obsolete native M035 selector-gap evidence."},
    "R10": {"catalogue": table(".cache/p4-impl/R10/resume-20261019/r10-mutation-catalogue-design-v8.json", "mutants"), "final_synthesis": pin(".cache/p4-impl/R10/resume-20261019/r10-final-evidence.json"), "source": r10["checkpoint"], "accepted_evidence": r10["mutation_evidence"], "runner": pin(".cache/p4-impl/R10/resume-20261019/run_r10_mutations.py"), "inner": pin(".cache/p4-impl/R10/resume-20261019/r10_mutations_inner.py"), "credit": "58 rows =56runnable/2equivalent. Accepted56 includes55behavioral/audit and1retained-number normal-form only;53old executions inherited by exact reuse proof plus3fresh at665. Not a new58-kill or H4 campaign."},
    "R11": {"table": table(".cache/p4-impl/R11/mutations.json"), "acceptance": pin(".cache/p4-impl/R11/acceptance.json"), "accepted_record": r11, "excluded": {"file": pin(".cache/p4-impl/R11/excluded.json"), "count": len(read(".cache/p4-impl/R11/excluded.json")), "future_handling": "Review41 scratch-only/stale-anchor reasons against final H4 source; do not silently delete or count them as kills. Re-anchor equivalent intended defect only with explicit old/new source mapping."}, "clean_partition_raw": [{"table": pin(OLD / f"claude-85437152/{n}/.cache/p4-impl/R11/mutations.json"), "clean_first_pass": pin(OLD / f"claude-85437152/{n}/.cache/p4-impl/R11/clean-first-pass.log"), "mutations_log": pin(OLD / f"claude-85437152/{n}/.cache/p4-impl/R11/mutations.log")} for n in ("mutroot-a", "mutroot-b")], "qualification": "Accepted468/468 at d7309f26. HANDOFF886-910/998-1010 preserves contaminated overlap window, interrupted resumes and5stale-ID INFRA repaired against full files. Preserve those historical classifications; do not aggregate append logs or credit contaminated12survivors."},
    "R12": {"explicit_plan_mutation_list": "No mutation bullet list in R12 section1163-1198; required CLI/architecture behavior still applies.", "saved_controls": [pin("tests/architecture/test_ctl_risk_scope.py"), pin(".cache/continuation-20261024/r12-arch"), pin(".cache/continuation-20261024/linux-archives/R12-FOCUSED"), pin(".cache/continuation-20261024/linux-archives/R12-REPAIRED")], "owner_confirmation": "kr4_review: no own retained mutation runner/table/kill receipt;299distinct focused tests/seeded architecture+cold-load negatives are functional/independence evidence, not H4 kills.", "unresolved": "If a prior paused-Claude R12 mutation list is later recovered via its exact workflow report, add it to the input index; do not claim a global absence from this bounded search."},
    "R13": {"table": table(r13_table), "task_slice_table": pin(OLD / "claude-85437152/mut/P4-23/mutations.json"), "raw_log": plain_log(r13_raw / "mutations.log"), "done_table": pin(r13_raw / "mutations.done.json"), "accepted_by_R11_receipt": r11["r13"], "source": "d7309f26 tree copy (R11 acceptance receipt)", "credit": "22old accepted kills; not H4 own20 or fresh current replay."},
    "MV14": {"plan": pin(".cache/mv-design/PLAN.md"), "listed_property_table": table(mv14), "MV14b_extended52": table(mv14b / "mutations-r2.json"), "MV14b_report": pin(mv14b / "mutations-r2-report.json"), "MV14b_results": pin(mv14b / "results-r2.json"), "MV14c_report8": table(mv14c / "mutations-report.json"), "MV14c_result": pin(mv14c / "results.json"), "changed_M14_4_native_receipt": pin(".cache/continuation-20261024/mv14c/M14-4-result.json"), "runners": [pin(mv14b / "run_mutations_r2.py"), pin(mv14c / "run_mutations.py"), pin(".cache/continuation-20261024/mv14c/verify_m14_4.py")], "credit": "Original M14-1..8 evidence retained,7reused+changedM14-4killed against60candidates. MV14b52extended task rows may overlap: namespace and map exact edits before deduplicating. M14-9/10removed by newerAMD7, never reinstate to satisfy old text.", "scope_boundary": "P4AMD5 adds MV mutation list. At minimum all implemented Phase4 MV14 risk amendments are required. Other imported pre-P5 MV task lists must be indexed/reconciled with their own plan phase; later trade-writing MV15+ and HX-MV7 campaign are not silently executed under this read-only Phase4 inventory. Parent must resolve applicability explicitly rather than claim the full MV plan verified."},
    "KR1": {"plan": pin(".cache/kr-design/PLAN.md"), "payload_definition_in_CASES": pin(".cache/continuation-20261024/kr1/mutate.py"), "author_results_not_payload_table": pin(".cache/continuation-20261024/kr1/mutations.json"), "independent_runner": pin(".cache/continuation-20261024/kr1-independent/verify.py"), "independent_result": pin(kr1_path), "integrity_proof": pin(".cache/continuation-20261024/kr1-independent/campaign-336f8432f63b/integrity-proof.json"), "payload_adaptation": pin(".cache/continuation-20261024/kr1-independent/campaign-336f8432f63b/payload-adaptations.json"), "source": kr1["head"], "baseline": kr1["baseline_cases_passed"], "ids": [m["id"] for m in kr1["mutations"]], "statuses": dict(Counter(m["status"] for m in kr1["mutations"])), "credit": "Second independent actual20 =K1-1..16 plusCTX-1..4 at336f, all causal and source-restored. Aggregate identity-map defect corrected offline with pinned1091-file proof; original receipt retained. These are KR1 old20, not the required newly authored H4 own20."},
    "H1_H2_H3": {"H1_H2_result": pin(".cache/continuation-20261024/hardening-recovery/result.json"), "H3_saved_inventory": pin(h3_path), "H3_saved_test": h3["saved_origin"]["files"]["tests/unit/risk/test_hardening_gates.py"], "H3_workflow": h3["workflow_evidence"], "H3_current_reverse_driver": pin(".cache/continuation-20261024/h3-recovery/run_reverse_controls.py"), "current_owner_report": "handoff_audit:159PASS6FAIL baseline ->165PASS,3staticPASS. First of5newreversecontrols survived at end-to-end evaluate because later verifier masked rawgate defect;1PASSsaved, not5/5. Directgate assertions+D17boundary repair are underway; final controls pending at inventory time.", "credit": "PausedClaudeH3 had3partialfiles/26functions/static165parametercombinations, no completedreport/mutant runner/table/results. Recovery regression/reverse controls are H3 defect proof, neither H4>=20 own nor whole-list replay acceptance."},
    "runner_risk": {"legacy_generic_driver": pin(".cache/p4-impl/mutate.py"), "read_only_findings": ["Generic driver ROOT resolves from its location and writes target source; do not run it in an active checkout. Use a dedicated isolated final-source copy.", "Generic driver classifies exit1 with any '- failed:', '- error:' or '- collect:' entry as KILLED. Error/collection-only failures are not causal kill evidence for H4; use reviewed R9/R10/KR1 strict baseline/import/JUnit/restore protocols.", "Generic append logs can contain historical retries; one final unique qualified row per mutation is required. Separate INFRA, SURVIVED, proved equivalent and superseded-by-amendment rows; none become kills by counting log lines."]},
    "minimal_unfinished_H4_next_steps": [
        "Wait for H3 direct-gate/D17controls and reviewedsource, R14threeactual10000receipt, currentfullgate terminal/exactledger; finish any necessary integration before a new H4 source freeze. No new gate is launched by this inventory.",
        "Claim H4 disjoint source/test/ignoredrunner scope and commit/sync via root. Read plan/tree independently; H4 may receive mutation lists but must not merely adopt engineers' conclusions.",
        "Create a namespaced input index from retained R0..R13 final lists (R8final27,R9Linux142,R10v858,R11accepted468+41reasonreview,R13=22), MV14property8/MV14b52 and all applicable imported MV/KR1 amendments. Map requirement/oldsource/edit/test to current source; keep later-phase and superseded rows explicitly classified. Do not sum overlapping table counts as unique kills.",
        "Author >=20 additional H4 mutations after the final-source read, covering each active cap-chain operand/independent verifier plus boundary directions,min/max,rounding,signs,clamps,scope and fail-closed gates. OldR11/R13/KR1/H3 counts supply zero new-H4-own credit.",
        "Prepare immutable isolated archive + exact inputs/tools/locks/legBsettings/import roots; passing baseline for every selected inventory; one mutation per execution tree with recovery/lock and restoration hashes. Validate intended semantic anchor rather than changing mutation to make it easy to kill.",
        "Run only the explicitly claimed fresh H4 campaign when root releases slots. This is the mandated new H4 final-source reapplication, not a relabel/repeat of old accepted campaigns. Preserve old raw results and historical acceptance without overwrites. Every real survivor gets a meaningful failing control+fix; infrastructure failures get zero kill credit.",
        "Publish full per-row kill table with source/test pins, requirement, exact edit,baseline+causalfailednode,exit/JUnit/import/restore proof,status; keep proved equivalents0credit and documented superseded mutations distinct. Own P4-H4 gate must GREEN within exact existing Linux ledger. V remains later gate-twice/ARM/thorough/scope/user-close work.",
    ],
    "h4_mutant_executions_by_this_inventory": 0,
    "h4_gate_executions_by_this_inventory": 0,
    "h4_complete": False,
}
OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(OUT), "sha256": pin(OUT)["sha256"], "reference_source": frozen["head"], "H4_execution_credit": 0, "historical_R11": r11["verdicts"], "historical_R13": r11["r13"], "historical_KR1": len(kr1["mutations"])}))
