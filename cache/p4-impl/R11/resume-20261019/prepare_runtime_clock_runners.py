"""Prepare a new finite run from reviewed owned-clock wrappers; executes no product."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def replace(text, old, new, count=1):
    assert text.count(old) == count, (old[:100], text.count(old), count)
    return text.replace(old, new)
api = json.loads((HERE / "runtime-clock-bootstrap-api-v2.json").read_bytes())
assert sha((HERE / "runtime-clock-bootstrap-api-v2.json").read_bytes()) == "b3ffb7a18c1e54f143594a7d442ee69937f5b4cd54872bac6b026d5eecf9dfa0"
production = {
    "trader_domain.clock_service": "src/trader_domain/clock_service.py",
    "trader.admin.ctl.clock_service": "src/trader/admin/ctl/clock_service.py",
}
for name in api["source_pins"]:
    if name.startswith("src/") and not name.startswith("src/trader/admin/ctl/"):
        assert name.endswith(".py")
        production[name.removeprefix("src/").removesuffix(".py").replace("/", ".")] = name
assert len(production) == 15
test = "tests/unit/ctl/test_clock_service.py"
architecture = (
    "tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module",
    "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
    "tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src",
    "tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract",
    "tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree",
)
old_production = {'trader.risk.clock_source': 'src/trader/risk/clock_source.py', 'trader.risk.memory_store': 'src/trader/risk/memory_store.py'}
old_modules = ('tests/unit/risk/test_owned_clock_source.py', 'tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_cash_memory.py', 'tests/unit/risk/test_memory_publication_capture.py')
old_debt = 'tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection'
files = {}

win_path = HERE / "check_owned_clock_windows.py"
assert sha(win_path.read_bytes()) == "662e94789da19890db19d484f65bff6c188b0e2ae1a7d55cd694d5899f2fc618"
win = win_path.read_text(encoding="utf-8")
win = replace(win, '"""One isolated Windows run of internal owned-clock and affected repository tests."""', '"""One isolated Windows run of the additive native clock-bundle tests."""')
win = replace(win, "PRODUCTION = " + repr(old_production), "PRODUCTION = " + repr(production))
win = replace(win, "TESTS = " + repr(old_modules), "TESTS = " + repr((test,)))
win = win.replace("owned-clock-windows", "runtime-clock-windows")
win = replace(win, repr([old_debt]), "[]", 2)
win = replace(win, "                     '--deselect=" + old_debt + "',*tests]", "                     *tests]")
win = replace(win, "receipt[\"expected_deselection\"] = " + repr(old_debt), 'receipt["expected_deselection"] = None')
win = replace(win, "Internal owned clock root/controller;2actual production origins+4test modules, exact1known Proactor infra deselection recorded, no phase acceptance", "Additive native clock-bundle prerequisite;15actual production origins+one NEW test module, no deselection or full runtime hook/ENTRY acceptance")
assert old_debt not in win and "--deselect=" not in win
files["check_runtime_clock_windows.py"] = win

linux_path = HERE / "check_owned_clock_linux.py"
assert sha(linux_path.read_bytes()) == "769a668792bcb6b5ab78207fe5b95bfd8b6c637d2df0a8ce8fef97e55608d152"
linux = linux_path.read_text(encoding="utf-8")
linux = replace(linux, "PRODUCTION = " + repr(old_production), "PRODUCTION = " + repr(production))
linux = replace(linux, "TEST_MODULES = " + repr(old_modules + ("tests/architecture/test_tripwires.py",)), "TEST_MODULES = " + repr((test, "tests/architecture/test_tripwires.py", "tests/architecture/test_import_contracts.py")))
linux = replace(linux, "TESTS = " + repr(old_modules + architecture[:3]), "TESTS = " + repr((test,) + architecture))
linux = replace(linux, "NEW_FILES = frozenset({'src/trader/risk/clock_source.py', 'tests/unit/risk/test_owned_clock_source.py'})", "NEW_FILES = frozenset(" + repr({"src/trader_domain/clock_service.py", "src/trader/admin/ctl/clock_service.py", test}) + ")")
linux = replace(linux, "for name,path in " + repr(list(old_production.items())) + ":", "for name,path in " + repr(list(production.items())) + ":")
linux = linux.replace("owned-clock", "runtime-clock").replace("919", "921").replace("921canonical", "924canonical")
linux = replace(linux, "if len(result) != 921:", "if len(result) != 924:")
linux = linux.replace("two-source/five-test-module", "15-production/three-test-module").replace("exact2source+5test-module", "exact15production+3test-module").replace("exactly2source+5test-module", "exactly15production+3test-module")
linux = linux.replace("internal owned clock root/controller", "additive native clock-bundle prerequisite")
linux = replace(linux, "owned clock and constructor-affected memory55/cash23/capture18 plus three architecture controls;921inputs", "NEW clock-bundle module plus five architecture controls;924inputs")
files["check_runtime_clock_linux.py"] = linux

reader_path = HERE / "read_owned_clock_proofs.py"
assert sha(reader_path.read_bytes()) == "635ac9c9d4ca24c1794575f1344700644130258630c65364e27a4e65a35855fe"
reader = reader_path.read_text(encoding="utf-8")
reader = replace(reader, "PRODUCTION = " + repr(old_production), "PRODUCTION = " + repr(production))
reader = reader.replace("owned-clock", "runtime-clock").replace("921", "924")
reader = replace(reader, "assert len(expected) == 7", "assert len(expected) == 18")
old_set = "{'tests/unit/risk/test_cash_memory.py', 'tests/unit/risk/test_owned_clock_source.py', 'tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_memory_publication_capture.py'}"
reader = replace(reader, old_set, repr({test}), 3)
reader = replace(reader, '        "tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src",\n    }', '        "tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src",\n        "tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract",\n        "tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree",\n    }')
start = reader.index("    debt = ")
end = reader.index("    container = ", start)
reader = reader[:start] + '''    assert wp["deselected"] == wc["deselected"] == lp["deselected"] == []
    assert wr["expected_deselection"] is None
    assert li == wi | architecture and wi.isdisjoint(architecture)
''' + reader[end:]
reader = reader.replace("internal owned clock focused", "additive native clock-bundle focused")
reader = reader.replace("Actual internal owned clock root and bound controller; no complete runtime source closure, ENTRY or full R11 acceptance", "Actual additive native clock-bundle producer/read-facade prerequisite; old runtime hooks unchanged, no ENTRY/full R11 acceptance")
reader = reader.replace('"all7_actual_origins_exact": True', '"all18_actual_origins_exact": True')
reader = reader.replace('"all6_actual_origins_and_pins_exact": True', '"all16_actual_origins_and_pins_exact": True')
reader = replace(reader, '"exact_known_infrastructure_deselection": debt', '"actual_deselections": []')
reader = reader.replace("linux_equals_windows_selected_plus_exact_known_debt_and3_architecture", "linux_equals_windows_selected_plus5_architecture")
assert old_debt not in reader
files["read_runtime_clock_proofs.py"] = reader

freezer = '''"""Freeze root-reviewed new clock-bundle source/test and unchanged canonical baseline."""
import argparse,ast,hashlib,json
from datetime import UTC,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4];HERE=Path(__file__).resolve().parent
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(name,value):
    with (HERE/name).open('x',encoding='utf-8',newline='\\n') as stream:json.dump(value,stream,indent=2);stream.write('\\n')
parser=argparse.ArgumentParser()
parser.add_argument('--domain',required=True);parser.add_argument('--admin',required=True);parser.add_argument('--test',required=True)
args=parser.parse_args()
new={'src/trader_domain/clock_service.py':args.domain,'src/trader/admin/ctl/clock_service.py':args.admin,'tests/unit/ctl/test_clock_service.py':args.test}
before=json.loads((HERE/'runtime-clock-bootstrap-root-baseline/tracked-before.json').read_bytes())
assert len(before)==921 and set(new).isdisjoint(before)
current={}
for name in sorted(set(before)|set(new)):
    p=ROOT/name;assert p.is_file() and not p.is_symlink() and not p.is_junction(),name
    current[name]=sha(p)
assert len(current)==924
assert all(current[name]==digest for name,digest in before.items()),'An old canonical input changed'
assert all(current[name]==digest for name,digest in new.items())
for name in new:ast.parse((ROOT/name).read_bytes())
production=PRODUCTION_LITERAL
modules=('tests/unit/ctl/test_clock_service.py','tests/architecture/test_tripwires.py','tests/architecture/test_import_contracts.py')
expected={name:current[name] for name in (*production.values(),*modules)}
assert len(expected)==18
write('runtime-clock-canonical-freeze.json',current);write('runtime-clock-linux-pins.json',expected)
review={'utc':datetime.now(UTC).isoformat(),'scope':'Root full two new sources/new tests review; no runtime yet','expected':expected,'canonical':924,'all921_old_inputs_unchanged':True,'new_paths':sorted(new),'canonical_freeze_before_first_windows':sha(HERE/'runtime-clock-canonical-freeze.json'),'phase_acceptance':False,'limits':'Additive native producer only; old runtime hooks unchanged/no ENTRY/full R11'}
write('runtime-clock-root-test-review.json',review)
print(json.dumps({'root_review_sha256':sha(HERE/'runtime-clock-root-test-review.json'),'pins':18,'canonical':924}))
'''.replace("PRODUCTION_LITERAL", repr(production))
files["freeze_runtime_clock_checks.py"] = freezer
for name, text in files.items():
    ast.parse(text)
    with (HERE / name).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
receipt = {"scope": "Tool preparation only; no helper or product execution", "parent_sha256": {p.name:sha(p.read_bytes()) for p in (win_path,linux_path,reader_path)}, "helpers": {name:sha((HERE/name).read_bytes()) for name in files}, "production_origins": len(production), "linux_external_pins":18, "canonical_plan":924, "architecture_nodes":architecture, "new_test":test, "nested_linter_bytecode": "Actual existing linter helper sets PYTHONDONTWRITEBYTECODE=1; no inherited outer -X prefix claim"}
with (HERE/'runtime-clock-runner-preparation.json').open('x',encoding='utf-8',newline='\n') as stream:
    json.dump(receipt,stream,indent=2);stream.write('\n')
print(json.dumps(receipt))
