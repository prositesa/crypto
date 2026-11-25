"""Freeze exact owned-FULL origin reuse with original predicate/body inverses."""
from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIN = "59a039a5976ee72dd6b93c0a6d474bbe8cbb4f99"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def top(tree: ast.AST, name: str) -> ast.AST:
    return next(n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == name)


paper_old = ast.parse((HERE/"paper.original.py").read_bytes())
paper_new = ast.parse((HERE/"paper.candidate.py").read_bytes())
old_text = (HERE/"paper.original.py").read_text()
new_text = (HERE/"paper.candidate.py").read_text()
for method in ("_sync", "_reset", "_trusted", "_fingerprint"):
    before = top(top(paper_old, "PaperRepository"), method)
    after = top(top(paper_new, "PaperRepository"), method)
    assert ast.get_source_segment(old_text, before) == ast.get_source_segment(new_text, after)
assert ast.get_source_segment(old_text, top(paper_old,"_Trust")) == ast.get_source_segment(new_text,top(paper_new,"_Trust"))
known = top(paper_new, "_Known")
known.body = [n for n in known.body if not (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == "checkpoint")]
repository = top(paper_new, "PaperRepository")
repository.body = [n for n in repository.body if not (isinstance(n, ast.FunctionDef) and n.name in {"_remember_checkpoint", "_known_checkpoint_origin"})]
assert dump(paper_old) == dump(paper_new)

old = ast.parse((HERE/"paper_protection.original.py").read_bytes())
new = ast.parse((HERE/"paper_protection.candidate.py").read_bytes())
check = top(new, "check_checkpoint")
assert [arg.arg for arg in check.args.kwonlyargs] == ["checkpoint"]
check.args.kwonlyargs = []
check.args.kw_defaults = []
lookup = next(i for i,n in enumerate(check.body) if isinstance(n, ast.Assign) and any(isinstance(t,ast.Name) and t.id=="origin" for t in n.targets))
fallback = check.body[lookup+1]
assert isinstance(fallback, ast.If) and len(fallback.body)==1 and not fallback.orelse
old_check = top(old, "check_checkpoint")
old_origin = next(n for n in old_check.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="origin" for t in n.targets))
assert dump(fallback.body[0]) == dump(old_origin)
check.body[lookup:lookup+2] = fallback.body

publish = top(new, "publish_checkpoint")
index = next(i for i,n in enumerate(publish.body) if isinstance(n,ast.Try) and n.finalbody)
guarded = publish.body[index]
assert len(guarded.finalbody)==1 and "paper._known.pop(checkpoint_id, None)" == ast.unparse(guarded.finalbody[0])


class RemoveRemember(ast.NodeTransformer):
    count = 0
    def visit_Expr(self, node: ast.Expr) -> ast.AST | None:
        if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == "_remember_checkpoint":
            self.count += 1
            return None
        return self.generic_visit(node)


remove = RemoveRemember()
remove.visit(guarded)
assert remove.count == 1
publish.body[index:index+1] = guarded.body
row_calls = 0
for node in ast.walk(new):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "check_checkpoint":
        count = sum(keyword.arg == "checkpoint" for keyword in node.keywords)
        row_calls += count
        node.keywords = [keyword for keyword in node.keywords if keyword.arg != "checkpoint"]
assert row_calls == 2
assert dump(old) == dump(new)

