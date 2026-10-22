"""Static tools only in an isolated immutable Linux image; no product/test execution."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import time
import uuid

here = Path(__file__).resolve().parent
repo = here.parents[4]
runs = here / "statics"
runs.mkdir(exist_ok=True)
out = runs / ("run" + str(len(list(runs.iterdir())) + 1).zfill(4))
out.mkdir()
assembly = out / "assembly"
assembly.mkdir()
base = {}
for directory in ("src", "tests", "scripts", "tools"):
    for original in sorted((repo / directory).rglob("*.py")):
        if "__pycache__" in original.parts:
            continue
        relative = original.relative_to(repo).as_posix()
        raw = original.read_bytes()
        target = assembly / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        base[relative] = hashlib.sha256(raw).hexdigest()
for original in sorted((repo / "src").rglob("py.typed")):
    relative = original.relative_to(repo).as_posix()
    target = assembly / relative
    target.write_bytes(original.read_bytes())
    base[relative] = hashlib.sha256(original.read_bytes()).hexdigest()
shutil.copyfile(repo / "pyproject.toml", assembly / "pyproject.toml")
base["pyproject.toml"] = hashlib.sha256((assembly / "pyproject.toml").read_bytes()).hexdigest()
candidate = here / "candidate6"
targets = sorted(p.relative_to(candidate).as_posix() for p in candidate.rglob("*.py"))
assert len(targets) == 6
pins = {}
for relative in targets:
    raw = (candidate / relative).read_bytes()
    (assembly / relative).write_bytes(raw)
    pins[relative] = hashlib.sha256(raw).hexdigest()
manifest = {p.relative_to(assembly).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(assembly.rglob("*")) if p.is_file()}
(out / "manifest.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
(out / "targets.json").write_bytes((json.dumps(targets, indent=2) + "\n").encode("utf-8"))
inner = '''import ast,dataclasses,hashlib,json,os,platform,shutil,subprocess,sys,types
from pathlib import Path
assert platform.python_version()=="3.14.8" and platform.machine()=="x86_64"
assert os.getuid()==os.getgid()==1000 and os.path.expanduser("~")=="/home/tester"
root=Path("/tmp/source");shutil.copytree("/assembly",root)
for p in root.rglob("*"):p.chmod(0o755 if p.is_dir() else 0o644)
os.chdir(root);sys.path[:0]=[str(root),str(root/"src")]
manifest=json.loads(Path("/control/manifest.json").read_bytes())
for p,h in manifest.items():assert hashlib.sha256((root/p).read_bytes()).hexdigest()==h
targets=json.loads(Path("/control/targets.json").read_bytes())
commands=[
 ["/opt/venv/bin/ruff","check","--no-cache","--config",str(root/"pyproject.toml"),*targets],
 ["/opt/venv/bin/ruff","format","--check","--no-cache","--config",str(root/"pyproject.toml"),*targets],
 ["/opt/venv/bin/mypy","--strict","--follow-imports=silent","--no-incremental","--cache-dir=/tmp/mypy","--config-file",str(root/"pyproject.toml"),*targets]]
rows=[]
for command in commands:
 done=subprocess.run(command,capture_output=True,check=False)
 rows.append({"command":command,"exit":done.returncode,"stdout":done.stdout.decode("utf-8",errors="backslashreplace"),"stderr":done.stderr.decode("utf-8",errors="backslashreplace"),"stdout_sha256":hashlib.sha256(done.stdout).hexdigest(),"stderr_sha256":hashlib.sha256(done.stderr).hexdigest()})
metadata=types.ModuleType("tests.conftest");metadata.PROJECT_ROOT=root;sys.modules["tests.conftest"]=metadata
from tests.architecture.rules.hygiene import scan_import_time_state,scan_suppressions
from tests.architecture.rules.scope import scan_scope_law
findings=[]
for relative in targets:
 if not relative.startswith("src/"):continue
 text=(root/relative).read_bytes().decode("utf-8");tree=ast.parse(text,filename=relative)
 for scan in (scan_import_time_state,scan_scope_law):findings.extend(dataclasses.asdict(v) for v in scan(tree,relative))
 findings.extend(dataclasses.asdict(v) for v in scan_suppressions(text,relative))
assert not any(n=="trader" or n.startswith("trader.") or n=="trader_domain" or n.startswith("trader_domain.") for n in sys.modules)
proof={"tools":rows,"original_HYG_scope_findings":findings,"scanner_exemptions_or_grants":[],"conftest_projection":"metadata-only PROJECT_ROOT; original conftest not executed","python":sys.version,"machine":platform.machine(),"uid":os.getuid(),"HOME":os.path.expanduser("~"),"functional_tests_executed":0,"product_runtime_imports":False}
for p,h in manifest.items():assert hashlib.sha256((root/p).read_bytes()).hexdigest()==h
print("STATIC6_RESULT "+json.dumps(proof,sort_keys=True))
raise SystemExit(int(any(r["exit"] for r in rows) or bool(findings)))
'''
(out / "run_inner.py").write_bytes(inner.encode("utf-8"))
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
command = ["docker", "run", "--rm", "--pull=never", "--name", "native-quality-statics-" + uuid.uuid4().hex[:12],
           "--platform", "linux/amd64", "--network", "none", "--read-only", "--user", "1000:1000",
           "--memory", "1g", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
           "--tmpfs", "/tmp:rw,exec,mode=1777,size=536870912", "--mount",
           "type=bind,source=" + str(assembly) + ",target=/assembly,readonly", "--mount",
           "type=bind,source=" + str(out) + ",target=/control,readonly", "--workdir", "/assembly",
           "--env", "LC_ALL=C.UTF-8", "--entrypoint", "/opt/venv/bin/python", image,
           "-I", "-B", "-X", "utf8=1", "/control/run_inner.py"]
started = time.monotonic()
done = subprocess.run(command, capture_output=True, timeout=300, check=False)
(out / "stdout.txt").write_bytes(done.stdout)
(out / "stderr.txt").write_bytes(done.stderr)
proof = None
for line in done.stdout.decode("utf-8", errors="backslashreplace").splitlines():
    if line.startswith("STATIC6_RESULT "):
        proof = json.loads(line.split(" ", 1)[1])
after = {p.relative_to(assembly).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
         for p in sorted(assembly.rglob("*")) if p.is_file()}
assert after == manifest
assert pins == {p: hashlib.sha256((candidate / p).read_bytes()).hexdigest() for p in targets}
receipt = {"command": command, "image": image, "exit": done.returncode,
           "seconds": round(time.monotonic() - started, 3), "source6_pins": pins,
           "base_readonly_static_assembly_pins": base, "assembly_pins": manifest,
           "assembly_after_exact": True, "proof": proof,
           "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(),
           "stderr_sha256": hashlib.sha256(done.stderr).hexdigest(),
           "raw_hash_semantics": "actual subprocess bytes saved using write_bytes",
           "root_project_or_account_mount": False, "actual_edits": False, "functional_tests_executed": 0}
(out / "receipt.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"receipt": str(out / "receipt.json"), "exit": done.returncode,
                  "seconds": receipt["seconds"], "tools": None if proof is None else [r["exit"] for r in proof["tools"]],
                  "HYG_scope": None if proof is None else proof["original_HYG_scope_findings"]}, sort_keys=True), flush=True)
raise SystemExit(done.returncode)
