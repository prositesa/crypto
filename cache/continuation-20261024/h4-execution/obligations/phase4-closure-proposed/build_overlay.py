"""Cache-only obligation reconciliation; no source imports, oracle reruns or runtime probes."""
import ast
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

OUT = Path(__file__).resolve().parent
H4 = OUT.parent.parent
PROJECT = H4.parents[2]
OLD = H4 / "obligations/current-inventory.json"
ACCEPT = H4 / "acceptance/first753.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def authority(path):
    return {"path": str(path.resolve()), "sha256": sha(path), "bytes": path.stat().st_size}


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii")


inventory = load(OLD)
assert sha(OLD) == "eb95d8d9421664d11f059eadc19b7da3f0aa849aff5180918d50a2dec6417f83"
accepted = load(ACCEPT)
assert sha(ACCEPT) == "aec46a30c4415ea11060ddeb292a42ee55b6663f5304879711f240e696f70dc5"
assert accepted["total_accepted"] == accepted["unique_complete_target_edits"] == 753
direct = {row["id"]: row for row in accepted["kill_table"]}
additional = {row["id"]: row for row in accepted["additional_original_witnesses"]}


def full_key(row):
    targets = row["targets"] if "targets" in row else [row]
    descriptors = sorted([{key: target[key] for key in ("path", "base_sha256", "mutant_sha256")} for target in targets], key=lambda target: target["path"])
    if "targets" in row:
        assert len(descriptors) == len({x["path"] for x in descriptors}) == 2
        assert hashlib.sha256(encoded(descriptors)).hexdigest() == row["complete_payload_sha256"]
    return tuple((x["path"], x["base_sha256"], x["mutant_sha256"]) for x in descriptors)


keys = [full_key(row) for row in accepted["kill_table"]]
assert len(keys) == len(set(keys)) == 753
aliases = {}
v5_dedup_path = H4 / "packs/r11-v5-170-cef/dedup.json"
for group in load(v5_dedup_path)["same_payload_alias_groups"]:
    for row in group["aliases"]:
        if row["id"] != group["canonical"]:
            aliases[row["id"]] = {"canonical": group["canonical"], "authority": authority(v5_dedup_path), "witness_review": authority(H4 / "packs/r11-v5-170-cef/handoff-runtime-review.json"), "limit": "Original alias has actual designated child failure in the accepted canonical trial; no extra unique payload credit."}
aliases["H4-R11-G1-W01-E2E"] = {"canonical": "H4-R11-G1-W01", "authority": authority(ACCEPT), "limit": "Root accepted canonical scope_limit explicitly covers original direct wiring assertions and E2E RiskBook KeyError. E2E reaches no later evaluation/approval/reservation assertion; no extra unique payload credit."}
remaining_path = H4 / "packs/remaining-reviewed/catalogue.json"
remaining = load(remaining_path)
remaining_rows = {row["id"]: row for row in remaining["mutations"]}
for row in remaining_rows.values():
    if row["status"] == "EQUIVALENT":
        target = re.search(r"same (?:complete mutated target bytes|path/old/new/tests) as (?:the original MV14 row|H4-[^; .]+)", row["disposition"])
        if row["id"].startswith("H4-MV14c-witness-"):
            canonical = "H4-MV14-" + row["origin"]["id"]
        else:
            found = re.search(r"as (H4-[A-Za-z0-9_.:-]+)", row["disposition"])
            assert found, row["id"]
            canonical = found.group(1).rstrip(".")
        aliases[row["id"]] = {"canonical": canonical, "authority": authority(remaining_path), "witness_review": authority(H4 / "packs/remaining-reviewed/kr4-runtime-review.json"), "limit": row["disposition"]}

r9_path = H4 / "packs/r9-reviewed/catalogue.json"
r10_path = H4 / "packs/r10-reviewed/catalogue.json"
special = {row["id"]: row for path in (r9_path, r10_path) for row in load(path)["mutations"]}
equivalence = {key: row for key, row in special.items() if row["status"] in ("EQUIVALENT", "SUPERSEDED")}
for key in ("H4-R9-R9-M02-071", "H4-R9-R9-M02-076"):
    equivalence[key] = {"status": "NATIVE_DOMAIN_EQUIVALENT", "disposition": "Root first753 R9_disposition + frozen native builder/caller proof; equivalence only under supported shared-uses lineage, never arbitrary inconsistent manually built dataclasses.", "authority": authority(H4 / "packs/r9-reviewed/071-076-current-proof.json")}


