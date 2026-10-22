"""Isolated immutable Linux statics only; never import/collect candidate tests."""
import hashlib
import json
import shutil
import subprocess
import time
import uuid
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[3]
runs = here / "statics"
runs.mkdir(exist_ok=True)
out = runs / f"run{len(list(runs.iterdir())) + 1:04}"
out.mkdir()
source = here / "source"
snapshot = out / "source"
shutil.copytree(source, snapshot)
pins = {p.relative_to(source).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(source.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}
scanners = out / "scanners"
scanner_pins = {}
for path in sorted((repo / "tests/architecture").rglob("*.py")):
    if path.parent.name != "rules" and path.name != "__init__.py":
        continue
    relative = path.relative_to(repo)
    target = scanners / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(path.read_bytes())
    scanner_pins[relative.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
(out / "pins.json").write_bytes((json.dumps(pins, indent=2) + "\n").encode("utf-8"))
inner = '''import ast,dataclasses,hashlib,json,os,platform,shutil,subprocess,sys,types
from pathlib import Path
assert platform.python_version()=="3.14.8" and platform.machine()=="x86_64"
assert os.getuid()==os.getgid()==1000 and os.path.expanduser("~")=="/home/tester"
root=Path("/tmp/source");shutil.copytree("/source",root)
for p in root.rglob("*"):p.chmod(0o755 if p.is_dir() else 0o644)
os.chdir(root);sys.path[:0]=[str(root),str(root/"src")]
pins=json.loads(Path("/control/pins.json").read_bytes())
assert all(hashlib.sha256((root/p).read_bytes()).hexdigest()==h for p,h in pins.items())
targets=["src/trader_safebox/vault/filevault.py","tests/safebox/vault/test_atomic_file_replace.py"]
commands=[["/opt/venv/bin/ruff","check","--no-cache","--config",str(root/"pyproject.toml"),*targets],
 ["/opt/venv/bin/ruff","format","--check","--no-cache","--config",str(root/"pyproject.toml"),*targets],
 ["/opt/venv/bin/mypy","--strict","--follow-imports=silent","--no-incremental","--cache-dir=/tmp/mypy","--config-file",str(root/"pyproject.toml"),*targets]]
rows=[]
for command in commands:
 done=subprocess.run(command,capture_output=True,check=False)
 rows.append({"command":command,"exit":done.returncode,"stdout":done.stdout.decode("utf-8",errors="backslashreplace"),"stderr":done.stderr.decode("utf-8",errors="backslashreplace"),"stdout_sha256":hashlib.sha256(done.stdout).hexdigest(),"stderr_sha256":hashlib.sha256(done.stderr).hexdigest()})
shutil.copytree("/scanners/tests/architecture",root/"tests/architecture")
metadata=types.ModuleType("tests.conftest");metadata.PROJECT_ROOT=root;sys.modules["tests.conftest"]=metadata
from tests.architecture.rules.hygiene import scan_import_time_state,scan_suppressions
from tests.architecture.rules.scope import scan_scope_law
path=targets[0];text=(root/path).read_bytes().decode("utf-8");tree=ast.parse(text,filename=path)
findings=[]
for scan in (scan_import_time_state,scan_scope_law):findings.extend(dataclasses.asdict(v) for v in scan(tree,path))
findings.extend(dataclasses.asdict(v) for v in scan_suppressions(text,path))
assert not any(n=="trader" or n.startswith("trader.") or n=="trader_domain" or n.startswith("trader_domain.") or n=="trader_safebox" or n.startswith("trader_safebox.") for n in sys.modules)
assert all(hashlib.sha256((root/p).read_bytes()).hexdigest()==h for p,h in pins.items())
proof={"tools":rows,"original_HYG_scope_findings":findings,"scanner_exemptions_or_grants":[],"functional_tests_or_collection":0,"product_runtime_imports":False,"python":sys.version,"machine":platform.machine(),"uid":os.getuid(),"HOME":os.path.expanduser("~"),"conftest":"metadata-only PROJECT_ROOT; original conftest not executed"}
print("ATOMIC_STATIC_RESULT "+json.dumps(proof,sort_keys=True))
raise SystemExit(int(any(r["exit"] for r in rows) or bool(findings)))
'''
(out / "run_inner.py").write_bytes(inner.encode("utf-8"))
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
command = ["docker", "run", "--rm", "--pull=never", "--name", "atomic-statics-" + uuid.uuid4().hex[:12],
           "--platform", "linux/amd64", "--network", "none", "--read-only", "--user", "1000:1000", "--memory", "1g",
           "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--tmpfs", "/tmp:rw,exec,mode=1777,size=536870912",
           "--mount", "type=bind,source=" + str(snapshot) + ",target=/source,readonly",
           "--mount", "type=bind,source=" + str(scanners) + ",target=/scanners,readonly",
           "--mount", "type=bind,source=" + str(out) + ",target=/control,readonly",
           "--workdir", "/source", "--env", "LC_ALL=C.UTF-8", "--entrypoint", "/opt/venv/bin/python", image,
           "-I", "-B", "-X", "utf8=1", "/control/run_inner.py"]
started = time.monotonic()
done = subprocess.run(command, capture_output=True, timeout=300, check=False)
(out / "stdout.txt").write_bytes(done.stdout)
(out / "stderr.txt").write_bytes(done.stderr)
proof = None
for line in done.stdout.decode("utf-8", errors="backslashreplace").splitlines():
    if line.startswith("ATOMIC_STATIC_RESULT "):
        proof = json.loads(line.split(" ", 1)[1])
assert pins == {p.relative_to(source).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(source.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}
assert all(hashlib.sha256((snapshot/p).read_bytes()).hexdigest()==h for p,h in pins.items())
receipt = {"command": command, "image": image, "exit": done.returncode, "seconds": round(time.monotonic()-started,3),
           "source21_pins": pins, "original_scanner_pins": scanner_pins, "proof": proof,
           "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(), "stderr_sha256": hashlib.sha256(done.stderr).hexdigest(),
           "raw_hash_semantics": "actual subprocess bytes write_bytes", "source_before_after_exact": True,
           "root_repo_accounts_or_network_mount": False, "product_imports_tests_collection_or_runtime": False}
(out / "receipt.json").write_bytes((json.dumps(receipt,indent=2)+"\n").encode("utf-8"))
print(json.dumps({"receipt":str(out/"receipt.json"),"exit":done.returncode,"seconds":receipt["seconds"],
                  "tools":None if proof is None else [v["exit"] for v in proof["tools"]],
                  "HYG_scope":None if proof is None else proof["original_HYG_scope_findings"]},sort_keys=True))
raise SystemExit(done.returncode)
