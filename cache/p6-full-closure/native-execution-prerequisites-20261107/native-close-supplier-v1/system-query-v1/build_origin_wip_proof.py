import ast
import copy
import hashlib
import json
import pathlib
import subprocess

root = pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine")
q = pathlib.Path(__file__).resolve().parent / "per-record-origin-v2"
q.mkdir(exist_ok=True)
base = "921aa8321e531a7c571459b63fb4443464551c61"
files = [
    "src/trader/execution/engine.py", "src/trader/store/journal_db.py",
    "src/trader/store/repos/system_orders.py", "src/trader/sys/service/oms_runtime.py",
    "src/trader_domain/exec_journal.py",
]
proof = {"base": base, "grade": "SOURCE_WIP_NOT_NATIVE_OR_SOURCE_READY", "files": {}}
for f in files:
    before = subprocess.check_output(["git", "show", f"{base}:{f}"], cwd=root)
    after = (root / f).read_bytes()
    (q / (f.replace("/", "_") + ".before.py")).write_bytes(before)
    proof["files"][f] = hashlib.sha256(after).hexdigest()
    if f.endswith("exec_journal.py"):
        old, new = ast.parse(before), ast.parse(after)
        record = next(n for n in new.body if isinstance(n, ast.ClassDef) and n.name == "DispatchRecord")
        decorator = record.decorator_list[0]
        assert isinstance(decorator, ast.Call)
        added = [kw for kw in decorator.keywords if kw.arg == "weakref_slot"]
        assert len(added) == 1 and ast.literal_eval(added[0].value) is True
        decorator.keywords.remove(added[0])
        assert ast.dump(old) == ast.dump(new)
        proof["domain_whole_module_inverse"] = "EXACT after weakref_slot=True decorator only"
    if f.endswith("engine.py"):
        old, new = ast.parse(before), ast.parse(after)
        oc = next(n for n in old.body if isinstance(n, ast.ClassDef) and n.name == "ExecEngine")
        nc = next(n for n in new.body if isinstance(n, ast.ClassDef) and n.name == "ExecEngine")
        originals = {n.name:n for n in oc.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        current = {n.name:n for n in nc.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        changed = {name for name in originals if ast.dump(originals[name]) != ast.dump(current[name])}
        assert changed == {"__init__", "_submit_system"}, changed
        init = copy.deepcopy(current["__init__"])
        additions = [n for n in init.body if isinstance(n, ast.AnnAssign)
                     and isinstance(n.target, ast.Attribute) and n.target.attr == "_native_system_emitter"]
        assert len(additions) == 1
        init.body.remove(additions[0])
        assert ast.dump(init) == ast.dump(originals["__init__"])
        submit = copy.deepcopy(current["_submit_system"])
        class RemoveOrigin(ast.NodeTransformer):
            count = 0
            def visit_If(self, node):
                if ast.unparse(node.test) == "self._native_system_emitter is not None":
                    self.count += 1
                    return None
                return self.generic_visit(node)
        remove = RemoveOrigin()
        submit = remove.visit(submit)
        assert remove.count == 2
        assert ast.dump(submit) == ast.dump(originals["_submit_system"])
        proof["engine_old_methods_inverse"] = "EXACT after one ctor field + two additive origin guards/issuance blocks"
proof["native"] = "UNRUN; old11 metadata controls do NOT establish actual Engine provenance"
proof["debt"] = [
    "New genuine Engine TX1/TX2/O2/copy/foreign/cancel/late/GC controls still being authored",
    "Existing11 controls require explicit adaptation; direct DATA no longer mints V2 snapshots",
    "Current allsource imports/pregate/independent source review pending on V2",
    "MODEL6e nativeARM2PASS + groupfixture1FAIL +7UNRUN preserved; group/chain paired setup must be repaired",
    "Actual Source context/consumer/financial allFULL integration owned Recon, still OPEN",
]
(q / "SOURCE_WIP_PROOF.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
print(json.dumps(proof))
