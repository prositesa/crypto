"""Nonauthor immutable-source audit; no subject imports or execution."""
import ast
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
Q = Path(__file__).resolve().parent
BEFORE = "019ac227b41fe175393f8f98742cf117c83bb11f"
AFTER = "0d486cd480742285be2d732f068f9b42d6b8a7cf"
PATHS = ("src/trader/execution/engine.py", "src/trader/sys/service/oms_runtime.py",
         "src/trader/sys/service/order_records.py", "tests/unit/service/test_system_startup_recovery.py")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source(ref, path):
    return subprocess.run(["git", "show", f"{ref}:{path}"], cwd=ROOT, check=True, capture_output=True).stdout


def dump(node):
    return ast.dump(node, include_attributes=False)


def named_functions(tree):
    out = {}

    def walk(items, prefix=""):
        for node in items:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + node.name
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    out[name] = node
                walk(node.body, name + ".")
            else:
                walk(list(ast.iter_child_nodes(node)), prefix)
    walk(tree.body)
    return out


def self_target(node, names):
    return isinstance(node, ast.Assign) and any(isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self" and t.attr in names for t in node.targets)


def contains(node, text):
    return any(isinstance(n, ast.Constant) and isinstance(n.value, str) and text in n.value for n in ast.walk(node))


def calls_none(node):
    return dump(node) == dump(ast.parse("calls is None", mode="eval").body)


class LoopInverse(ast.NodeTransformer):
    def __init__(self, original):
        self.original_for = next(n for n in original.body if isinstance(n, ast.For))

    def visit_IfExp(self, node):
        if calls_none(node.test):
            return self.visit(node.body)
        return self.generic_visit(node)

    def visit_If(self, node):
        if contains(node, "EXEC_NATIVE_SYSTEM_PORT_CHANGED"):
            return None
        if calls_none(node.test):
            return [self.visit(n) for n in node.body]
        return self.generic_visit(node)

    def visit_Assign(self, node):
        if any(isinstance(t, ast.Tuple) and any(isinstance(e, ast.Name) and e.id == "system_recovery" for e in t.elts) for t in node.targets):
            return None
        if any(isinstance(t, ast.Name) and t.id == "keys" for t in node.targets):
            return None
        return self.generic_visit(node)

    def visit_For(self, node):
        if isinstance(node.iter, ast.Name) and node.iter.id == "keys":
            node.iter = deepcopy(self.original_for.iter)
        return self.generic_visit(node)


data = {}
trees = {}
functions = {}
for path in PATHS:
    for ref in (BEFORE, AFTER):
        raw = source(ref, path)
        trees[ref, path] = ast.parse(raw.decode("utf-8"))
        functions[ref, path] = named_functions(trees[ref, path])
        data.setdefault(path, {})[ref] = sha(raw)

author = json.loads((Q / "SOURCE_PROOF.json").read_text(encoding="utf-8"))
assert sha((Q / "SOURCE_PROOF.json").read_bytes()) == "91b2a6b4e13b4ba5b2a4949f2845d9e666a0dfaf49d20212c8f6639b08e015a6"
for path in PATHS:
    assert data[path][BEFORE] == author["product_and_test_files"][path]["before_sha256"]
    assert data[path][AFTER] == author["product_and_test_files"][path]["after_sha256"]

comparisons = {}
for path in PATHS:
    old, new = functions[BEFORE, path], functions[AFTER, path]
    missing = set(old) - set(new)
    changed = sorted(name for name in old.keys() & new.keys() if dump(old[name]) != dump(new[name]))
    comparisons[path] = {"old_function_nodes_including_nested_helpers": len(old), "missing": sorted(missing), "changed": changed,
                         "exact": sorted(name for name in old.keys() & new.keys() if dump(old[name]) == dump(new[name]))}
    assert not missing
    if path in PATHS[2:]:
        assert not changed, changed

engine = PATHS[0]
old, new = functions[BEFORE, engine], functions[AFTER, engine]
assert comparisons[engine]["changed"] == ["ExecEngine.__init__", "ExecEngine._resume_system", "ExecEngine.bind_async_settlement"]
inverse = LoopInverse(old["ExecEngine._resume_system"]).visit(deepcopy(new["ExecEngine._resume_system"]))
assert dump(inverse) == dump(old["ExecEngine._resume_system"])
ctor = deepcopy(new["ExecEngine.__init__"])
ctor.body = [n for n in ctor.body if not self_target(n, {"_system_recovery", "_system_recovery_calls"}) and not (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Attribute) and n.target.attr in {"_system_recovery", "_system_recovery_calls"})]
assert dump(ctor) == dump(old["ExecEngine.__init__"])
bind = deepcopy(new["ExecEngine.bind_async_settlement"])
bind.args.kwonlyargs = []
bind.args.kw_defaults = []
bind.body = [n for n in bind.body if not self_target(n, {"_system_recovery", "_system_recovery_calls"})]
assert dump(bind) == dump(old["ExecEngine.bind_async_settlement"])

