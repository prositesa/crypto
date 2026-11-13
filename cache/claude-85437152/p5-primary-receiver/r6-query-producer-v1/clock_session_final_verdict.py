"""Freeze only the reviewed final session repair disposition; no product execution."""
from pathlib import Path
import ast
import dis
import hashlib
import json
from types import CodeType

base = Path("//?/C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1")
review = base / "independent-final-session-delta"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pin_path = base / "FINAL5_SOURCE_PIN.json"
assert sha(pin_path) == "028ba59c67d96081ac4aaa59a8c7dbe5a13c625d775c751733fb8a2ed47161ad"
pin = json.loads(pin_path.read_text(encoding="utf-8"))
observed = {}
for row in pin["files"]:
    candidate, delivery = base / row["candidate"], base / row["delivery"]
    assert sha(candidate) == sha(delivery) == row["sha256"]
    raw = delivery.read_bytes()
    (review / ("FINAL_" + row["candidate"])).write_bytes(raw)
    observed[row["logical"]] = sha(delivery)
for name, expected in pin["source_and_control_proofs"].items():
    assert sha(base / name) == expected
assert sha(base / pin["patch"]) == pin["patch_sha256"]
mypy_path = base / "MYPY15_RESULT.json"
mypy = json.loads(mypy_path.read_text(encoding="utf-8"))
assert mypy["exit"] == 0 and mypy["identity_qualified"]
source = (review / "FINAL_candidate_paper_clock.py").read_text(encoding="utf-8")
tree = ast.parse(source)
compiled = compile(tree, "src/trader/sys/service/paper_clock.py", "exec")
factory = next(c for c in compiled.co_consts if type(c) is CodeType and c.co_name == "_complete_session_loan_originals")
guard = next(c for c in factory.co_consts if type(c) is CodeType and c.co_name == "require")
pending = [guard]
zero_globals = []
while pending:
    code = pending.pop()
    loads = [i.argval for i in dis.get_instructions(code) if i.opname in ("LOAD_GLOBAL", "LOAD_NAME")]
    assert not loads
    zero_globals.append(code.co_qualname)
    pending.extend(c for c in code.co_consts if type(c) is CodeType)
report = {
    "reviewer": "/root/recovery_source independent from all5 actual authors",
    "status": "CLOSED1_OPEN0_BOUNDED_SESSION_SOURCE_CONTROL_REVIEW_RUNTIME_UNRUN",
    "exact_final5": observed,
    "source_pin_sha256": sha(pin_path), "delivery": "delivery-r3", "patch_sha256": pin["patch_sha256"],
    "prior_batch_reuse": {
        "full_batch": "0bd4ac135c953d828839c612b1f43b3835d89625347af63d200b9f812b0b4ea3",
        "defining_source_anchor": "28cf3c65ee214e70cdea4ffd3dbad0eafec61e31e04c86fd729de1df8220b76a",
        "original_inputs": "255048e773cadf6f6d04cf70c50a42d5ec0ad3f2480a03745ec29b3f58e605b3",
        "source_and_control_proofs": pin["source_and_control_proofs"]
    },
    "finding": {
        "id": "CLK-IR01-FINAL-SESSION", "disposition": "CLOSED_SOURCE_ONLY",
        "original_constructor": "Defining Source EOF records SessionLoan ctor/send/aclose code/globals/defaults/closures/direct operands and exact class/layout/MRO/bases before existing canonical declarations. First-seen callback metadata alone grants no original constructor authority.",
        "source_internal_after_await": "Original send/aclose retain actual preawait bundle/original/storage/lock/ContextVar/Task. Successful postawait raw self/storage/link checks precede new dynamic metadata getters or closed witness. Same actual process/close errors are retained through captured original state. Two bodies changed intentionally; projected original algorithms, not false whole-body AST equality, are proved.",
        "session_callbacks_and_links": "Private active calibration retains original outer/inner send and close metadata plus exact wrapper _bundle/_original and actual inner _transport/_holder links. Reads check before/after actual await. No public enrollment/checked bool/token/frame authority added.",
        "read_error_latch": "Actual InvalidCommit is captured directly as custody_error=error. Exact primary bare raise is preserved; same original active-row read_failure/refusal latches prevent TimeProbe warmup catch from continuing a publication. Previous wrong RuntimeError catch is preserved as historical finding and repaired by exact class read and six wiring hunks.",
        "physical_close": "Retained original bound close is captured only after original metadata checks. Separate close-only currentness permits cleanup after send admission refusal and avoids donated cleanup getter. Missing/changed close remains uncalled and actual Source _closed false/loan debt is retained; no fake physical retirement or rollback fact.",
        "controls": "Same genuine probe fixture adds defining ctor Code donor0; actual postreturn send/link donor0; original read-error identity+latch+actual physical close; actual INNER send-return bundle donor0 before Source internal getter. Monitor resources retire and healthy original final refresh/recollection remains. Controls are runtime UNRUN.",
        "original_limits": "Same financial/head/reference and noFULL DECISION-only Stale predicates, fixed horizons, strict write/postFULL/copy/foreign/retirement restrictions remain as earlier batch source-reviewed; source4 original math input proofs reused.",
        "dependency_limit": "Existing native HTTP and Source/session construction/lifetime custody remains required; no recursive arbitrary third-party sandbox or general hostile object graph claim."
    },
    "independent_final_guard_compile_disassembly": {"execution": False, "zero_LOAD_GLOBAL_or_NAME": zero_globals},
    "review_preparation_failure": "First finalization helper used JSON false instead of Python False and exited NameError before verdict write. Corrected helper only; final5/candidate/check bytes unchanged; error preserved via tool chunk ad476b and this receipt.",
    "static": {
        "Ruff": "Exact final static receipts linked by final pin; PASS",
        "Mypy15": "Actual PASS5 exit0 identity-qualified before/after full frozen context",
        "Mypy15_sha256": sha(mypy_path),
        "historical_failures": "Mypy9RED17, Mypy11RED1, Mypy12RED2, Mypy13RED1 and fragment complexity/proof preparation failures retained. Mypy14 PASS was prior49 identity only, not substituted for final15."
    },
    "runtime": "UNRUN; reviewer performed no product imports/tests/native/SSH/Docker/Git/role operations/source edits",
    "acceptance": "Bounded source/control review closed. Physical integration, actual failed/new/genuine controls and authoritative gates remain Root-owned; no whole-phase readiness/closure or E2/protection completion inferred.",
    "next": "Root may integrate exact final5 delivery-r3 after identity checks and run actual affected acceptance. Reviewer resumes previously claimed cache-only E2 Store4 against physical paper245c, preserving paused WIP."
}
path = review / "INDEPENDENT_FINAL_REVIEW.json"
path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(path), "sha256": sha(path), "status": report["status"], "mypy15": report["static"]["Mypy15_sha256"]}))