def index_entry(task, old_id, row_index, original_authority, normalized):
    entry = {"task": task, "original_id": old_id, "original_row_index": row_index, "original_authority": original_authority, "normalized_id": normalized}
    current = direct.get(normalized) or additional.get(normalized)
    alias = aliases.get(normalized)
    if current is not None:
        entry.update(status="COVERED_BY_ROOT_ACCEPTED_NATIVE_PAYLOAD_OR_NAMED_WITNESS", acceptance_entry=current["id"], native_log=current.get("native_log"), peer_review_sha256=current.get("peer_review_sha256"), primary_nodes=current.get("primary_nodes"), target_identity=[list(x) for x in full_key(current)], scope_limit=current.get("scope_limit"), extra_unique_credit=current.get("extra_unique_credit", "existing root ledger only; overlay awards none"))
    elif alias is not None:
        current = direct.get(alias["canonical"]) or additional.get(alias["canonical"])
        assert current is not None, (normalized, alias)
        entry.update(status="COVERED_ROOT_ACCEPTED_COMPLETE_PAYLOAD_ORIGINAL_ALIAS_WITNESS", accepted_canonical=alias["canonical"], target_identity=[list(x) for x in full_key(current)], alias_provenance=alias, extra_unique_credit=0)
    elif normalized in equivalence:
        entry.update(status="PRESERVED_DOCUMENTED_EQUIVALENCE_DISPOSITION", equivalence=equivalence[normalized], extra_unique_credit=0)
    elif re.fullmatch(r"R[0-8]", task):
        entry.update(status="TERMINAL_R0_ORIGINAL_WITNESS_REVIEWED_ROOT_ACCEPTANCE_PENDING", pack=str(H4 / "packs/r0-r8-205-all-cef/catalogue.json"), run="R0-R8-205-ALL-CEF", saved_review=authority(H4 / "packs/r0-r8-205-all-cef/handoff-runtime-review.json"), limit="Source/static review not repeated. Terminal205 raw review8cb81bf2 preserves187strict+18per-row holds. Root must qualify original named witnesses even where another pack already accepted identical fault bytes; root deduplicates complete payloads.")
    else:
        entry.update(status="UNCOVERED_ORIGINAL_ID_REQUIRES_RECONCILIATION")
    return entry


rows = []
for table in inventory["preserved_original_task_tables"]:
    task = table["task"]
    auth = table["authority"]
    if task == "KR1-author-and-independent-same20":
        assert sha(Path(auth["path"])) == auth["sha256"]
        source_rows = [{"id": value} for value in inventory["obligations"]["KR1"]["one_known_author_payload_universe20"]["author_ids"]]
    else:
        path = Path(auth["path"])
        assert sha(path) == auth["sha256"]
        data = load(path)
        source_rows = data["mutants"] if isinstance(data, dict) else data
    assert len(source_rows) == table["rows"]
    for number, source in enumerate(source_rows):
        old_id = source["id"]
        if re.fullmatch(r"R[0-8]", task):
            normalized = task + "." + old_id
        elif task == "MV14c-report-duplicates":
            normalized = "H4-MV14c-witness-" + old_id
        elif task == "KR1-author-and-independent-same20":
            normalized = "H4-KR1-second-" + old_id
        else:
            normalized = "H4-" + task + "-" + old_id
        rows.append(index_entry(task, old_id, number, auth, normalized))

# Plan prerequisites missing from old frozen inventory are added without inventing execution.
mv_pending = []
for task, count in (("MV0", 8), ("MV1", 5)):
    path = PROJECT / ".cache/mv-impl" / task / "mutate.py"
    tree = ast.parse(path.read_bytes())
    assignment = next(node.value for node in tree.body if isinstance(node, (ast.Assign, ast.AnnAssign)) and ((isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "MUTATIONS" for t in node.targets)) or (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "MUTATIONS")))
    assert isinstance(assignment, ast.List) and len(assignment.elts) == count
    for number, value in enumerate(assignment.elts):
        assert isinstance(value, ast.Dict)
        old_id = next(v.value for k, v in zip(value.keys, value.values) if isinstance(k, ast.Constant) and k.value == "id")
        row = {"task": task, "original_id": old_id, "original_row_index": number, "original_authority": authority(path), "status": "OPEN_CURRENT_H4_MAPPING_AND_NATIVE_ORIGINAL_WITNESS", "proposal_owner": "kr4_review", "proposal_scope": str(H4 / "packs/mv01-proposal"), "proposal_catalogue": authority(H4 / "packs/mv01-proposal/catalogue.json"), "proposal_review": authority(H4 / "packs/mv01-proposal/review.json"), "scope_authority": "P4AMD5 lines1580-1604; MV0 and MV1 declaredslots: afterR3/beforeR4", "amendments": "M0-6 default-deny amendment/M0-8 all four spellings retained; no stale-anchor waiver or absent-file fake constructor kill"}
        rows.append(row)
        mv_pending.append(old_id)
