from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess
import sys
import time

root = Path("C:/Users/NSDAA/CRYPTO")
frozen = root / ".cache/p6-full-closure/account-custody-v1/native-first"
manifest = json.loads((frozen / "manifest.json").read_text(encoding="utf-8"))
assert manifest["head"] == "ec1365ec8c32cdba9ae11c3471efc6e958de3b0e"
assert json.loads((frozen / "P6-ACCOUNT-ARCH-FIRST-ec1-result.json").read_text(encoding="utf-8"))["qualified"]
source = frozen / "source"
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def identity():
    changed = [name for name, pin in manifest["files"].items() if sha(source / name) != pin]
    assert not changed, changed
    assert sha(frozen / "frozen.zip") == manifest["archive_sha256"]
identity()
tag = "trader-linux-test:c4c2f8cdce5c"
def image_id():
    return subprocess.check_output(["docker", "image", "inspect", tag, "--format", "{{.Id}}"], encoding="utf-8").strip()
image_before = image_id()
assert image_before == "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("p6_account_native_gate", source / "scripts/linux_gate.py")
assert spec and spec.loader
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
label = "P6-ACCOUNT-HOMES-ROOT-FIRST-ec1"
out = frozen / label
out.mkdir()
code = """
from pathlib import Path
import json,runpy,sys,traceback
sys.dont_write_bytecode=True
sys.path.insert(0,'/work')
before={str(p) for p in Path('/run').glob('brain-account-home-fixture-*')}
failed=[]
module='tests.unit.deploy.test_brain_account_homes'
for case in ('catalog','custody','replay','crash','rw-context'):
    sys.argv=[module,'--root-native-account-homes',case]
    try:
        runpy.run_module(module,run_name='__main__')
    except BaseException:
        failed.append(case)
        traceback.print_exc()
after={str(p) for p in Path('/run').glob('brain-account-home-fixture-*')}
assert after==before, (before,after)
print(json.dumps({'status':'ROOT_ACCOUNT_FAMILY_CLEANUP_PASS','fixtures_before':sorted(before),'fixtures_after':sorted(after),'cases':5}))
raise SystemExit(1 if failed else 0)
"""
container = gate.ContainerSpec(
    image=tag, command=gate.inner_command("run", rest=(gate.VENV_PYTHON, "-I", "-B", "-c", code)),
    user="0:0", mounts=(gate.source_mount(source), gate.Mount(target=gate.SCRATCH)),
    labels=((gate.LABEL_KEY, "1"), (gate.LABEL_KEY + ".label", label), (gate.LABEL_KEY + ".step", "native-homes")),
)
receipt = {name: value for name, value in manifest.items() if name != "files"}
receipt.update(state="RUNNING", label=label, image_before=image_before, runner_sha256=sha(Path(__file__)), scope="Root HOME mechanics synthetic context DATA only. Actual Root/CLI UID/custody/fsync/rename/SIGKILL. Not CoreRO/native namespace/provider/target/P0/wholephase proof.")
(out / "result.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"state": "RUNNING", "head": manifest["head"], "label": label}), flush=True)
start = time.perf_counter()
completed = gate.run_container(container, out / "raw.log", 300)
raw = (out / "raw.log").read_text(encoding="utf-8")
reports = []
cleanup = []
for line in raw.splitlines():
    if not line.startswith("{"):
        continue
    try:
        item = json.loads(line)
    except ValueError:
        continue
    if item.get("status") == "ROOT_ACCOUNT_HOMES_PASS":
        reports.append(item)
    if item.get("status") == "ROOT_ACCOUNT_FAMILY_CLEANUP_PASS":
        cleanup.append(item)
identity()
native = completed.result or {}
image_after = image_id()
qualified = bool(
    completed.exit_code == 0 and not completed.timed_out and image_after == image_before
    and native.get("machine") == "x86_64" and native.get("python") == "3.14.8"
    and native.get("steps", {}).get("snapshot", {}).get("files") == manifest["file_count"]
    and native.get("steps", {}).get("snapshot", {}).get("skipped") == 0
    and native.get("steps", {}).get("run", {}).get("exit") == 0 and len(reports) == 5
    and len(cleanup) == 1 and cleanup[0]["fixtures_before"] == cleanup[0]["fixtures_after"] == []
)
if qualified:
    for item, (case, count) in zip(reports, (("catalog", 3), ("custody", 6), ("replay", 3), ("crash", 1), ("rw-context", 1)), strict=True):
        qualified = bool(qualified and item["case"] == case and item["controls"] == count and item["fixture_cleanup"] is True and item["fixture_prefix"] == "/run/brain-account-home-fixture-" and item["context_authority"] == "SYNTHETIC_DATA_CATALOG_ONLY" and item["provider_authentication"] is False)
receipt.update(state="QUALIFIED_ROOT_HOME_MECHANICS_ONLY" if qualified else "RED_OR_UNQUALIFIED", qualified=qualified, exit=completed.exit_code, seconds=time.perf_counter()-start, reports=reports, cleanup=cleanup, native=native, source_zip_before_after_held=True, image_after=image_after, log_sha256=sha(out / "raw.log"), phase_ready=False)
(out / "result.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({key: receipt[key] for key in ("state", "qualified", "exit", "seconds", "log_sha256")}), flush=True)
if not qualified:
    print(raw[-6500:], flush=True)
raise SystemExit(0 if qualified else 1)