oms = PATHS[1]
old, new = functions[BEFORE, oms], functions[AFTER, oms]
expected = {"AsyncOmsRuntime.__init__", "AsyncOmsRuntime._order", "AsyncOmsRuntime._ports", "AsyncOmsRuntime._reap", "AsyncOmsRuntime.bind_engine", "AsyncOmsRuntime.check_available", "AsyncOmsRuntime.enter_system", "AsyncOmsRuntime.leave"}
assert set(comparisons[oms]["changed"]) == expected
inverses = {}
for name in expected:
    current = deepcopy(new[name])
    if name.endswith(".__init__"):
        body = []
        for n in current.body:
            if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Attribute) and n.target.attr in {"_system_call", "_system_origins", "_system_unobserved"}:
                continue
            if self_target(n, {"_reads"}):
                n = deepcopy(next(n for n in old[name].body if self_target(n, {"_reads"})))
            body.append(n)
        current.body = body
    elif name.endswith("._order"):
        class RemoveResultGuard(ast.NodeTransformer):
            def visit_If(self, node):
                if contains(node, "ASYNC_OMS_PRIMARY_READ_RESULT_CHANGED"):
                    return None
                return self.generic_visit(node)
        current = RemoveResultGuard().visit(current)
    elif name.endswith("._ports"):
        value = next(n.value for n in current.body if isinstance(n, ast.Return))
        assert isinstance(value, ast.Tuple)
        assert [n.attr for n in value.elts[-4:]] == ["_settlement", "_system", "_system_recovery", "_system_recovery_calls"]
        value.elts = value.elts[:-4]
    elif name.endswith("._reap"):
        class RemoveSystemRetirement(ast.NodeTransformer):
            def visit_Assign(self, node):
                return None if self_target(node, {"_system_call"}) else self.generic_visit(node)
            def visit_Expr(self, node):
                if isinstance(node.value, ast.Call) and dump(node.value.func) == dump(ast.parse("self._system_origins.clear", mode="eval").body):
                    return None
                return self.generic_visit(node)
        current = RemoveSystemRetirement().visit(current)
    elif name.endswith(".bind_engine"):
        class RestoreLegacyBind(ast.NodeTransformer):
            def visit_If(self, node):
                if contains(node, "ASYNC_OMS_NATIVE_SYSTEM_LEDGER_REQUIRED"):
                    return node.orelse
                return self.generic_visit(node)
        current = RestoreLegacyBind().visit(current)
    elif name.endswith(".check_available"):
        class RemoveDebt(ast.NodeTransformer):
            def visit_BoolOp(self, node):
                node.values = [n for n in node.values if dump(n) != dump(ast.parse("self._system_unobserved", mode="eval").body)]
                return self.generic_visit(node)
        current = RemoveDebt().visit(current)
    elif name.endswith(".enter_system"):
        current.body = [n for n in current.body if not isinstance(n, ast.If)]
    elif name.endswith(".leave"):
        for n in current.body:
            if isinstance(n, ast.If) and any(isinstance(t, ast.Name) and t.id == "depth" for t in ast.walk(n.test)):
                n.body = n.body[:2]
    inverses[name] = dump(current) == dump(old[name])
    assert inverses[name], name

