"""Freeze the DATA projection proposal with original replay/lookup AST inverse."""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN = "76bcee2c7f081e849f8bc66247e1505c9fa92fee"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def find(parent: ast.AST, name: str) -> ast.AST:
    return next(node for node in parent.body if isinstance(node,(ast.FunctionDef,ast.ClassDef)) and node.name==name)


paper_old_text = (HERE/"paper.original.py").read_text()
paper_new_text = (HERE/"paper.candidate.py").read_text()
paper_old = ast.parse(paper_old_text)
paper_new = ast.parse(paper_new_text)
old_repository, repository = find(paper_old,"PaperRepository"), find(paper_new,"PaperRepository")
unchanged_bytes = {}
for name in ("_sync","_trusted","_fingerprint","_remember_checkpoint","_known_checkpoint_origin"):
    same = ast.get_source_segment(paper_old_text,find(old_repository,name)) == ast.get_source_segment(paper_new_text,find(repository,name))
    assert same
    unchanged_bytes[name] = same

consume = find(repository,"_consume")
event_loop = next(node for node in ast.walk(consume) if isinstance(node,ast.For) and isinstance(node.target,ast.Name) and node.target.id=="event")
effect_index = next(i for i,node in enumerate(event_loop.body) if isinstance(node,ast.With))
project_index = next(i for i,node in enumerate(event_loop.body) if isinstance(node,ast.If) and "self._index_protection_history(event, risk_publication)" in ast.unparse(node))
assert project_index == effect_index+1
assert event_loop.body[effect_index].body[-1].targets[0].attr == "_after"


class RestoreReplay(ast.NodeTransformer):
    def visit_AnnAssign(self,node:ast.AnnAssign) -> ast.AST | None:
        if isinstance(node.target,ast.Name) and node.target.id=="risk_publication":
            return None
        return self.generic_visit(node)
    def visit_If(self,node:ast.If) -> ast.AST | None:
        if len(node.body)==1 and "self._index_protection_history(event, risk_publication)" == ast.unparse(node.body[0]):
            return None
        return self.generic_visit(node)
    def visit_Assign(self,node:ast.Assign) -> ast.AST | None:
        if isinstance(node.targets[0],ast.Name) and node.targets[0].id=="risk_publication":
            node.targets = [ast.parse("self._risk_publication = None").body[0].targets[0]]
        elif isinstance(node.value,ast.Name) and node.value.id=="risk_publication":
            return None
        return self.generic_visit(node)


RestoreReplay().visit(consume)
repository.body = [node for node in repository.body if not(isinstance(node,ast.FunctionDef) and node.name in {"_index_protection_history","_protection_history_at"})]
for name in ("__init__","_reset"):
    function=find(repository,name)
    function.body=[node for node in function.body if not(
        isinstance(node,(ast.Assign,ast.AnnAssign)) and isinstance(node.target if isinstance(node,ast.AnnAssign) else node.targets[0],ast.Attribute)
        and (node.target if isinstance(node,ast.AnnAssign) else node.targets[0]).attr in {"_protection_history","_protection_history_head"}
    )]
for node in paper_new.body:
    if isinstance(node,ast.ImportFrom) and node.module=="trader.store.repos.paper_risk":
        node.names=[name for name in node.names if name.name!="_dispatch_record_from_json"]
assert dump(paper_old)==dump(paper_new)

protection_old=ast.parse((HERE/"paper_protection.original.py").read_bytes())
protection_new=ast.parse((HERE/"paper_protection.candidate.py").read_bytes())
origin_old=find(protection_old,"_protection_origin_at")
origin_new=find(protection_new,"_protection_origin_at")
start=next(i for i,node in enumerate(origin_old.body) if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id=="rows")
end=next(i for i,node in enumerate(origin_old.body[start:],start) if isinstance(node,ast.If) and ast.unparse(node.test)=="plan is None or first is None")
lookup=next(i for i,node in enumerate(origin_new.body) if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id=="history")
choice=origin_new.body[lookup+1]
assert isinstance(choice,ast.If) and ast.unparse(choice.test)=="history is None"
assert [dump(node) for node in choice.body]==[dump(node) for node in origin_old.body[start:end]]
origin_new.body[lookup:lookup+2]=choice.body
protection_new.body=[node for node in protection_new.body if not(isinstance(node,(ast.FunctionDef,ast.ClassDef)) and node.name in {"_ProtectionHistory","_fold_protection_history"})]
assert dump(protection_old)==dump(protection_new)

