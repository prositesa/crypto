"""Generate one-node packaging recheck; never import product or execute a test."""
import ast
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def replace_assignment(raw, name, value):
    matches = [node for node in ast.walk(ast.parse(raw)) if isinstance(node, ast.Assign)
               and len(node.targets) == 1 and getattr(node.targets[0], "id", None) == name]
    assert len(matches) == 1, name
    node = matches[0]
    lines = raw.splitlines(keepends=True)
    lines[node.lineno - 1:node.end_lineno] = [" " * node.col_offset + name + " = " + repr(value) + "\n"]
    return "".join(lines)


original = HERE / "check_runtime_clock_hooks_linux.py"
assert sha(original.read_bytes()) == "882433937092d28c03570055138b079a37ed302e86c69186f0862392b06c934e"
raw = original.read_text(encoding="utf-8")
canonical = json.loads((HERE / "runtime-clock-hooks-canonical-freeze.json").read_bytes())
assert len(canonical) == 926 and all(sha((ROOT / name).read_bytes()) == digest for name, digest in canonical.items())
node = "tests/unit/marketdata/test_hub_startup.py::test_the_hub_needs_no_ctl_code_to_run"
scope = json.loads((HERE / "runtime-clock-hooks-runner-scope.json").read_bytes())
aux = {name: path for name, path in scope["auxiliary"].items() if name in {
    "tests.unit.marketdata.hubrig", "tests.unit.marketdata.owned_clock_support"}}
assert len(aux) == 2
for name, value in (("AUXILIARY", aux), ("TEST_MODULES", (node.split("::")[0],)), ("TESTS", (node,)),
                    ("LABEL", "crypto.p4.clock-hooks-import-recheck.owner")):
    raw = replace_assignment(raw, name, value)
child_node = next(n for n in ast.walk(ast.parse(raw)) if isinstance(n, ast.Assign)
                  and len(n.targets) == 1 and getattr(n.targets[0], "id", None) == "child")
child = ast.literal_eval(child_node.value)
vault = "tests/unit/ctl/test_real_wiring.py::test_the_key_check_never_reads_the_blob_of_the_private_key_on_the_windows_vault"
assert child.count("assert proof['deselected']==[" + repr(vault) + "]") == 1
child = child.replace("assert proof['deselected']==[" + repr(vault) + "]", "assert proof['deselected']==[]")
assert child.count(repr("--deselect=" + vault) + ",") == 1
child = child.replace(repr("--deselect=" + vault) + ",", "")
site_guard = "assert Path('/opt/venv/lib/python3.14/site-packages/r11-clock-hooks-project.pth').read_bytes()==b'/repo/src\\n'\n"
child = child.replace("import pytest\n", site_guard + "import pytest\n", 1)
ast.parse(child)
raw = replace_assignment(raw, "child", child)
site_name = "runtime-clock-hooks-project-source.pth"
with (HERE / site_name).open("xb") as stream:
    stream.write(b"/repo/src\n")
setup = "SITE_FILE = HERE / " + repr(site_name) + "\nSITE_SHA256 = " + repr(sha(b"/repo/src\n")) + "\n"
raw = raw.replace('HERE = Path(__file__).resolve().parent\n', 'HERE = Path(__file__).resolve().parent\n' + setup, 1)
mount_needle = '"--mount", f"type=bind,source={folder},target=/evidence", "-w", "/repo",'
assert raw.count(mount_needle) == 1
raw = raw.replace(mount_needle, '"--mount", f"type=bind,source={folder},target=/evidence",\n               "--mount", f"type=bind,source={SITE_FILE},target=/opt/venv/lib/python3.14/site-packages/r11-clock-hooks-project.pth,readonly", "-w", "/repo",', 1)
guard = '    args = parser.parse_args()\n'
assert raw.count(guard) == 1
raw = raw.replace(guard, guard + '    assert SITE_FILE.is_file() and not SITE_FILE.is_symlink() and not SITE_FILE.is_junction()\n    assert sha(SITE_FILE.read_bytes()) == SITE_SHA256\n', 1)
assert raw.count('"expected_deselection":[' + repr(vault) + ']') == 1
raw = raw.replace('"expected_deselection":[' + repr(vault) + ']', '"expected_deselection":[]')
raw = raw.replace('"runtime-clock-hooks-linux-"', '"runtime-clock-hooks-import-recheck-linux-"')
raw = raw.replace('"crypto-p4-runtime-clock-"', '"crypto-p4-clock-import-recheck-"')
raw = raw.replace('"phase4-runtime-clock-focused-v1"', '"clock-hooks-import-packaging-recheck-v1"')
needle = '"helper_sha256":sha(Path(__file__).read_bytes()),"expected":expected,"tests":TESTS,'
assert raw.count(needle) == 1
raw = raw.replace(needle, needle + '\n               "site_path_file":str(SITE_FILE),"site_path_sha256":SITE_SHA256,"site_file_unchanged":sha(SITE_FILE.read_bytes())==SITE_SHA256,', 1)
raw = raw.replace('Focused R11 actual clock-hook migration only; no source authority or phase acceptance', 'ONE unchanged Linux fresh-process import node after observed packaging failure; no original RED relabel or phase acceptance')
ast.parse(raw)
out = HERE / "check_runtime_clock_hooks_import_linux.py"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    stream.write(raw)
paths = (*scope["production"].values(), *aux.values(), node.split("::")[0])
pins = {name: canonical[name] for name in paths}
assert len(pins) == 20
pinfile = HERE / "runtime-clock-hooks-import-recheck-pins.json"
with pinfile.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(pins, stream, indent=2)
    stream.write("\n")
receipt = {"utc": datetime.now(UTC).isoformat(), "status": "GENERATED_SYNTAX_ONLY_NOT_EXECUTED",
    "original_helper_sha256": sha(original.read_bytes()), "helper_sha256": sha(out.read_bytes()),
    "pins_sha256": sha(pinfile.read_bytes()), "site_path_sha256": sha(b"/repo/src\n"),
    "selected_exact_node": node, "external_pins": 20, "all926_unchanged": True,
    "scope": "Preserve Linux3459actualPASS+1FAIL; recheck ONLY failed node with real read-only source-path installation, fixed image/runtime/deps and source/test bytes unchanged. No Windows rerun, fake module, TLS change, test change or broader run."}
with (HERE / "runtime-clock-hooks-import-recheck-preparation.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(receipt, stream, indent=2)
    stream.write("\n")
print(json.dumps(receipt))