kr0 = PROJECT / ".claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/kr0/mutations-r2.json"
kr0_rows = load(kr0)
assert sha(kr0) == "9eaa19c493e5bc04033590fefeca778b93e7cad36879c4d6bc0e38f43567221f" and len(kr0_rows) == 20
for number, row in enumerate(kr0_rows):
    rows.append({"task": "KR0", "original_id": row["id"], "original_row_index": number, "original_authority": authority(kr0), "plan_subset": number < 10, "original_named_selectors": row["tests"], "status": "OPEN_RETAINED_KR0_CURRENT_MAPPING_NATIVE_WITNESS", "scope_authority": "KR0 slot1008-1009 beforeP4-R5 and planK0-1..10 lines1069-1079; retained reviewerKR0R-1..10 are same task list, not H4-own designs", "proposal_scope": str(H4 / "packs/kr0-proposal")})
kr_plan_path = PROJECT / ".cache/kr-design/PLAN.md"
kr_plan = kr_plan_path.read_text(encoding="utf-8")
for n in range(1, 15):
    old_id = "K12-" + str(n)
    found = re.search(r"^- " + re.escape(old_id) + r" (.+)$", kr_plan, re.M)
    assert found
    rows.append({"task": "KR12", "original_id": old_id, "original_authority": authority(kr_plan_path), "plan_declared_fault": found.group(1), "status": "OPEN_EXPLICIT_PREREQUISITE_LIST_CURRENT_IMPLEMENTATION_AND_NATIVE_PROOF_UNVERIFIED", "scope_authority": "KR12 slot1547-1548 afterMV14/beforeP4-R12; P4AMD10 line1851 namesKR0/KR1/KR12", "retained_runner_authority": "No verified saved acceptedKR12 runner/list supplied; plan14 is explicit authority, not an absence waiver or invented existing kill."})

mv_plan_path = PROJECT / ".cache/mv-design/PLAN.md"
mv_plan = mv_plan_path.read_text(encoding="utf-8")
other_mv_slots = []
for match in re.finditer(r"^### (MV\d+) (.+)\nSlot: ([^\n]+)", mv_plan, re.M):
    task, title, slot = match.groups()
    if task in {"MV0", "MV1", "MV14"}:
        continue
    other_mv_slots.append({"task": task, "title": title, "slot": slot, "line": mv_plan[:match.start()].count("\n") + 1, "status": "OWN_SLOT_ACCEPTANCE_NOT_CLAIMED_GREEN_BY_THIS_PHASE4_OVERLAY", "phase4_boundary": "MV15 explicitly followsP4-V; later phase slots retain their own requirements. Earlier/public/support tasks are not silently declared complete or skipped: any unmet prerequisite/native composition dependency must be reconciled before formalP4 exit."})

source = PROJECT / ".cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY/source"
presence = {}
for name in ("src/trader_domain/risk_aggregate.py", "src/trader_domain/settlement.py", "src/trader_domain/risk_evaluate.py", "src/trader_domain/risk_verify.py"):
    path = source / name
    if path.exists():
        raw = path.read_bytes()
        presence[name] = {"exists": True, "sha256": hashlib.sha256(raw).hexdigest(), "plan_symbol_text_presence_only": {term: term in raw.decode("utf-8") for term in ("pool_equity_agg", "to_aggregate_unit", "KR_FX_UNKNOWN_BLOCK", "KR_BASIS_EXTREME", "p_last")}, "acceptance_or_semantic_implementation_proven": False}
    else:
        presence[name] = {"exists": False, "acceptance_or_semantic_implementation_proven": False}

