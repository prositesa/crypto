from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
TASK = ROOT / ".claude/worktrees/p5-native-reconciliation-runtime"
BASE = "3ab37dc77"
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


assert git("rev-parse", "HEAD").strip().startswith(BASE)
changed, added, hashes = {}, {}, {}
for name in FILES:
    old = nodes(git("show", f"{BASE}:{name}"))
    raw = (TASK / name).read_text(encoding="utf-8")
    new = nodes(raw)
    assert not set(old) - set(new)
    changed[name] = sorted(key for key in old if old[key] != new[key])
    added[name] = sorted(set(new) - set(old))
    hashes[name] = hashlib.sha256((TASK/name).read_bytes()).hexdigest()
assert changed[FILES[0]] == ["ProtectionDesk._check_native_recon_algo", "ProtectionDesk._install_native_recon_algo", "ProtectionDesk._prepare_native_recon_algo"]
assert changed[FILES[1]] == ["_native_algo_checkpoint_bytes"]
assert changed[FILES[2]] == ["NativeLocalStateSource._check_desk", "NativeLocalStateSource._prepare_native_algo_batch"]
assert changed[FILES[3]] == ["test_actual_native_sql_and_source_task_retain_pending_debt_until_physical_completion"]
selectors, total = [], 0
for item in ast.parse((TASK / FILES[3]).read_text(encoding="utf-8")).body:
    if not isinstance(item, ast.FunctionDef) or not item.name.startswith("test_"):
        continue
    count = 1
    for dec in item.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize":
            names = ast.literal_eval(dec.args[0])
            assert "request" not in {name.strip() for name in names.split(",")}
            count *= len(ast.literal_eval(dec.args[1]))
    selectors.append({"selector": FILES[3]+"::"+item.name, "unrun_nodes": count})
    total += count