contract=HERE/"contracts/paper_risk.actual.py"
assert contract.read_bytes()==subprocess.check_output(["git","show",f"{PIN}:src/trader/store/repos/paper_risk.py"],cwd=ROOT)
proof={
    "status":"FROZEN_CACHE_DATA_LOOKUP_NOT_SOURCE_QUALIFICATION",
    "pin":PIN,
    "decision":"P5-REPLAYED-PROTECTION-HISTORY-LOOKUP-20261125, Root explicit design ACK; claim3eed15a03bc21fa1c1f626cdcc15292705921e4f",
    "actual_cause":"Current76b native second checkpoint fails original PRE-FULL _protection_origin_at history scan. X86 all5PUB/trade4.864223 succeed but pending PROTECT assertion remains separate Source lifecycle debt. First native PUB1.3977 is complete vs older partial stages, no causal speed comparison. No source performance or5s closure claimed.",
    "no_existing_index_substitution":"Effect index contains debts/completions, not the ENTRY plan; current machine contains only latest order; Saved _chains have financial state chronology, not risk plan/first observed fill. New projection contains only verified Risk DATA, never facts reconstructed from ledger.",
    "verification_order":"Original every-event Writer check and replay_primary_effect_event context remain. Risk.verify receives all original actual event/cut/parent/economicSaved/observedSaved/queryServed inputs, returns a local publication immediately installed as before. Only AFTER that context exits (including original effect replay checks) does projection consume the actual verified publication. Global check_complete/financial/unpublished checks and final _Trust restoration still run unchanged. Failure means no completed _Trust, so partial projection cannot be read; next original full/reset clears it.",
    "fold":"For PRIMARY keys only, immutable _ProtectionHistory stores original plan text, first observed nonempty-fill evidence reception mono, latest order text, or an unprojectable/error marker. Original actual DispatchKey comes from its checked dispatch JSON using existing decoder. Original key-purpose filtering equals old lookup subject; every unrelated physical Risk row is STILL fully verified. Projection head advances for every accepted Risk event including non-primary/no-dispatch rows. No ledger/clock recalculation/restamp/approval/current permission stored.",
    "equivalence_induction":"Empty fold is plan=None/first=None/order=None as old scan. Each matching verified row updates order exactly when order_json present, applies original plan text equality/conflict and first nonempty observed-fill reception in ascending real seq order. First error state persists; it is never thrown eagerly. Sparse snapshot appended only when DATA state changes. Binary search at limit chooses precisely the old fold over matching rows seq<=limit; no historical order retains ORIGINAL current-machine order fallback. Error snapshot is ineligible and executes untouched full scan, preserving original error class/message/order; no Exception/traceback retained, no budget/OS/cancel caught.",
    "lookup_guard":"Only completed existing _trust, actual current journal/publication association, current real Risk event id==projection head and _after>=limit permit considering an index read. Existing _trusted(writer,_fingerprint(writer)) is called freshly at actual return, proving same real Writer and current total_changes/data_version. No pinned snapshot assumed. Unknown SQL/foreign commit/rollback/new Writer/source-head movement/in-flight replay/untrusted prefix/missing coverage/error state return None and run exact old loop. This is ordinary replay DATA indexing like _chains, not authority/issued/census state. Snapshot return is frozen primitive DATA only.",
    "fallback_and_tail":"The ENTIRE old SQL+for scan is AST-verbatim in fallback: every row _event/from_bytes, actual DispatchKey, latest order, original plan/first fill parsing and errors. All original physical target observation/current-order/head/source-limit header and final strict plan/approval/spec/facts/request, current ledger reservation/NEW association, Saved-at-limit, complete own-fill/quantity/client/scope/deadline/boot checks remain AST-verbatim. Native Source/Task/FULL/current financial authorization is never supplied by index.",
    "own_full_v2":"Existing guarded own-checkpoint origin reuse, same-Writer fresh fingerprint at reuse, exact payload/coordinate/current source prefix checks and finally own-entry cleanup remain byte-held. _Known/_Trust unchanged. This index does not replace those guards or broaden replay authority caches.",
    "bounds":"Index lookup O(log S_key) plus mandatory live fingerprint SQL, where S_key<=verified PRIMARY state-changing Risk rows. Update once per newly verified row, never rescans prefix. Memory O(PRIMARY keys+state changes+retained original plan/order strings), no full RiskInputs/models/engines/owners/callbacks/tracebacks in snapshots. Duplicate unchanged DATA produces no new snapshot; non-primary rows only update actual head. Historical limits require old snapshots, so no unapproved pruning/cap. Repository-owned lifetime/reset, no global registry/nonce/epoch/new schema or across-owner authority.",
    "inverse":{"whole_paper_AST_restored_by_only_projection_import_fields_methods_and_post_effect_hook_removal":True,"whole_protection_AST_restored_by_only_DATA_type_fold_and_lookup_branch_removal":True,"entire_old_scan_AST_verbatim":True,"all_other_original_predicates_and_replay_checks_held":True,"hook_after_effect_scope":True,"byte_held":unchanged_bytes},
    "readonly_dependency":{"path":str(contract),"sha256":sha(contract),"candidate":False},
    "regression":"Existing genuine Fill and tool-selected affected importer controls required by Root. Existing source/foreign_commit/own_rollback controls exercise unchanged shared _Trust/_fingerprint/_sync invalidation. No new mirror/donor/math-only fixture; no author runtime. Specific indexed path/historical bound/unknown-write current-source runtime remains UNRUN until Root diagnostics. All18/phase OPEN.",
    "static":"static-cache-02 AST/Ruff stdin/format/strict shadow mypy2 GREEN, fresh canonical cache removed; static01 no-redef2 preserved with unadopted-v1-typing. Only branch ordering fixed, no casts/ignores/new guards. Read-only actual paper_risk contract not adoption.",
    "lesson_packet":"Replace repeated full historical model reconstruction with a projection built AFTER original physical verify and effect checks; index only immutable source DATA, retain exact source-limit/error semantics and old full fallback, and prove real Writer/fingerprint/prefix at each read. Do not confuse derived history with current authorization or invent plan/fill facts from ledger. Measure actual runtime/load before claiming savings.",
    "limits":"No tracked source/docs/tests, fullPG/runtime/native/profiler by author. Root owns adoption/full frozen gates/SAME review/genuine regression and release. No deadline/freshness/financial/schema/parent validation weakened; Source lifecycle pending PROTECT remains separate."
}
(HERE/"source-proof.json").write_text(json.dumps(proof,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
files=["paper.original.py","paper.candidate.py","paper_protection.original.py","paper_protection.candidate.py","history-fold.patch","history-fold.inverse.patch","source-proof.json","build_candidate.py","format_candidates.py","static_prepare.py","freeze_packet.py"]
files += [str(path.relative_to(HERE)).replace("\\","/") for folder in ("static-cache-01","static-cache-02","format-final-v2","contracts") for path in sorted((HERE/folder).rglob("*")) if path.is_file()]
manifest={"status":"FROZEN_CACHE_TWO_STORE_FILES_RELEASED_TO_ROOT","pin":PIN,"adoption_files":{f"src/trader/store/repos/{name}.py":{"path":str(HERE/f"{name}.candidate.py"),"sha256":sha(HERE/f"{name}.candidate.py")} for name in ("paper","paper_protection")},"patch_sha256":sha(HERE/"history-fold.patch"),"inverse_sha256":sha(HERE/"history-fold.inverse.patch"),"source_proof_sha256":sha(HERE/"source-proof.json"),"files":{name:{"sha256":sha(HERE/name),"bytes":(HERE/name).stat().st_size} for name in files}}
(HERE/"final-delivery.json").write_text(json.dumps(manifest,indent=2)+"\n")
print(json.dumps({"manifest":str(HERE/"final-delivery.json"),"manifest_sha256":sha(HERE/"final-delivery.json"),"proof_sha256":manifest["source_proof_sha256"],"patch_sha256":manifest["patch_sha256"]},indent=2))