counts = Counter(row["status"] for row in rows)
summary_by_task = {task: dict(Counter(row["status"] for row in rows if row["task"] == task)) for task in sorted({row["task"] for row in rows})}
uncovered = [row for row in rows if row["status"] == "UNCOVERED_ORIGINAL_ID_REQUIRES_RECONCILIATION"]
overlay = {"schema": "phase4-obligation-scope-overlay-v1", "status": "PROPOSED_LEAD_SCOPE_RECONCILIATION_OPEN_PREREQUISITES_AND_FINAL_V", "base_inventory": authority(OLD), "base_inventory_frozen_unchanged": True, "acceptance_snapshot": authority(ACCEPT), "accepted_unique_full_payloads": 753, "accepted_all8_composites_require_both_targets": True, "complete_identity_unique753_verified": True, "scope_authority": {"phase4_plan": authority(PROJECT / ".cache/p4-design/PLAN.md"), "mv_plan": authority(mv_plan_path), "kr_plan": authority(kr_plan_path), "H4": inventory["requirements"]["H4_primary_obligations"], "P4AMD5": {"lines": [1580, 1604], "explicit_prerequisites": ["MV0", "MV1", "MV14"], "meaning": "MV0/MV1 beforeR4; MV14 beforeR12; H4 adds their current original mutation lists with amendments."}, "KR_prerequisites": ["KR0", "KR1", "KR12"]}, "original_obligations": rows, "status_counts": dict(counts), "per_task_counts": summary_by_task, "uncovered_ids": [row["normalized_id"] for row in uncovered], "open_plan_prerequisites": {"MV0_MV1": mv_pending, "KR0": [row["id"] for row in kr0_rows], "KR12": ["K12-" + str(n) for n in range(1, 15)]}, "KR12_source_presence_only": presence, "other_MV_task_slots": other_mv_slots, "non_task_list_controls": {"H1": {"path": str(PROJECT / ".cache/continuation-20261024/hardening-recovery/H1/result.json"), "meaning": "Retained bypass diagnostics/targeted functional proofs; no separately established original mutation table invented. Does not supply H4-own20 credit."}, "H2": {"path": str(PROJECT / ".cache/continuation-20261024/hardening-recovery/H2/final-verification.json"), "meaning": "Retained Fraction/arithmetic/native-pool defect controls; distinguish diagnostics from explicit task mutation list; no invented extra H4-own credit."}, "H3": {"path": str(PROJECT / ".cache/continuation-20261024/h3-recovery/final-verification.json"), "meaning": "Retained seven fresh reverse controls and bounded177 native tests. Diagnostic controls preserved, not a second hidden H4-own task list or substitute for task mutations."}, "R12": inventory["obligations"]["R12_and_R14"], "R14": "No explicit list in scopedR14 section1225-1247; existing10000-case property/ARM/gate evidence is phase-validation evidence, never manufactured H4kills."}, "own20": {"requirement": "at least20 genuinely new risk-critical mutants", "root_accepted": 20, "authority": authority(ACCEPT), "optional08_and_normalform18_19_20": "Preserve original dispositions, not additional required unique designs; minimum already met and not rerun."}, "amended_plan_only_rows": [{"task": "MV14", "ids": ["M14-9", "M14-10"], "status": "PRESERVED_SUPERSEDED_BY_P4_AMENDMENT7", "meaning": "Escalation/contagion removed by later stop-alone amendment; original active retained table8 is authoritative. No resurrected obsolete behavior or invented kill."}], "V_required_separate": {"authority": inventory["requirements"]["final_V_separate"], "H4_authoritative_gate": "Still required after complete mutation/survivor closure; no745/753ledger or partial native pack equals GREEN phase gate.", "two_same_tree_whole_gates_ARM_thorough": "Current-final-source evidence required; reuse retained proofs only with actual source/profile scope pins, never infer oldRED becomesGREEN. Existing focused/10000 evidence preserved, not rerun by this inventory.", "scope_amendment8": "No ceiling read from core config onLIVE; no noncanary live GuardFacts read onnonLIVE; include SI1/public-fact/native-authority requirements.", "R12_production_and_public_checks": "Retained three production composition/fact gaps, actual ctl risk limits/check public run and user formal phase-close approval remain explicit until actual evidence; no routine permission question or fake acceptance.", "GitHub_review": "Open task/integration PRs remain user-merge work; published evidence is not a main merge or formal phase closure."}, "boundary_unknowns_preserved": inventory["unknown_authority_or_scope_boundaries"], "review_activity": {"oracle_re_reviews": 0, "project_imports": 0, "tests_or_mutants_or_Docker": 0, "process_polls": 0, "source_Git_shared_docs_edits": 0}, "H4_full_acceptance": False, "phase_acceptance": False}
(OUT / "overlay.json").write_bytes(encoded(overlay))
summary = {"status": overlay["status"], "overlay_sha256": sha(OUT / "overlay.json"), "base_inventory_sha256_unchanged": sha(OLD), "acceptance_sha256": sha(ACCEPT), "original_rows_indexed": len(rows), "per_task_counts": summary_by_task, "uncovered_ids": overlay["uncovered_ids"], "required_new_prerequisite_rows": {"MV0_MV1": 13, "KR0_plan10_plus_retained_review10": 20, "KR12": 14}, "no_phase_or_H4_acceptance": True}
(OUT / "summary.json").write_bytes(encoded(summary))
print(json.dumps(summary))
