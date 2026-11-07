from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
TASK = ROOT / ".claude/worktrees/p5-native-reconciliation-runtime"
BASE = "5d76b491168936326ba4856a6cfefef54c2a3f4f"
Q = ROOT / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1"
OUT = Q / "algo-prepared-receiver-v1"
FILES = (
    "src/trader/execution/protection.py",
    "src/trader/store/repos/recon_runtime.py",
    "src/trader/sys/service/recon_runtime.py",
    "tests/unit/service/test_native_recon_algo_receiver.py",
)


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=TASK).decode("utf-8")


def nodes(raw: str) -> dict[str, str]:
    result: dict[str, str] = {}
    tree = ast.parse(raw)
    for item in tree.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result[item.name] = ast.dump(item, include_attributes=False)
        if isinstance(item, ast.ClassDef):
            for method in item.body:
                if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    result[f"{item.name}.{method.name}"] = ast.dump(method, include_attributes=False)
    return result


assert git("rev-parse", "HEAD").strip() == BASE
changed: dict[str, list[str]] = {}
added: dict[str, list[str]] = {}
hashes: dict[str, str] = {}
for name in FILES:
    original = nodes(git("show", f"{BASE}:{name}"))
    raw = (TASK / name).read_text(encoding="utf-8")
    current = nodes(raw)
    assert not set(original) - set(current), name
    changed[name] = sorted(key for key in original if original[key] != current[key])
    added[name] = sorted(set(current) - set(original))
    hashes[name] = hashlib.sha256((TASK / name).read_bytes()).hexdigest()
    for item in ast.walk(ast.parse(raw)):
        if not isinstance(item, ast.Call) or not isinstance(item.func, ast.Attribute):
            continue
        if item.func.attr == "parametrize" and item.args and isinstance(item.args[0], ast.Constant):
            literal = item.args[0].value
            if isinstance(literal, str):
                assert "request" not in {part.strip() for part in literal.split(",")}