assert total == 31
proof = {
    "status": "SOURCE_RETIRED_SLOT_WIP/NATIVE31UNRUN/MULTISLOT_AND_EFFECT_RECOVERY_OPEN",
    "source_commit": "to be recorded after SAME source+HANDOFF commit",
    "claim": git("rev-parse", "HEAD").strip(),
    "owner": "/root/recon_takeover",
    "files": hashes, "changed_methods": changed, "added_methods": added,
    "scope": "Root explicitly approved exact single-slot extension; claim3ab37 preceded edits. Same134 branch, original cache/memory owner; no runtime_inputs/other owner file edits.",
    "invariants": [
        "Unique original identity across current and ALL retired entries required, plus exact beforeRecord equality; current/retired ambiguity or duplicate lineage refuses under actual original Cover lock.",
        "Private nullable retired_index requires actual int notbool, nonnegative/inbounds and exact original resolved position. Index alone grants no authority; actual registry/task/lock/complete beforeimage CAS remain.",
        "Stage only selected original result; preserve current and all other retired positions/ordering/history, copy mutable data as before. Original reducer/effects tuple retained once, no recompute/deadline/reception renewal.",
        "Store derives the unique original slot from complete beforeimage, validates exact selected before/after canonical records and full image reverse CAS. No index/v1full marker/schema field added.",
        "Original sameFULL/postCOMMIT receipt and real Source completion Task gate actual selected slot install; no fake Source port/temporary current swap/retired external dispatch.",
    ],
    "statics": "Actual whole4 Ruff/check/format/strictmypy exit0, final changed test Ruff/format/mypy exit0. Own asyncfixtureAST GREEN0. Actual import graph unchanged versus bc0 (same package edges), previous32 task contracts retained; no unchanged native replay.",
    "initial_findings": "Unused initial codec complexity noqa and one new native-case complexity noqa/format corrected before native. New unselected damage tests alter original timestamp by+1, never rely on after.state differing from before.state.",
    "new_controls": "One real Desk exact retired slot/history/zero current mutation;3 ambiguous identity controls;4 strict boolean/negative/oob/other real index controls against actual registered preparation;4 closed complete-image DATA corruption refusals. Original5 native SQL/Source-owned worker cases additionally apply to retired path (+5), total31UNRUN. No positive whole actual Source installation/health claim.",
    "selectors": selectors,
    "preserved": "Original active/retired comparison algorithm unchanged; no H1-H5 algorithm moves/refactors. Original Store methods/Source FULL marker/physical COMMIT/finalization/receipt/current boot/SYSTEM fences exact from3ab; QUERY/absence causal production unchanged.",
    "temporary_hold": "Source still ONE selected update per Cover; multiple selected current+retired/two retired of one Cover remains honest held, accepted TEMPORARILY by Root, not ALGO closure. Next grouped oneCover/oneLock/original sidecars once/one final image+effectrefs/one FULL/receipt.",
    "external_effect_hold": "Original _act generally targets cover.algo. Retired effects NEVER route there or swap current/shadow Cover; remain pending until actual selected-slot/client/opaque child targeted receiver +original SYSTEM startup/report provenance is qualified.",
    "other_open": "Native0; mandatoryPGpriorRED10/current parent Root/E11 remedies; QUERY11 and absence6UNRUN no productfix before original measured control. Actual initial STREAM receiveboot UNKNOWN, real SYSTEM startup ABI Root/E11, complete positive native Source controls/PAPER/default/fullRuntime/phase5+6 acceptance OPEN.",
    "sync": "Normal session80530 terminal exit1 LOCK_HELD; no override/no cache mirror claim",
}
(OUT/"RETIRED_SLOT_SOURCE_PROOF.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
p = TASK / "docs/HANDOFF.md"
s = p.read_text(encoding="utf-8")
a = s.split("\n\n")
idx = [i for i, part in enumerate(a) if part.startswith("SOURCE_WIP / ALL_NATIVE_UNRUN. recon_takeover successor")]
assert len(idx)==1
prior = a[idx[0]]
cut = prior.find(" ROOT APPROVED retired-slot continuation EXACT CLAIM BEFORE")
assert cut >= 0
prior = prior[:cut]
prior = prior.replace("ALGO14UNRUN =6DATA+5nativeSQL/collector+3actual native empty-census/root/retained-worker refusal controls", "ALGO31UNRUN includes original6DATA+10nativeSQL/collector(current+retired)+3actual native empty-census/root/retained-worker refusal controls +12strict retired-slot/complete-image DATA controls")
prior += " Current single retired-slot extension authored after exact claim3ab37: unique original current+ALLretired identity, strict int/notbool/inbounds/exact private slot, whole beforeimage CAS and unchanged other slots/current; same original tuple/effects once, actual postCOMMIT receipt installs only selected slot. Store derives index from complete image, closed v1/fullmarker unchanged. RETIRED_SLOT_SOURCE_PROOF.json pins current statics4 GREEN, AST suppliers and all31UNRUN selectors; original current/native paths retained. Multiple selected records of SAME Cover still HOLD under existing onePreparation ABI, Root accepted TEMPORARILY only; next required grouped perCover oneLock/beforeCAS/ordered original sidecars once/one final complete image+effectrefs/oneFULL/receipt. Retired effects remain held; original _act targets current so never route old effects there, never temporary swap/shadowCover. No actual SYSTEM producer receipt yet. Prior source restore bc0bcffb7 pushed; current source/check/HF same commit, no native. Normal sync80530 terminal LOCK_HELD, no override."
a[idx[0]] = prior
s = "\n\n".join(a)
rows=[x for x in s.splitlines() if x.startswith("| E13/E17 native reconciliation runtime |")]
assert len(rows)==1
s=s.replace(rows[0], "| E13/E17 native reconciliation runtime | recon_takeover successor / Root01a187fc / win-naji | SOURCE_WIP/native0; actualFULLd7f/restorebc0/current strict retired slot after3ab claim;31ALGO,11QUERY,6absenceUNRUN. Grouped oneCover/multiple sidecars required next, retired effects/SYSTEM/unknown firstboot held. Statics4 GREEN/import32 retained/asyncfixtureAST0, mandatoryPGpriorRED10; no READY/phaseclosure. |")
p.write_text(s, encoding="utf-8")
print(json.dumps({"proof":str(OUT/"RETIRED_SLOT_SOURCE_PROOF.json"),"total_unrun":total,"changed":changed}, indent=2))
