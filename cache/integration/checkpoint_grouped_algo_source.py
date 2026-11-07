from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
TASK = ROOT / ".claude/worktrees/p5-native-reconciliation-runtime"
BASE = "43393d668"
Q = ROOT / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1"
OUT = Q / "algo-prepared-receiver-v1"
FILES = ("src/trader/execution/protection.py", "src/trader/store/repos/recon_runtime.py", "src/trader/sys/service/recon_runtime.py", "tests/unit/service/test_native_recon_algo_receiver.py")


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=TASK).decode("utf-8")


def nodes(raw: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in ast.parse(raw).body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result[item.name] = ast.dump(item, include_attributes=False)
        if isinstance(item, ast.ClassDef):
            for method in item.body:
                if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    result[f"{item.name}.{method.name}"] = ast.dump(method, include_attributes=False)
    return result


def annotations(raw: str, cls: str) -> list[str]:
    body = next(item for item in ast.parse(raw).body if isinstance(item, ast.ClassDef) and item.name == cls)
    return [ast.dump(item, include_attributes=False) for item in body.body if isinstance(item, ast.AnnAssign)]


def imports(raw: str) -> list[str]:
    result = set()
    for item in ast.walk(ast.parse(raw)):
        if isinstance(item, ast.ImportFrom):
            result.add("." * item.level + (item.module or ""))
        elif isinstance(item, ast.Import):
            result.update(alias.name for alias in item.names)
    return sorted(result)


assert git("rev-parse", "HEAD").strip().startswith(BASE)
changed, added, hashes, old_nodes, new_nodes = {}, {}, {}, {}, {}
for name in FILES:
    old_raw = git("show", f"{BASE}:{name}")
    raw = (TASK/name).read_text(encoding="utf-8")
    old, new = nodes(old_raw), nodes(raw)
    assert not set(old) - set(new)
    changed[name] = sorted(key for key in old if old[key] != new[key])
    added[name] = sorted(set(new) - set(old))
    hashes[name] = hashlib.sha256((TASK/name).read_bytes()).hexdigest()
    old_nodes[name], new_nodes[name] = old, new
    assert imports(old_raw) == imports(raw), (name, "import graph changed")
    if name == FILES[1]:
        assert annotations(old_raw, "NativeAlgoCheckpoint") == annotations(raw, "NativeAlgoCheckpoint")
assert changed[FILES[0]] == ["ProtectionDesk.__init__", "_NativeReconAlgoCheckpointOwner._validate_native_algo_commit"]
assert changed[FILES[1]] == ["NativeReconRepository._algo_pending_owned", "_native_algo_cover_reference"]
assert changed[FILES[2]] == [
    "NativeLocalStateSource._check", "NativeLocalStateSource._check_desk",
    "NativeLocalStateSource._complete_native_algo_publication", "NativeLocalStateSource._prepare_native_algo_batch",
    "NativeLocalStateSource._publish_full_owned", "NativeLocalStateSource._validate_native_algo_commit",
    "NativeLocalStateSource.projection_facts",
]
assert changed[FILES[3]] == ["test_actual_native_sql_and_source_task_retain_pending_debt_until_physical_completion"]
for key in (
    "NativeReconRepository._algo_checkpoint_pending", "_native_algo_checkpoint_bytes",
    "_native_algo_pending_data", "NativeReconRepository._publication_marker_pending",
):
    assert old_nodes[FILES[1]][key] == new_nodes[FILES[1]][key]
for key in (
    "NativeLocalStateSource._commit_full_owned", "NativeLocalStateSource._verify_full_owner",
    "NativeLocalStateSource._validate_full_pass",
):
    assert old_nodes[FILES[2]][key] == new_nodes[FILES[2]][key]
selectors, total = [], 0
for item in ast.parse((TASK/FILES[3]).read_text(encoding="utf-8")).body:
    if not isinstance(item, ast.FunctionDef) or not item.name.startswith("test_"):
        continue
    count = 1
    for dec in item.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize":
            names = ast.literal_eval(dec.args[0])
            assert "request" not in {part.strip() for part in names.split(",")}
            count *= len(ast.literal_eval(dec.args[1]))
    selectors.append({"selector": FILES[3]+"::"+item.name, "UNRUN": count})
    total += count
assert total == 58
effective = json.loads((Q/"EXTERNAL_COMPONENTS_EFFECTIVE_SCOPE_156.json").read_text(encoding="utf-8"))
assert hashlib.sha256((ROOT/".cache/p5-design/PLAN.md").read_bytes()).hexdigest() == effective["inputs"][".cache/p5-design/PLAN.md"]
proof = {
    "status": "SOURCE_GROUPED_WIP/NATIVE58UNRUN/PRODUCER_AND_GUARD_ACCEPTANCE_OPEN",
    "source_commit": "recorded after SAME source/check/HANDOFF commit",
    "actualSourcePR": 156, "parentPR": 134,
    "claim": "08dd7a292 before grouped edits; original Source class-fence cause authored FIRST43393d668",
    "base": git("rev-parse", "HEAD").strip(),
    "owner": "/root/recon_takeover SAME actual Source156 branch; canonical cache/memory Root",
    "files": hashes, "changed_original_methods": changed, "added_methods": added,
    "effective_scope": effective,
    "actual_custody": [
        "Source groups every ordered original captured sidecar by unique actual Cover. One actual Cover lock and original beforeimage CAS per group, no repeated acquisition, chosen tuple or reducer replay.",
        "New private GroupPreparation retains all original tuple refs/derived unique current+retired slots and one complete staged final image; other fields/history order unchanged. Existing single path stays exact.",
        "Pure Source reference inventory requires every captured tuple exactly once and each Cover subsequence in original order before SAMEFULL and postCOMMIT receipt install. New fence captures original checker at trusted module initialization.",
        "Actual independent Source completion Task owns both closed prep types through original RetainedJob->Writer->oneFULL->trueCOMMIT->financial finalization->original-loop one final install; original task retires lock independently of observer cancellation.",
        "New closed group-v1 record is distinct from single-v1: ONE final native Cover successor +adjacent execution.native.algo.group_pending +unique PROTECTION_ALGO_GROUP_PENDING outbox. All selections retain parent/opaque/effect bindings. Next actual matching original full5 marker/pass/financial roots required on replay.",
        "Group codec validates each original selected DATA against SAME original complete image using unchanged original single codec (no reducer/I/O/actor). Unique slots assemble one expected final body; full canonical equality refuses any dropped/reordered/extra field/history change.",
        "Single model field annotations, single codec/decoder/pending producer, and original full5 marker AST EXACT. Added single `.selections` properties do not add serialized fields. Original physical commit/FULL validation/owner callbacks exact.",
        "All selections' effects emptiness is checked uniformly; original zeroexternaldebt semantic preserved, no zeroeffects bug/fix/applied receipt. Retired effects NEVER route to original current-targeting _act; no shadow actor/current swap/external dispatch/debt clear.",
    ],
    "fences": "New group Desk methods and actually consumed original slot/lock/covers helpers are module-captured originals. Existing broad Source.capture_fills fresh-class guard remains unchanged/unmeasured; original native class-replacement cause test43393 remains UNRUN. No false fix claim.",
    "statics": {
        "ruff_check": "whole4 exit0", "ruff_format": "whole4 exit0",
        "strict_mypy": "whole4 exit0", "asyncfixtureAST": "actual task whole receiver exit0/no imports/native",
        "import_graph": "Actual project module import sets exact from43393 for all4. Reuse last actual task32kept/0broken result, no unchanged replay.",
        "initial_authoring": "Initial union-negative type narrowing/name reuse/complexity/raw regex/format findings corrected before native. Closed explicit type branches retain all error/debt paths. Source-only trace found declared second client copied another opaque algo ID; corrected by nullable original ID before original query resolves it, original times/deadlines unchanged. Root owns durable fixture identity lesson; no AGENTS shared edit by successor.",
    },
    "native": {"dispatches": 0, "receiver_total_UNRUN": total, "actual_nativeSQL_Sourceworker": 20, "whole_positive_actualSource_install": "UNRUN/OPEN, never inferred from DATA", "QUERY": "11UNRUN/OPEN1 earliest-source-vs-currenteffect causal product HOLD", "absence": "6UNRUN/product fence unchanged/source corrected-cut cause HOLD"},
    "selectors": selectors,
    "mandatory_pregate": "Latest exactclean d7f35016b session44884 terminal1,437changed415py RED10 inherited/unowned; no new owned source/test/async finding. PRE_GATE_D7F35016.log retained. Current source supporting/full/native gate not run; Root/E11 parent remedies and exact current clean PG/all-owner affected receipts still required.",
    "remaining": "Original SYSTEM startup and actual retained actor reports Root/E11; unknown STREAM first reception boot/initial first-cover age; actual Source class-fence measured cause+remedy; exact targeted retired effects and real opaque child receiver; positive whole native Source root/read/census/commit/install/cancel controls; PAPER/default/fullRuntime/phase5+6 review/gates/deployment/acceptance. No READY/merge/LIVE claim.",
    "sync": "last normal80530 terminal1 LOCK_HELD; no override/cache mirror claim",
}
(OUT/"GROUPED_COVER_SOURCE_PROOF.json").write_text(json.dumps(proof,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
p=TASK/"docs/HANDOFF.md"
s=p.read_text(encoding="utf-8")
a=s.split("\n\n")
idx=[i for i,x in enumerate(a) if x.startswith("SOURCE_WIP / ALL_NATIVE_UNRUN. recon_takeover successor")]
assert len(idx)==1
a[idx[0]]="SOURCE_WIP / ALL_NATIVE_UNRUN. recon_takeover successor / Root01a187fc / win-naji, SAME actual Source branch codex/p5-native-reconciliation-runtime, DRAFT PR156 https://github.com/prositesa/crypto/pull/156; PR134 is separate native-order-machine parent@dbba81ff, frozen153@fb29/149@8c9 overlap releases retained. Current GROUPED Source checkpoint follows exact claim08dd7a292; native class-fence cause was authored FIRST43393d668. Actual Source groups ALL ordered original sidecars by unique current/retired actual Cover: one real sorted Cover lock/one beforeimage CAS/each original tuple+effects ONCE/one complete final image. Pure Source reference inventory rejects extra/dropped/duplicate/reordered tuples before FULL and actual receipt install. Original independent completion Task retains original RetainedJob->Writer->oneFULL->realCOMMIT/financial finalization->one original-loop current+retired install/lock retirement; observer cancellation cannot unlock or revoke COMMIT, no per-pass quiesce. Distinct closed group-v1 writes ONE final native Cover successor +adjacent execution.native.algo.group_pending/unique original outbox with ALL target-bound effect refs; replay requires original audit owner/cover adjacency/outbox/next matching SAME full5 marker/pass/financial roots. Existing single-v1 field annotations/codec/decoder/pending producer and original full5 marker AST EXACT; single .selections properties add no serialized fields; actual commit/Full validation/owner algorithms exact. New group methods and consumed slot/lock/covers helper fences capture originals at trusted moduleinit. Broad old capture_fills class-fence remains unchanged/unmeasured; actual native causal1UNRUN, no product guard fix before real measurement. Actual receiver58UNRUN (20nativeSQL/Sourceworker current/retired/mixed/two-retired; group real locks/order/ambiguity/bounds/codec/cancel +prior source/data/boot controls), actual complete Source positive root/read/census/COMMIT/install proof still OPEN. Whole4 Ruff/check/format/strictmypy GREEN, own asyncfixtureAST GREEN; project import sets exact, retain previous32 actual task contracts GREEN without replay. GROUPED_COVER_SOURCE_PROOF.json pins exact source/selectors/initial pre-native findings. Root routes fixture opaque-ID lesson; no successor shared AGENTS edit. Restorebc0 retains issued actual census/root/Task, original plan/fill/reduction/association/complete-image validation, sorted native scoped empty Desk installs/noI/O/noawait and actual native-cover local projection; first receive bootNone/foreign remainsUNKNOWN and blocks ALL batch install, never donate cover/machine boot/restamp/renew. E11 independently traced actual stream transient delivery tag/no durable boot join; original first-cover unknown-mono age gap remains reported/unchanged. Original projection already checks selected effects emptiness, prior zeroeffects bug report REFUTED/corrected; grouped consumer preserves all selections zero-debt semantics, no fakeapplied receipt. Retired effects remain held and NEVER route to current _act/temporary swap/shadow actor; actual SYSTEM startup/report provenance Root/E11 and genuine opaque child receiver still OPEN. Only original RESTART_UNRESOLVED(SENT/UNKNOWN)/RESTART_NO_TX2(NOT_SENT), no TX2_COMMITTED(now); genuine returned empty scan is legitimate, absent producer unknown. QUERYd860 reviewOPEN1/causal6ebe all11UNRUN; absence69c6UNRUN and raw fence unchanged; no causal product fix before actual original-source measure. Latest mandatory PG44884 exactclean d7f35016b TERMINAL1,437changed415py RED10 inherited unowned input/pins; whole415mypy only account_seed655 missingpositions, no new owned source/test/async error; PRE_GATE_D7F35016.log retained. Root/E11 owns parent remedies; current source supporting/native/fullgate/READY/merge/phaseclosure UNRUN. Effective P5 PLAN9d693939 includes EXTERNAL-COMPONENTS-20261107, RULESacfbf837/readme589d5636 requalified in EXTERNAL_COMPONENTS_EFFECTIVE_SCOPE_156.json; approved grouped source scope unchanged. CCXT public/offline comparison remains existingvenueowners/Root, no install/private signing/second authority or acceptance implied. Next actual bounded Source startup/effect/child producer work after this coherent checkpoint; positive complete Source/PAPER/default/fullRuntime/review/gates/deployment/phase5+6 acceptance remain OPEN. Last normal sync80530 terminal LOCK_HELD, no override/cache mirror claim. التجميع الفعلي مكتوب وفحوصه الساكنة ناجحة؛ التشغيل والقبول الكامل وبراهين المنتج الأصلية ما زالت مفتوحة."
s="\n\n".join(a)
rows=[r for r in s.splitlines() if r.startswith("| E13/E17 native reconciliation runtime |")]
assert len(rows)==1
s=s.replace(rows[0],"| E13/E17 native reconciliation runtime | recon_takeover successor / Root01a187fc / win-naji | DRAFT PR156 Source (134 separateparent), SOURCE_WIP/native0; actualFULL/restore/grouped oneCover/oneLock/all original sidecars/one finalimage authored after08dd;58receiver/11QUERY/6absenceUNRUN. Actual classcause FIRST43393, bootNone/SYSTEM/targeted effects/child/positive wholeSource OPEN. Statics4 GREEN/import32 retained/asyncfixture0, PGd7f35016RED10, effectivePLAN9d693939 externalamend qualified; no READY/phaseclosure. |")
p.write_text(s,encoding="utf-8",newline="\n")
print(json.dumps({"proof":str(OUT/"GROUPED_COVER_SOURCE_PROOF.json"),"UNRUN":total,"changed":changed},indent=2))
