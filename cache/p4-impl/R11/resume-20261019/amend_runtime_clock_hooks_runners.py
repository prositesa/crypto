"""Resolve two source-read proof gaps before the FIRST hook runtime invocation."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
names = ("check_runtime_clock_hooks_windows.py", "check_runtime_clock_hooks_linux.py",
         "runtime-clock-hooks-runner-scope.json", "prepare_runtime_clock_hooks_runners.py")
originals = {name: (HERE / name).read_bytes() for name in names}
assert sha(originals[names[0]]) == "cb3a643cd66349e7d3ef26102041aae0dddf39a9d72126ac7583e0d71127c5c0"
assert sha(originals[names[1]]) == "f5b78d86b253ebb90930ea55c1cff201e964786620932b12c94299f2ff07ddfc"
history = HERE / "runtime-clock-hooks-runner-history/first-before-aux-os-proof"
history.mkdir(parents=True)
for name, raw in originals.items():
    with (history / name).open("xb") as stream:
        stream.write(raw)
aux = {"tests.unit.binance_read.rig": "tests/unit/binance_read/rig.py",
       "tests.unit.binance_market.rest_support": "tests/unit/binance_market/rest_support.py",
       "tests.unit.marketdata.hubrig": "tests/unit/marketdata/hubrig.py",
       "tests.integration.marketdata.replay": "tests/integration/marketdata/replay.py",
       "tests.unit.marketdata.owned_clock_support": "tests/unit/marketdata/owned_clock_support.py"}
excluded = "tests/unit/ctl/test_real_wiring.py::test_the_key_check_never_reads_the_blob_of_the_private_key_on_the_windows_vault"
def replace_child(text, windows):
    tree = ast.parse(text)
    nodes = [n for n in ast.walk(tree) if isinstance(n, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == "child" for t in n.targets)]
    assert len(nodes) == 1
    node = nodes[0]
    child = ast.literal_eval(node.value)
    ast.parse(child)
    if windows:
        child = child.replace("tests=json.loads(sys.argv[4])", "tests=json.loads(sys.argv[4]);auxiliary=json.loads(sys.argv[5])")
        child = child.replace("'production':{},", "'production':{},'auxiliary':{},")
        needle = "        assert set(proof['test_modules'])==set(tests)"
        base = "root"
    else:
        child = child.replace("expected=json.loads(sys.argv[1]);", "auxiliary=json.loads(sys.argv[3]);expected=json.loads(sys.argv[1]);")
        child = child.replace("'production':{},", "'production':{},'auxiliary':{},")
        needle = "        assert set(proof['test_modules'])==test_modules"
        base = "Path('/repo')"
        child = child.replace("assert proof['deselected']==[]", "assert proof['deselected']==[" + repr(excluded) + "]")
        assert child.count("*tests],plugins") == 1
        child = child.replace("*tests],plugins", "'--deselect=" + excluded + "',*tests],plugins")
    assert child.count(needle) == 1
    block = """        for module_name,relative in auxiliary.items():
            module=sys.modules.get(module_name)
            assert module is not None, module_name
            origin=Path(module.__file__).resolve()
            assert origin==BASE/relative
            digest=hashlib.sha256(origin.read_bytes()).hexdigest();assert digest==expected[relative]
            proof['auxiliary'][module_name]={'path':str(origin),'sha256':digest}
""".replace("BASE", base)
    child = child.replace(needle, block + needle)
    ast.parse(child)
    lines = text.splitlines(keepends=True)
    lines[node.lineno - 1:node.end_lineno] = ["    child = " + repr(child) + "\n"]
    text = "".join(lines)
    # Definition after the existing production map, before any use in FILES/PINNED_FILES.
    tree = ast.parse(text)
    prod = next(n for n in tree.body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "PRODUCTION" for t in n.targets))
    lines = text.splitlines(keepends=True)
    lines[prod.end_lineno:prod.end_lineno] = ["AUXILIARY = " + repr(aux) + "\n"]
    text = "".join(lines)
    text = text.replace("tuple(PRODUCTION.values()) + ", "tuple(PRODUCTION.values()) + tuple(AUXILIARY.values()) + ")
    assert text.count("json.dumps(TESTS)]") == 1
    text = text.replace("json.dumps(TESTS)]", "json.dumps(TESTS), json.dumps(AUXILIARY)]")
    if not windows:
        text = text.replace('"pins_file_sha256":sha(pin_bytes),', '"expected_deselection":[' + repr(excluded) + '],"pins_file_sha256":sha(pin_bytes),')
    ast.parse(text)
    return text
outputs = {}
for name, windows in ((names[0], True), (names[1], False)):
    changed = replace_child(originals[name].decode(), windows)
    assert (HERE / name).read_bytes() == originals[name]
    (HERE / name).write_text(changed, encoding="utf-8", newline="\n")
    outputs[name] = {"sha256": sha((HERE / name).read_bytes()), "bytes": len((HERE / name).read_bytes())}
scope = json.loads(originals[names[2]])
scope.update(auxiliary=aux, linux_expected_deselection=[excluded], outputs=outputs)
assert (HERE / names[2]).read_bytes() == originals[names[2]]
(HERE / names[2]).write_text(json.dumps(scope, indent=2) + "\n", encoding="utf-8", newline="\n")
receipt = {"findings": ["Exact existing Windows-API-only node retained on Windows, explicitly deselected on Linux; no blanket allowed skips.", "Actual postcollection loaded origins and external hashes for all5 fixture helpers, no preimport/test-module masquerade."],
           "runtime_before_amendment": "NONE; source-read infrastructure fix before first invocation", "outputs": outputs,
           "preserved_originals": {name: sha(raw) for name, raw in originals.items()}}
with (HERE / "runtime-clock-hooks-runner-amendment.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(receipt, stream, indent=2)
    stream.write("\n")
print(json.dumps(outputs))