unchanged = {}
for path in ("src/trader/store/journal_db.py", "src/trader/sys/service/retained_job.py", "src/trader/execution/system.py", "src/trader/store/repos/order_machine.py", "src/trader/adapters/base/gate_face.py", "src/trader/risk/durable_repository.py", "src/trader/store/repos/risk_publication.py"):
    before, after = source(BEFORE, path), source(AFTER, path)
    assert before == after, path
    unchanged[path] = sha(after)

test_tree = trees[AFTER, PATHS[3]]
tests = [n for n in test_tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
for node in ast.walk(test_tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize" and node.args and isinstance(node.args[0], ast.Constant):
        assert "request" not in str(node.args[0].value).split(",")
assert len(tests) == 6  # one original +five new functions, last one has cancel/timeout arms
assert len(functions[BEFORE, PATHS[3]]) == 12
assert sum(isinstance(n, ast.Await) for n in ast.walk(functions[AFTER, engine]["ExecEngine._resume_system"])) == 4

source_proof = {"kind": "INDEPENDENT_IMMUTABLE_SOURCE_AST_QUALIFICATION_ONLY", "before": BEFORE, "after": AFTER,
                "files": data, "whole_original_system_loop_inverse_exact": True,
                "engine_constructor_and_bind_inverses_exact": True, "runtime_eight_precise_inverses_exact": inverses,
                "function_comparisons": comparisons, "unchanged_original_callees": unchanged,
                "native_await_sites": 4, "literal_test_functions": [n.name for n in tests], "literal_cases": 7,
                "reserved_parametrize_request": False, "subject_execution_or_import": False}
source_proof["current_function_anchors"] = {
    path: {name: {"line": n.lineno, "end_line": n.end_lineno, "ast_sha256": sha(dump(n).encode("utf-8"))}
           for name, n in functions[AFTER, path].items()}
    for path in PATHS
}
proof_path = Q / "INDEPENDENT_SYSTEM_ASYNC_AST_E11.json"
proof_path.write_bytes((json.dumps(source_proof, indent=2) + "\n").encode("utf-8"))

receipt = Path(author["measured_original_before"]["receipt"])
raw_log = Path(author["measured_original_before"]["raw"])
assert sha(receipt.read_bytes()) == author["measured_original_before"]["receipt_sha256"]
assert sha(raw_log.read_bytes()) == author["measured_original_before"]["raw_sha256"]
assert "Core SYSTEM recovery waited on held Writer" in raw_log.read_text(encoding="utf-8")

scopes = {}
for path, expected_sha in author["effective_canonical_inputs"].items():
    actual = sha((ROOT / path).read_bytes())
    assert actual == expected_sha, (path, actual)
    scopes[path] = actual

report = {
    "status": "CLOSED0_SOURCE_ONLY", "created_utc": datetime.now(timezone.utc).isoformat(),
    "reviewer": "/root/e11_takeover / win-naji", "nonauthor": True,
    "immutable_source_head": AFTER, "historical_measured_cause_source": BEFORE,
    "author_source_proof_sha256": sha((Q / "SOURCE_PROOF.json").read_bytes()),
    "independent_ast_proof_sha256": sha(proof_path.read_bytes()),
    "scope": "ONE integrated actual3product+wholeexistingtest native SYSTEM producer batch; no source edits/native/generic framework.",
    "current_effective_inputs": scopes,
    "findings": [],
    "qualified_conclusions": [
        {"boundary": "Original recovery algorithm", "evidence": "Independent full-method inverse restores original019 _resume_system exactly after removing only bound-port consistency metadata and replacing four primitive selections. Original purpose filter, record/key check, own-scope filter, same instrument lock, CREATED/O2, SENT/UNKNOWN and report constructors remain original. Public wrapper/AsyncSettlement/Memory and SystemLedger(None) legacy behavior unchanged."},
        {"boundary": "Actual native admission", "evidence": "Only concrete NativeOrderRecords plus non-None SAME native journal/SystemLedger gets the explicit4 port. Bound methods are captured once; current _ports19 identity prefix/suffix, fixed original method maps and sealed _engine_actors reject substituted port/class methods. Core actor capture requires actual current _users Task/engine and original records guard; no singleton task_engine fallback supplies SYSTEM authority."},
        {"boundary": "Metadata Core versus physical worker", "evidence": "Actual records/GateData checks are short owner/actor/token/Clock/face metadata; actual OmsRuntime._check/CoreWriter observation/NativeFinancialStore native verify and all four captured original DbJournal primitives execute inside SAME _reads RetainedJob/ThreadPoolExecutor. No new pool, copied reducer, actor loop, generic donated callback or async-run worker."},
        {"boundary": "Original record custody and foreign rows", "evidence": "A bounded origin per actual registered actor retains the precise original RECORD object, issuing Task, native journal and own scope. STATE/NEVER_SENT reject copied or foreign records before I/O. Foreign genuine records still flow to original owns_recovery filter. Native DbJournal state transitions still refuse SENT-to-NOT_SENT and preserve original FULL/CAS/order/report semantics."},
        {"boundary": "Physical result and cancellation", "evidence": "Closed operation/call/result wrapper is minted only after original synchronous journal method returns; observer verifies exact wrapper identity against call.result and operation. Typed result(None) is real missing DATA or completed O2 only. Collect None/timeout/cancel records unknown debt and no ACK. Shared retained worker/pool, actual user Task and original call/borrowed owners remain held until physical reaping; debt survives callback/pool retirement and refuses available/localidle. enter_system preserves original reduction access without financial-busy gate."},
        {"boundary": "Original/native controls", "evidence": "All12 original nested causal/fixture function nodes and all15 original records methods are AST exact. Current actual SystemClock/two real sealed actors/original20k rows+128batch setup/original2s watch/foreign SENT+CREATED/financial/cleanup body is exact. Read all new six actual variants: genuine empty positive; outside-user refusal; classswap after actual enter; copied/foreign record and typed missing DATA; lost observation after real O2; held Writer cancel+timeout and physical cleanup/no ACK. Upstream DATA/body existence is not a native pass."},
    ],
    "source_locations": {
        "engine": "src/trader/execution/engine.py:308-330,603-625,1138-1193",
        "runtime": "src/trader/sys/service/oms_runtime.py:180-218,375-382,479-507,531-616,658-888,1059-1109,1186-1221",
        "records": "src/trader/sys/service/order_records.py:400-450 plus original _check/check_engine/owns_recovery/end_recovery",
        "tests": "tests/unit/service/test_system_startup_recovery.py:86-391 original;395-711 new controls",
    },
    "limits_and_next": [
        "CLOSED0 applies only to this exact integrated source review; it is not native-after acceptance or full phase closure.",
        "All7 after cases remain UNRUN. Root dispatches exact original causal +six meaningful cases, affected original native owners/legacy tests and required H1-H5/current full/nativeARM scope after qualified clean prep.",
        "Author PG29974 text159 GREEN but whole identity UNQUALIFIED because reviewer claim docs moved featureHEAD0d->ad51. Immutable product4 files match0d exactly; Root owns narrow doc-equivalence/input qualification and authoritative gate verdict. No false GREEN or featureHEAD rewrite.",
        "Actual SYSTEM scheduling before first Source.start/VenueStart/write, all-actor recovery completion receipt/census/default factory/RootReady and consumers remain separate OPEN integration; this primitive producer does not grant startup readiness.",
        "Original019 receipt/log hash reused (actual targetRED after setup+baseline). Historical cbeb setupRED remains separate. No rerun/import/native/Docker/source mutation in review.",
        "Root writes canonical HANDOFF result/phase evidence and syncs; reviewer does not mutate frozen featureHEAD further. Existing Source156/QUERY/STREAM/PAPER/whole5/6 release debts remain OPEN.",
    ],
}
target = Q / "INDEPENDENT_SYSTEM_ASYNC_REVIEW_E11.json"
target.write_bytes((json.dumps(report, indent=2) + "\n").encode("utf-8"))
print("REVIEW", sha(target.read_bytes()))
print("AST", sha(proof_path.read_bytes()))
print("OLD_TEST_NESTED", comparisons[PATHS[3]]["old_function_nodes_including_nested_helpers"], "RECORDS", len(comparisons[PATHS[2]]["exact"]))
print("CLOSED0_SOURCE_ONLY; native7UNRUN; no feature HEAD mutation")
