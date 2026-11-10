import ast
import hashlib
import json
import subprocess
from pathlib import Path

BASE = "dae78d57207b5393c4c399166fd5562acdd37f2d"
INCOMING = "6b470cc30de3e3944e4d811463c15f6ab46b1eb7"
OLD = "0012bdc2f444af42ae5917443317fc89a83e271c"
out = Path(chr(92) * 2 + "?" + chr(92) + str(Path(__file__).parent))
q = out.parent
supplier = json.loads((q / "SERVICE_CONSUMER9_SOURCE_PACKET.json").read_text(encoding="utf-8"))
fix = json.loads((out / "FIX1.json").read_text(encoding="utf-8"))


def tree(ref):
    return {line.split("\t", 1)[1]: line.split()[2] for line in subprocess.check_output(
        ["git", "ls-tree", "-r", ref], text=True).splitlines()}


base, incoming = tree(BASE), tree(INCOMING)
current = {line.split("\t", 1)[1]: line.split()[1] for line in subprocess.check_output(
    ["git", "ls-files", "-s"], text=True).splitlines()}
allowed = set(fix["files"]) | {x["path"] for x in supplier["files"]}
result = {
    "status": "SOURCE_ONLY_ORDINARY_UNION_NO_PG_NO_NATIVE",
    "base": BASE, "incoming": INCOMING, "claim": "60029af61",
    "incoming_blobs": {}, "old_prefix315": [], "selectors": [],
    "debt": ["All36 consumer +5new Service cases UNRUN; genuine Funding RED remains",
             "E11Fundingseal/RootDomaincopy intentionally not merged",
             "Old receipts/source reviews do not prove current whole acceptance"],
    "prep_failures": ["UINPUT: blanket exact-base assertion correctly stopped at expected five supplier EOF additions",
                      "Read-only prefix loader MAX_PATH required extended path; no mutation",
                      "Explicit Funding path guessed in proof only; KeyError stopped before packet/commit; actual sys/service path used"],
}
for file in sorted(allowed):
    assert current.get(file) == incoming.get(file), file
    result["incoming_blobs"][file] = current[file]
differences = {f: [h, current.get(f)] for f, h in base.items()
               if f.startswith("src/") and f not in allowed and current.get(f) != h}
assert not differences, differences
assert not [f for f in current if f.startswith("src/") and f not in base and f not in allowed]
result["other_product_differences"] = differences
for item in supplier["prefixes"]:
    file, count = item["path"], item["old_nodes"]
    original = subprocess.check_output(["git", "show", OLD + ":" + file]).decode("utf-8-sig").replace("\r\n", "\n")
    actual = Path(file).read_text(encoding="utf-8").replace("\r\n", "\n")
    before, after = ast.parse(original).body, ast.parse(actual).body
    assert all(ast.dump(a, include_attributes=False) == ast.dump(b, include_attributes=False)
               for a, b in zip(before[:count], after[:count], strict=True)), file
    prefix = "".join(original.splitlines(keepends=True)[:before[count - 1].end_lineno])
    assert actual.startswith(prefix), file
    result["old_prefix315"].append({"path": file, "old_nodes": count, "prefix_exact": True,
                                    "retained_original_sha256": item["old_sha256"]})
file = "src/trader/marketdata/__init__.py"
original = subprocess.check_output(["git", "show", OLD + ":" + file]).decode("utf-8-sig").replace("\r\n", "\n")
assert Path(file).read_text(encoding="utf-8").replace("\r\n", "\n").startswith(original)
result["old_prefix315"].append({"path": file, "old_nodes": len(ast.parse(original).body), "prefix_exact": True})
assert sum(x["old_nodes"] for x in result["old_prefix315"]) == 315
for file, target in [
    ("tests/unit/service/test_default_paper_bootstrap.py", None),
    ("tests/unit/service/test_native_paper_service.py", "test_closed_service_consumer_origin_refuses_before_constructor_and_restores_real_owner"),
]:
    module = ast.parse(Path(file).read_text(encoding="utf-8"))
    for node in ast.walk(module):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
            names = ast.literal_eval(node.args[0])
            names = names.split(",") if isinstance(names, str) else names
            assert "request" not in [n.strip() for n in names]
    for node in module.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_") and (target is None or target == node.name):
            count = 1
            for deco in node.decorator_list:
                if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == "parametrize":
                    assert isinstance(deco.args[1], (ast.List, ast.Tuple))
                    count *= len(deco.args[1].elts)
            result["selectors"].append({"selector": file + "::" + node.name, "cases": count})
assert sum(x["cases"] for x in result["selectors"]) == 41
assert sum(x["cases"] for x in result["selectors"] if "test_default_paper_bootstrap.py" in x["selector"]) == 36
held = [f for f in current if f in base and (f.startswith("src/trader/config/") or f in {
    "src/trader/sys/service/paper_funding.py", "src/trader/sys/service/runtime_inputs.py",
    "tests/unit/config/test_static_rules.py", "tests/architecture/test_exec_static.py"})]
assert all(current[f] == base[f] for f in held)
result["explicit_held"] = {f: current[f] for f in held}
result["files_sha256"] = {f: hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in sorted(allowed)}
result["tracked_files"] = len(current)
result["stage_tree"] = subprocess.check_output(["git", "write-tree"], text=True).strip()
result["worktree"] = str(Path.cwd())
result["sync"] = "Normal48545 LOCK_HELD; no override; ordinary claim push held"
result["retained_proofs"] = {
    "FIX1": "415a7ee77af86c651d0d72e44a57b7993af4751b81a11b37bfb748fb1d4e51c7",
    "review": "a889727905f13fc84b24e7983fb8b2b543944c5be98f41dbfaf204f7dcaeaab4",
    "supplier": "c0d974ee004d2457489b3ba88653e517978c56633031755314a3ba12f9ac9827",
    "stages": "4f592af49dad9db5c09215158fb361e84ef4f1e69af036365b47d5083b1f45cc",
}
file = out / "UNION.json"
file.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(file)
print(hashlib.sha256(file.read_bytes()).hexdigest())
print("prefix315 held; incoming12 blobs exact; cfg/H3/Funding held; scope41 literal checked; no PG/native")
