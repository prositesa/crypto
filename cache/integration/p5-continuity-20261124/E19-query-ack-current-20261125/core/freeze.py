"""Freeze the exact CPC causal repair and separate immutable filled companion delta."""

import ast
import copy
import datetime
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO")
OUT = Path(__file__).resolve().parent
BASE = "03daab15d358931a7eb8a314e5e0e6aaa2547bab"
MAIN = ["tests/integration/execution/child_core.py", "tests/integration/execution/test_crash_kill.py"]
COMPANION = ["tests/integration/execution/filled_core.py", "tests/integration/execution/test_filled_kill.py"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def dump(node):
    return ast.dump(node, include_attributes=False)


def node(tree, name):
    found = [n for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(found) == 1, name
    return found[0]


def segment(text, item):
    return "".join(text.splitlines(keepends=True)[item.lineno - 1:item.end_lineno])


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


assert not git("status", "--porcelain")
head = git("rev-parse", "HEAD").decode().strip()
checks = json.loads((OUT / "static-02/results.json").read_text(encoding="utf-8"))
assert checks["mypy"] == 0 and checks["owned_fresh_cache_removed"]
for rel in MAIN + COMPANION:
    assert checks["files"][rel] == {"sha256": sha((OUT / "candidate" / rel).read_bytes()), "ast": 0, "ruff": 0, "format": 0}

rel = MAIN[0]
old = (OUT / "before" / rel).read_text(encoding="utf-8")
new = (OUT / "candidate" / rel).read_text(encoding="utf-8")
ot, nt = ast.parse(old), ast.parse(new)
held = []
for item in ot.body:
    if isinstance(item, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and item.name not in {"KillingOms", "build_engine"}:
        assert segment(old, item) == segment(new, node(nt, item.name)), item.name
        held.append(item.name)

old_oms, new_oms = node(ot, "KillingOms"), node(nt, "KillingOms")
for name in ("__init__", "acknowledge"):
    a = next(n for n in old_oms.body if isinstance(n, ast.FunctionDef) and n.name == name)
    b = next(n for n in new_oms.body if isinstance(n, ast.FunctionDef) and n.name == name)
    assert segment(old, a) == segment(new, b)
a = copy.deepcopy(next(n for n in old_oms.body if isinstance(n, ast.FunctionDef) and n.name == "outcome"))
b = next(n for n in new_oms.body if isinstance(n, ast.FunctionDef) and n.name == "outcome")
assert ast.unparse(a.body[-2]) == "if not never_sent:\n    self.hold.hit(CrashPoint.CPC)"
del a.body[-2]
assert isinstance(a.body[-2], ast.Assign) and ast.unparse(a.body[-2].targets[0]) == "result"
a.body[-1] = ast.Return(value=a.body[-2].value)
del a.body[-2]
assert dump(a) == dump(b)

a = copy.deepcopy(node(nt, "build_engine"))
a.body = [n for n in a.body if not (isinstance(n, ast.AnnAssign) and ast.unparse(n.target) == "writes") and not (isinstance(n, ast.If) and ast.unparse(n.test) == "hold.point is CrashPoint.CPC")]
call = a.body[-1].value
assert isinstance(call, ast.Call)
kw = next(k for k in call.keywords if k.arg == "writes")
assert ast.unparse(kw.value) == "writes"
kw.value = ast.Name(id="face", ctx=ast.Load())
assert dump(a) == dump(node(ot, "build_engine"))

observer = node(nt, "QueryAcknowledgedWrites")
submit = next(n for n in observer.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "submit_order")
assert ast.unparse(submit.body[0]) == "original = await self.face.submit_order(token, request, deadline_ns=deadline_ns)"
assert ast.unparse(submit.body[-1]) == "return original"
assert not any(isinstance(n, ast.Try) for n in ast.walk(submit))
assert len([n for n in ast.walk(submit) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and ast.unparse(n.func) == "self.face.submit_order"]) == 1
assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "VenueResult" for n in ast.walk(observer))

rel = MAIN[1]
old = (OUT / "before" / rel).read_text(encoding="utf-8")
new = (OUT / "candidate" / rel).read_text(encoding="utf-8")
ot, nt = ast.parse(old), ast.parse(new)
test_held = []
for item in ot.body:
    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name not in {"_assert_request_log", "run_real_case"}:
        assert segment(old, item) == segment(new, node(nt, item.name)), item.name
        test_held.append(item.name)
a = copy.deepcopy(node(nt, "run_real_case"))
for branch in [n for n in ast.walk(a) if isinstance(n, ast.If) and ast.unparse(n.test) == "point is CrashPoint.CPC"]:
    assert branch.orelse
    for parent in ast.walk(a):
        for _, values in ast.iter_fields(parent):
            if isinstance(values, list) and branch in values:
                i = values.index(branch)
                values[i:i+1] = branch.orelse
for call in [n for n in ast.walk(a) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_assert_request_log"]:
    assert ast.unparse(call.args[-1]) == "point"
    call.args.pop()
assert dump(a) == dump(node(ot, "run_real_case"))

write("DELTA-PROOF.json", {
    "baseline": BASE, "root_head": head, "held_child_core_top_level_definitions_byte_exact": held,
    "KillingOms_constructor_and_acknowledge_byte_exact": True,
    "KillingOms_outcome_only_removes_wrong_CPC_unknown_hook_and_folds_redundant_return_local": True,
    "build_engine_AST_exact_after_removing_only_CPC_observer_branch": True,
    "other_four_CP_writes_object_and_hooks_unchanged": True,
    "held_crash_test_functions_byte_exact": test_held,
    "run_real_case_AST_exact_after_removing_only_CPC_request_log_branch_and_helper_point_argument": True,
    "original_ACKED_money_whole_reservation_deadline_pidfd_inode_integrity_and_no_POST_assertions_retained": True,
    "observer_original_face_called_once_original_return_object_unchanged_no_exception_handler_no_result_constructor": True,
    "new_tests_or_diagnostics_added": 0,
    "product_edits_or_runtime": False,
})

for label, paths, folder in (("CP_C_QUERY_ACK", MAIN, "before"), ("FILLED_QUERY_ACK_COMPANION", COMPANION, "companion-before")):
    forward, inverse = [], []
    for rel in paths:
        before = (OUT / folder / rel).read_bytes()
        after = (OUT / "candidate" / rel).read_bytes()
        if folder == "before":
            assert before == git("show", BASE + ":" + rel) == (ROOT / rel).read_bytes()
        else:
            assert before == (ROOT / ".cache/p5-e19-filled-current-20261125/candidate" / rel).read_bytes()
        forward.append("".join(difflib.unified_diff(before.decode().splitlines(keepends=True), after.decode().splitlines(keepends=True), fromfile="a/"+rel, tofile="b/"+rel)))
        inverse.append("".join(difflib.unified_diff(after.decode().splitlines(keepends=True), before.decode().splitlines(keepends=True), fromfile="a/"+rel, tofile="b/"+rel)))
    (OUT / (label + ".patch")).write_text("".join(forward), encoding="utf-8", newline="")
    (OUT / (label + ".inverse.patch")).write_text("".join(inverse), encoding="utf-8", newline="")
    proof = OUT / ("inverse-proof-" + label)
    proof.mkdir(exist_ok=False)
    assert proof.resolve().parent == OUT.resolve()
    for rel in paths:
        p = proof / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes((OUT / folder / rel).read_bytes())
    for suffix, expected in ((".patch", "candidate"), (".inverse.patch", folder)):
        command = ["git", "apply", "--directory="+proof.relative_to(ROOT).as_posix(), str(OUT/(label+suffix))]
        for check in (True, False):
            done = subprocess.run([*command[:2], "--check", *command[2:]] if check else command, cwd=ROOT, capture_output=True)
            assert done.returncode == 0, done.stderr
        assert all((proof/rel).read_bytes() == (OUT/expected/rel).read_bytes() for rel in paths)

context = ["src/trader/adapters/binance/trade_face.py", "src/trader/adapters/binance/recon_reads.py",
    "src/trader/execution/engine.py", "src/trader/execution/oms.py", "src/trader_domain/exec_machine.py",
    "src/trader/sys/service/oms_publication.py", "tests/integration/execution/parent_loopback.py"]
contracts = []
for rel in context:
    data = git("show", BASE + ":" + rel)
    assert (ROOT/rel).read_bytes() == data
    p = OUT / "source-contracts" / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    contracts.append({"path": rel, "sha256": sha(data)})
assert (OUT/"candidate/tests/integration/execution/parent_loopback.py").read_bytes() == (ROOT/"tests/integration/execution/parent_loopback.py").read_bytes()
assert (OUT/"candidate/tests/integration/execution/parent_fills.py").read_bytes() == (ROOT/".cache/p5-e19-filled-current-20261125/candidate/tests/integration/execution/parent_fills.py").read_bytes()
write("CAUSE-AND-CONTRACTS.json", {
    "original_actual_head": BASE,
    "original_actual_receipt_archive_sha256": "d34b3bef64f6296df8f8587c98a6bd8d0dcb3b2cf7f0870a6d22e7eb2ed5b8a4",
    "original_actual_outcomes": "CP1/2a/3 PASS; CPC FAIL UNKNOWN != ACKED, original raw stdout retained",
    "cause": "Actual BinanceTradeFace.submit_order unconditionally returns VenueResult(classified write outcome, None). Engine therefore correctly publishes UNKNOWN; generic KillingOms.outcome incorrectly advertised this as CPC ACK commit.",
    "actual_source_restriction": "NativeOmsPublication has no acknowledge; actual OMS.acknowledge requires ACKED with zero effects. Once UNKNOWN is committed, QUERY NEW needs ADOPT/TWO_STABLE_READS and cannot be plain ACK.",
    "adopted_decision": "D-P5-REAL-CP-C-QUERY-ACK-20261125; hold original actual accepted/None return before Engine consumes it, actual same-deadline parent TLS QUERY->OMS FULL ACK->CPC kill",
    "no_result_replacement": True, "no_UNKNOWN_to_ACK_full_Recon_claim": True,
    "filled_companion": "same actual query ACK while original write result remains held; actual E6 emitted fill bytes/native OMS FULL/kill/reopen control; no manufactured RECORDED engine report",
    "contracts": contracts,
    "OPEN": ["Root actual CPC and filled runtime", "native read IMAGE/UID1010 capability", "full UNKNOWN Recon adoption", "Guard/checkpoint/stopCP4/4s/repair", "all remaining E19/H2 original obligations"],
})
write("SCOPE.json", {"tracked_main_delta_paths": MAIN, "new3_companion_delta_paths": COMPANION,
    "companion_original_manifest": "843a67644636ce612eb1a510a786f84b3f046e1f448e48b6c2941c2642796129",
    "parent_loopback_and_parent_fills_byte_held": True, "all_product_source_unchanged": True,
    "Ruff_AST_format": {"files": 4, "exit": 0}, "strict_Mypy": {"files": 5, "exit": 0, "fifth_file": "unchanged parent_fills required for new-module resolution"},
    "runtime": "UNRUN", "no_new_cases_framework_or_acceptance_credit": True,
    "instruction": "Apply main two-file patch to exact03; apply companion two-file patch after immutable new3 adoption, never whole-file overwrite of another source. Root official scope/runtime only."})

members = [p for p in OUT.rglob("*") if p.is_file() and not any(part.startswith("inverse-proof-") for part in p.relative_to(OUT).parts) and p.name not in {"MANIFEST.json", "DELIVERY.json", "CP-C-QUERY-ACK.zip"}]
write("MANIFEST.json", {"created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "baseline": BASE, "root_head": head, "paths": MAIN+COMPANION, "runtime": "UNRUN",
    "members": [{"path": p.relative_to(OUT).as_posix(), "sha256": sha(p.read_bytes()), "bytes": p.stat().st_size} for p in sorted(members)]})
members.append(OUT/"MANIFEST.json")
archive = OUT/"CP-C-QUERY-ACK.zip"
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
    for p in members:
        z.write(p, p.relative_to(OUT).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert len(z.namelist()) == len(set(z.namelist())) == len(members)
    assert all(z.read(p.relative_to(OUT).as_posix()) == p.read_bytes() for p in members)
assert not git("status", "--porcelain")
delivery = {"manifest_sha256": sha((OUT/"MANIFEST.json").read_bytes()), "archive_sha256": sha(archive.read_bytes()),
    "main_patch_sha256": sha((OUT/"CP_C_QUERY_ACK.patch").read_bytes()),
    "companion_patch_sha256": sha((OUT/"FILLED_QUERY_ACK_COMPANION.patch").read_bytes()),
    "archive_members": len(members), "CRC_all_member_bytes_and_inverse_verified": True,
    "AST_Ruff_format_strict_Mypy": "GREEN", "tracked_worktree_clean": True, "runtime": "UNRUN"}
write("DELIVERY.json", delivery)
print(json.dumps(delivery))