assert changed[FILES[0]] == []
assert changed[FILES[1]] == ["NativeReconRepository._local_census_owned"]
assert changed[FILES[2]] == [
    "NativeLocalStateSource.__init__", "NativeLocalStateSource._check",
    "NativeLocalStateSource._check_desk", "NativeLocalStateSource._read_local_state",
    "NativeLocalStateSource.read_local_state",
]
assert changed[FILES[3]] == []
expected_tests = [
    "test_actual_retained_empty_census_never_grants_a_desk_restore",
]
assert added[FILES[3]] == expected_tests
plan = ROOT / ".cache/p5-design/PLAN.md"
proof = {
    "status": "SOURCE_RESTORE_WIP/NATIVE14UNRUN/UNKNOWN_BOOT_AND_SYSTEM_RECOVERY_HELD",
    "base_claim": BASE,
    "owner": "/root/recon_takeover",
    "source_commit": "to be recorded after this same source+HANDOFF commit",
    "files": hashes,
    "changed_original_methods": changed,
    "added_methods": added,
    "effective_scope": {
        "p5_plan_sha256": hashlib.sha256(plan.read_bytes()).hexdigest(),
        "owners": "E13/E17 and P5 Amendment5 unchanged; Root explicit restore release; PR153 Root frozen and UID149 no-active-writer protection releases; runtime_inputs Root/E11 read-only",
        "claim": BASE,
    },
    "authentic_custody": "Original Source-owned RetainedJob reads actual native same-Writer census+association map+financial root; all complete canonical images/risk/entry/fills/reductions/association/algo bindings validated before private issued census/owner/Task registry. Repeat actual census equality after original plan/fill I/O; same financial frame required. Loop acquires sorted original scoped Desk locks then validates ALL images/current scopes before any no-I/O/no-await missing-cover installation. DTO equality is never authority.",
    "projection": "Only actual bound Desk cover bytes identical to current native census enter local trade/algo DATA. Actual Desk census must be complete, no disappearing extra cover. Historical checkpoint entries retained; original inventory/fill/quantity/absence checks remain. Full5field marker/physical COMMIT/finalization/ALGO pending code unchanged from d7f.",
    "unknown_boot": "A cover or machine boot never donates the first reception boot. first_reception_boot_id must equal actual boot; foreign/None remains UNKNOWN and blocks ALL installations, preserving original timestamps/deadlines. Original STREAM notes currently emit None; no original immutable THIS receive boot join proven. Original initial first_cover_owned also consumes unknown STREAM mono; unchanged and reported to Root as producer gap.",
    "statics": {
        "ruff_check": "exit0 current whole4 plus changed Source after completeness guard",
        "ruff_format": "exit0 current whole4 plus changed Source check after completeness guard",
        "strict_mypy": "exit0 current whole4 plus changed Source/test2 after completeness guard; no source imports via find_spec",
        "import_contracts": "actual task PYTHONPATH;779 files/7673dependencies,32kept/0broken exit0",
        "async_fixture_AST": "actual task source whole receiver exit0, no test/product imports or native",
        "initial_authoring_findings": "Unused initial complexity noqa/line format, import organization/composite assert, and actual TradeRecord.fill_ids ABI is (order_id,trade_id) not str. Fixed before native; no measured runtime failure or fix claim.",
    },
    "native": {
        "dispatches": 0,
        "ALGO_unrun": 14,
        "old": "original6 DATA lock +5 nativeSQL/collector unchanged",
        "new3": "actual native same-turn empty census/root/Source-owned retained job; original issued/copy/no actor refusal and actual financial predecessor change. Explicitly not positive complete Source installation/health/authority acceptance.",
        "QUERY": "11UNRUN, d860 reviewOPEN1/causal6ebe; product earliest pass bug held pending original measured cause",
        "absence": "6UNRUN; original execution fence unchanged pending actual Source corrected-cut cause",
        "mandatory_pregate": "historical a2d RED10 outside scope remains RED; Root/E11 own current-parent remedies. No current native, supporting gate, ready push, merge, deployment or phase5+6 closure",
    },
    "remaining": "Actual SYSTEM startup producer/retained original reports (Root/E11); unknown first reception provenance; actual complete native Source positive receiver/install/cancel/commit controls; original pending effect recovery through real SYSTEM; actual opaque FOLLOW_ENGINE_ORDER via existing bounded order_by_id; retired cover support; PAPER/default/fullRuntime/independent integrated review/gates/deployment/phase acceptance",
}
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "RESTORE_SOURCE_PROOF.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
trace_names = [
    "src/trader_domain/user_events.py", "src/trader/store/repos/models.py",
    "src/trader/store/journal_db.py", "src/trader/store/repos/order_machine.py",
    "src/trader/store/repos/recon_runtime.py", "src/trader/sys/service/recon_runtime.py",
]
trace = {
    "status": "READONLY_SOURCE_TRACE/NO_NATIVE_CAUSE/UNKNOWN_RETAINED",
    "files": {name: hashlib.sha256((TASK/name).read_bytes()).hexdigest() for name in trace_names},
    "chain": [
        "EventStamp: original received_mono_ns/received_utc_ns/context; no boot field.",
        "DbJournal._note_pending: event_hash content hashes exact DispatchKey+evidence; OrderEventRow has evidence_json/hash and DISPATCH_EVIDENCE authenticates actual row. Neither records first reception boot.",
        "OrderMachine._stored_history: row.boot_id==DispatchRecord.tx2_boot_id plus native baseline/original clock/financial checks; _stored currentboot equality is current machine custody, not an explicit firstreceive boot producer.",
        "NativeReconRepository._fill_observation_owned STREAM branch authenticates original event/fill fields and observed_mono==event.stamp.received_mono, emits _NativeFillReception(...,None,event_id). This nullable historical boot is retained unchanged.",
        "QUERY branch has separately original Source boot-bearing receipt/audit causal join; earliest discarded-pass/current effect OPEN1 remains separately held.",
        "Restore refuses None/foreign first reception boot before any installation, no age-based effects/restamp/default. Initial _first_cover_owned unchanged and gap reported Root."
    ],
}
(OUT / "FIRST_RECEPTION_BOOT_SOURCE_TRACE.json").write_text(json.dumps(trace, indent=2) + "\n", encoding="utf-8")
hf = TASK / "docs/HANDOFF.md"
text = hf.read_text(encoding="utf-8")
paragraphs = text.split("\n\n")
matches = [index for index, paragraph in enumerate(paragraphs) if paragraph.startswith("SOURCE_WIP / ALL_NATIVE_UNRUN. recon_takeover successor")]
assert len(matches) == 1
paragraphs[matches[0]] = "SOURCE_WIP / ALL_NATIVE_UNRUN. recon_takeover successor / Root01a187fc / win-naji, SAME branch/task134. Current restore supplement is authored after exact claim5d76b491 and explicit Root/UID protection releases, source+checks recorded in this SAME commit. Actual Source-owned RetainedJob reads original same-Writer native census, strict association map and financial root; validates ALL complete canonical Cover/risk/entry/fills/reductions/algo scopes/association/original timing before issuing private actual census+root+Task registry. Actual sorted scoped Desk locks and all-image/current-scope checks precede no-I/O/no-await missing-cover loop installs; equal caller DATA and an unregistered Desk cannot authorize installation. Local-state consumer projects only actual bound Desk cover bytes identical to native census, retains prior history and original filled/quantity/absence checks. Cover/machine boot never donate first reception boot: None/foreign first receive remains UNKNOWN and blocks ALL batch installation, no restamp/renew/healthy shortcut. Original STREAM EventStamp/OrderEventRow/DbJournal evidence lacks receive boot; exact source trace FIRST_RECEPTION_BOOT_SOURCE_TRACE.json saved, original initial _first_cover_owned unknown STREAM mono also reported Root unchanged. Current4 source/test Ruff/check/format/strictmypy GREEN,32 actual task import contracts GREEN, actual cheap async fixture AST GREEN; initial pre-native authoring/type findings retained in RESTORE_SOURCE_PROOF.json. Prior Desk methods and all old receiver tests AST EXACT, Store only original census changed; original FULL5field marker/COMMIT/finalization/physical receipt unchanged from d7f. ALGO14UNRUN =6DATA+5nativeSQL/collector+3actual native empty-census/root/retained-worker refusal controls; new controls explicitly NOT positive complete Source install/health acceptance. Actual full positive Source receiver still OPEN. Existing d7f actual Source completionTask retains same compare sidecar/real sorted Cover locks through original RetainedJob->Writer->oneFULL; sameFULL complete Cover +closed ALGO pending/outbox +original finalized marker; real postCOMMIT receipt gates original-loop install, observer cannot unlock, no per-pass quiesce. Strict replay authenticates actual audit/cover/outbox/next matching full marker/pass/financial roots and keeps effect debt held. QUERYd860 reviewOPEN1/current-effect vs earlier discarded pass cause6ebe/all11UNRUN; absence69c6UNRUN with product fence unchanged; no causal product fix before actual original-source measured control. Historical mandatory PG a2d RED10 outside owned scope remains RED; Root/E11 current-parent remedies, no native dispatch/READY/merge/phase5+6 closure. ClaudeF50318+1skip/leg GREEN/released to Root does not qualify this Source. Root/E11 owns actual SYSTEM startup before first _submitted/write/Source.start and real retained actor reports, runtime_inputs UNTOUCHED; genuine empty tuple is legitimate, absent issuer unknown. Original RESTART_UNRESOLVED(SENT/UNKNOWN)/RESTART_NO_TX2(NOT_SENT) only, never TX2_COMMITTED(now). Next continue genuine original SYSTEM consumer when producer ABI released; actual pending-effect recovery, exact opaque child via existing bounded Binance.order_by_id, retired support and complete Source/PAPER/default/fullRuntime/acceptance remain OPEN. Normal sync prior60771 terminal LOCK_HELD (also86685/42795/68826/99703), no force/cache-mirror claim. الاسترجاع الفعلي مكتوب وفحوصه الساكنة ناجحة؛ بيانات التوقيت القديمة غير المثبتة والتشغيل والقبول الكامل ما زالت مفتوحة."
text = "\n\n".join(paragraphs)
old_rows = [line for line in text.splitlines() if line.startswith("| E13/E17 native reconciliation runtime |")]
assert len(old_rows) == 1
row = "| E13/E17 native reconciliation runtime | recon_takeover successor / Root01a187fc / win-naji | SOURCE_WIP/native0; actualFULLd7f +current restore after5d claim/actualcensus+root+Task/real scopedlocks/nativeprojection;14ALGO,11QUERY,6absenceUNRUN. Unknown first STREAM boot held; original SYSTEM startup Root/E11 pending. Current statics4 GREEN/import32/asyncfixtureAST0, mandatoryPG priorRED10, no READY/phaseclosure. |"
text = text.replace(old_rows[0], row)
hf.write_text(text, encoding="utf-8")
print(json.dumps({"proof": str(OUT / "RESTORE_SOURCE_PROOF.json"), "changed": changed, "new_unrun": 3}, indent=2))