proof = {
    "status": "FROZEN_CACHE_V2_NOT_SOURCE_QUALIFICATION",
    "pin": PIN,
    "decision": "P5-CHECKPOINT-OWN-FULL-VALIDATION-REUSE-20261125 / Root claim520870b0; explicit race refinement after actual Writer contract read",
    "measured_cause": "Current59a NEW4 GREEN4/8314f794 held. Fill B009f8a28 first4PUB success then fifth post-FULL consume_checkpoint/check_checkpoint/_protection_origin_at deadline; NB2a20a05d firstPUB succeeds2.030742497wall/1.616844569CPU, second replay/require_full budget expiry. First complete2.03s vs earlier partial1.27s are unequal work; NO speed comparison/savings/5s closure inferred.",
    "duplicate_source": "Same publish_checkpoint first runs check_checkpoint and obtains origin before FULL. Its transaction writes only checkpoint plus optional effect-completion/consumption rows, not a new Risk publication. Successful post-FULL _sync consumes that same checkpoint; consume_checkpoint repeats check_checkpoint's historical origin scan, and same-_sync closure readers call _checkpoint_row and repeat it again. Actual row/audit/predecessor/payload remain read; only the already-validated historical origin is reusable at unchanged prefix.",
    "existing_physical_guard": "Remember only under ORIGINAL successful own-FULL extension: still_trusted, trusted nonNone, same actual Writer, trusted.fingerprint==preFULL before and unchanged data_version after COMMIT. Existing _sync independently compares actual entry fingerprint; unknown write/nonincremental _reset clears _known. _Trust/_trusted/_fingerprint/_sync/_reset bodies remain byte/AST unchanged. No transaction success -> no registration.",
    "race_contract": "WriterConnection.open uses sqlite3 autocommit=True; transaction explicitly COMMITs before post-FULL sync. read_budget opens NO transaction and denies BEGIN/savepoint; query fetches/closes each cursor. Thus there is no pinned snapshot between _sync entry and reuse. V1 lacking a reuse-point fingerprint is UNADOPTED. V2 stores the EXISTING guarded after-_Trust as plain checkpoint data. At every eligible reuse, reader checks same actual Writer and fresh _fingerprint(writer)==after trust mark under original read budget. A foreign commit after _sync entry or same-Writer unknown write/rollback misses and executes unchanged full scan. No new epoch, cache validity token, fake snapshot or framework.",
    "exact_reuse": "Existing _Known gains optional (_Trust,checkpoint sequence,audit sequence,PaperProtectionOrigin) DATA, keyed by existing own-row event id. Reader requires exact physical seq/audit/canonical payload and current same journal._publication, nonempty actual risk graph and current.event_id==validated origin.current_publication_id. These are actual owner/prefix/data coordinates, not code/class defining-origin or issued authentication. No pointer to a minted capsule grants anything. Source/Risk movement misses without new refusal.",
    "all_real_predicates": "check_checkpoint always executes ORIGINAL closed fields/phase/type validation and every subsequent canonical/digest/trade/fill/stop/binding/boot/deadline/schema predicate. The only conditional replaces _protection_origin_at with already verified origin; its FULL original call remains verbatim fallback. Only _checkpoint_row and consume_checkpoint pass actual event DATA AFTER unchanged physical journal._event/audit checks. Their predecessor/read checks stay. Other check_checkpoint callers have default checkpoint=None and run full original scan; next jobs/historical Q closure/foreign/new Writer/untrusted/reset paths also run full scan.",
    "lifetime": "Retain entry until entire same synchronous post-FULL _sync completes, so later closure checks can reuse it. A finally pops ONLY this checkpoint_id after successful/failed fingerprint, budget, sync, or reset. Before registration there is no entry. No await/cross-thread/cross-job sharing, persistent origin memo, registry, new authority cache or published schema. Actual replay/effect-index/completion/consumption/audit/mirror/current/readbudget/FULL operations are not skipped.",
    "inverse": {"paper_whole_ast_restored_by_only_removing_Known_field_and_two_plain_methods": True, "protection_whole_ast_restored_by_only_removing_origin_reuse_plumbing_and_own_FULL_lifetime": True, "original_origin_scan_call_AST_verbatim": True, "all_remaining_check_checkpoint_predicates_AST_verbatim": True, "actual_two_event_row_audit_callers_only": row_calls},
    "regression_reachability": {
        "new_feature": "Existing genuine Fill is required changed producer regression (first4/fifth checkpoints and same-_sync consumers). Root must establish actual before/after with current source/router load; UNRUN by author.",
        "existing_own_full_foreign_rollback": "tests/unit/store/test_system_incremental_after_own_full.py::test_genuine_system_source_reuses_only_its_unchanged_full_and_matches_original_bytes[none|foreign_commit|own_rollback] executes actual foreign sqlite3 commit (DV changes), actual own rollback (total_changes changes) and normal own FULL. Primary counterpart test_primary_observed_source_after_own_full.py::test_genuine_primary_new_source_reuses_only_its_own_full_and_matches_original_bytes preserves same original trust guard controls. These retained controls exercise shared _Trust/_fingerprint/_sync invalidation machinery, not falsely claimed checkpoint-specific race coverage.",
        "scope": "Root full pregate selects whole affected importers; no handpicked qualification. No new tests/math-only mirrors/donor fixtures or author runtime. Current checkpoint-specific delayed-foreign race static source path proved; dynamic current-source confirmation remains required Root evidence.",
    },
    "static": "Final static-current-03 AST/Ruff stdin/format2/strict shadow mypy2 GREEN; fresh canonical cache removed. Read-only actual59a paper_risk7a60 contract resolves measured old-worker API errors; it is NOT an adoption candidate. Original stale-dependency static01 logs preserved.",
    "lesson_packet": "Reuse a prechecked historical origin only through actual known-own-FULL/prefix machinery, without skipping the surrounding validator. Autocommit read budgets do not pin a snapshot: recheck real Writer fingerprint at reuse, fallback on any change, and finally clear only the own row after all same-sync consumers. Distinguish complete vs partial timings; do not claim savings from unequal work.",
    "limits": "No tracked source/docs/tests/gates/runtime/native by author. Root owns actual adoption, full frozen PG, SAME integrated review, genuine regression and final phase. All real5s6s/TTL/financial/currentness/foreign/rollback protections held; all18 OPEN.",
}
(HERE/"source-proof.json").write_text(json.dumps(proof,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
files=["paper.original.py","paper.candidate.py","paper_protection.original.py","paper_protection.candidate.py","checkpoint-own-full.patch","checkpoint-own-full.inverse.patch","source-proof.json","build_candidate.py","format_candidates.py","static_prepare.py","freeze_packet.py"]
for folder in ("static-cache-01","strict-current-contract-02","static-current-03","format-final-v2"):
    files += [str(path.relative_to(HERE)).replace("\\","/") for path in sorted((HERE/folder).rglob("*")) if path.is_file()]
manifest={
    "status":"FROZEN_CACHE_V2_SOURCE_LEASE_RELEASED_TO_ROOT",
    "pin":PIN,
    "adoption_files":{f"src/trader/store/repos/{name}.py":{"path":str(HERE/f"{name}.candidate.py"),"sha256":sha(HERE/f"{name}.candidate.py")} for name in ("paper","paper_protection")},
    "patch_sha256":sha(HERE/"checkpoint-own-full.patch"),
    "inverse_sha256":sha(HERE/"checkpoint-own-full.inverse.patch"),
    "source_proof_sha256":sha(HERE/"source-proof.json"),
    "unadopted":"unadopted-v1-no-reuse-fingerprint; never adopt prior b4ddea/d61c or patch1a579",
    "readonly_dependency_not_candidate":"strict-current-contract-02/paper_risk.actual.py exact59a7a60 only",
    "files":{name:{"sha256":sha(HERE/name),"bytes":(HERE/name).stat().st_size} for name in files},
}
(HERE/"final-delivery.json").write_text(json.dumps(manifest,indent=2)+"\n")
print(json.dumps({"manifest":str(HERE/"final-delivery.json"),"manifest_sha256":sha(HERE/"final-delivery.json"),"proof_sha256":manifest["source_proof_sha256"],"patch_sha256":manifest["patch_sha256"]},indent=2))
