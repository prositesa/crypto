"""Independent final source review metadata; no product import or execution."""
from pathlib import Path
import ast
import hashlib
import json

base = Path("//?/C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1")
review = base / "independent-final-r1"
work = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
freeze = json.loads((base / "SOURCE_FREEZE.json").read_text(encoding="utf-8"))
assert sha(base / "SOURCE_FREEZE.json") == "43d6eada3e87f82ff5e13c8ef5d8b85f1299df01c8b5fa3f646908359feff21b"
observed = {}
for row in freeze["files"]:
    assert sha(base / row["candidate"]) == row["sha256"]
    assert sha(base / row["delivery_relative"]) == row["sha256"]
    assert sha(review / row["candidate"]) == row["sha256"]
    tree = ast.parse((review / row["candidate"]).read_text(encoding="utf-8"))
    compile(tree, row["logical"], "exec")
    observed[row["logical"]] = row["sha256"]
dependencies = {
    str(p.relative_to(work)).replace("\\", "/"): sha(p)
    for p in [work / "src/trader/sys/service/paper_clock.py", work / "src/trader/admin/ctl/paper_clock_binding.py", work / "src/trader/adapters/binance/client.py"]
}
mypy = json.loads((base / "MYPY9_RESULT.json").read_text(encoding="utf-8"))
assert mypy["exit"] == 1 and mypy["identity_qualified"]
report = {
    "reviewer": "/root/recovery_source independent from all4 author", "mode": "READONLY_SOURCE_BATCH; cache evidence only; no runtime imports/tests/Git/source mutations",
    "freeze_sha256": sha(base / "SOURCE_FREEZE.json"), "patch_sha256": sha(base / "CLOCK_PUBLICATION_SUPPLIER_REPAIR.patch"),
    "source_before_and_after": observed, "dependency_pins": dependencies,
    "reused": {"original_inputs": "255048e773cadf6f6d04cf70c50a42d5ec0ad3f2480a03745ec29b3f58e605b3", "original_supplier_review": sha(base / "INDEPENDENT_BATCH_REVIEW_FIRST_OPEN.json"), "original_inverse_and_zero_global": sha(base / "SOURCE_PROOF.json"), "provider_cofactor_inverse": sha(base / "provider-cofactor-v1/SOURCE_INVERSE_PROOF.json"), "static22": sha(base / "STATIC22.json")},
    "closed_source_observations": [
        "Original constructor/controller probe/invalidate are retained via defining completions; constructor checks originals before any consumed source/config collaborator and before registry insertion.",
        "Original publication mutex owns initial record and latest per-controller publication. Successful same-whole-predecessor probe CAS updates latest only, losing probe does not. Invalidate preserves latest finance while replacing only original owned Clock.",
        "Global weak controller records contain weak origin plus latest immutable owned Clock only. Provider records and service-index values are weak carrier refs; active operation row is removed only after successful original ContextVar.reset. No growing publication history or caller enrollment.",
        "Native Work captures genuine before Clock at original issuance before registration. Lifetime/controller/original clock checks precede actual horizon reads; financial head/reference, kind, no physical FULL, fixed deadline, retirement and strict postFULL conditions remain original.",
        "Original fixed estimator helper/class/constructor, copied view/policy methods and actual configured Clock/time-source callback lookup/operand metadata now checked before probe dispatch and after source await.",
        "Provider original constructor+single bind validates actual owner/controller and metered->market->ReadClient graph; original registered service and original begin issue the one local no-argument TimeProbe factory. Foreign/copied probe or service cannot nominate a supplier.",
        "Provider guard and defining roles capture their original primitives before runtime lookup. Actual client_get preserves original request/signed/admit/_send/interpret steps, with supplier guard after await before parsing/meter publication.",
        "Original supported service callback DI is captured at actual service construction; metadata snapshots are DATA and alone cannot register controller/provider/service/Work.",
        "Actual same-fixture controls preserve old assertions and add original quality/probe/invalidate noFULL Stale modes, copied/foreign/own-method/operand donors0, actual after-await donor guard, retirement and original current re-collection FULL. Runtime remains UNRUN."
    ],
    "session_leaf_under_author_disposition": {
        "actual_path": "candidate_clock_service calibrate1791 -> actual RetainedClockService._open_session paper_clock150 -> original _SessionLoan constructor158 -> returned send snapshot1793 -> ReadClient._send -> actual source response -> owned controller publication",
        "constructor_gap": "_SessionLoan class/ctor metadata absent from current _CLOCK_NAMESPACES and candidate producer census; global class identity alone is retained by _open_session callback snapshot. Donation to same original __init__.__code__ can execute before first-seen returned-session snapshot and substitute _original sender.",
        "after_await_gap": "read_time checks session snapshot only1009 before await; after client_get/callback await it checks guard/bound/service but not original session_snapshot before returning candidate timestamp.",
        "already_closed": "_BASE_OPEN_SESSION equals enrolled original _BinanceClockService._open_session; no extra finding for it.",
        "boundary": "Concrete actual Source/session producer consumed by NEW calibration authority, not arbitrary third-party internals. Existing native HTTP/Source lifetime remains required and is not an implicit exact constructor provenance proof.",
        "status": "PENDING_AUTHOR_EXACT_EXISTING_FENCE_DISPOSITION; no reviewer runtime executed"
    },
    "static": {"Ruff22": "PASS4 exact hashes reused", "Mypy9": "RED17_TEST_ONLY_IDENTITY_QUALIFIED; product3 typeclean; no PASS inferred", "Mypy9_receipt_sha256": sha(base / "MYPY9_RESULT.json"), "Mypy9_stdout_sha256": sha(base / "MYPY9.stdout.log")},
    "preparation_failures": ["Source inventory lookup included nonexistent src/trader/sys/service/native_paper.py; rg exited1 and named exact absent path. Corrected to actual paper_clock binding source. No empty inventory or product absence inferred."],
    "status": "SOURCE_REVIEW_FINISHED_EXCEPT_CONCRETE_SESSION_DISPOSITION; STATIC_TEST_DEBT_OPEN; RUNTIME_UNRUN"
}
path = review / "INDEPENDENT_OBSERVATIONS.json"
path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"report_sha256": sha(path), "exact4": observed, "runtime": "UNRUN", "mypy9": "RED17"}))
