"""Prepare original dependency closure and run statics only in immutable Linux."""
import ast
from collections import deque
import hashlib
import json
import shutil
import subprocess
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
assert ROOT.name == "CRYPTO"
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))
candidate = HERE / "candidate"
candidate_pins = json.loads((HERE / "candidate-pins.json").read_bytes())
preimages = json.loads((HERE / "preimage-pins.json").read_bytes())
assert all(sha(candidate / path) == expected for path, expected in candidate_pins.items())
assert all(sha(ROOT / path) == expected for path, expected in preimages.items())
out = HERE / "statics" / ("run-" + str(time.time_ns()))
out.mkdir(parents=True)
source = out / "source"
source.mkdir()
pending = deque(candidate_pins)
closure = {}
while pending:
    relative = pending.popleft()
    if relative in closure:
        continue
    actual = ROOT / relative
    offered = candidate / relative
    path = offered if offered.is_file() else actual
    if not path.is_file():
        continue
    raw = path.read_bytes()
    closure[relative] = {"sha256":hashlib.sha256(raw).hexdigest(), "candidate":offered.is_file(),
                         "actual_preimage_sha256":sha(actual) if actual.is_file() else None}
    dest = source / relative
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(raw)
    parts = Path(relative).parts
    for i in range(1,len(parts)):
        init = Path(*parts[:i]) / "__init__.py"
        if (ROOT / init).is_file():
            pending.append(init.as_posix())
    if not relative.endswith(".py"):
        continue
    for node in ast.walk(ast.parse(raw,filename=relative)):
        modules = []
        if isinstance(node,ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node,ast.ImportFrom) and node.level == 0 and node.module:
            modules = [node.module,*[node.module+"."+alias.name for alias in node.names]]
        for module in modules:
            first=module.split(".")[0]
            if first == "tests" or first.startswith("trader"):
                base=("src/" if first.startswith("trader") else "")+module.replace(".","/")
                pending.extend([base+".py",base+"/__init__.py"])
for actual in sorted((ROOT/"tests/architecture/rules").glob("*.py")):
    relative=actual.relative_to(ROOT).as_posix()
    if relative in closure: continue
    dest=source/relative;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(actual.read_bytes())
    closure[relative]={"sha256":sha(actual),"candidate":False,"actual_preimage_sha256":sha(actual) if actual.is_file() else None}
assert (source/"pyproject.toml").read_bytes() == (candidate/"pyproject.toml").read_bytes()
write(out/"closure-pins.json",closure)
write(out/"candidate-pins.json",candidate_pins)
inner=r'''import ast,dataclasses,hashlib,json,os,platform,shutil,subprocess,sys,types
from pathlib import Path
assert platform.python_version()=="3.14.8" and platform.machine()=="x86_64"
assert os.getuid()==os.getgid()==1000 and os.path.expanduser("~")=="/home/tester"
root=Path("/tmp/source");shutil.copytree("/source",root)
for p in root.rglob("*"):p.chmod(0o755 if p.is_dir() else 0o644)
os.chdir(root);sys.path[:0]=[str(root),str(root/"src")]
pins=json.loads(Path("/control/closure-pins.json").read_bytes())
assert all(hashlib.sha256((root/p).read_bytes()).hexdigest()==v["sha256"] for p,v in pins.items())
targets=[p for p in json.loads(Path("/control/candidate-pins.json").read_bytes()) if p.endswith(".py")]
commands=[ ["/opt/venv/bin/ruff","check","--no-cache","--config",str(root/"pyproject.toml"),*targets],
 ["/opt/venv/bin/ruff","format","--check","--no-cache","--config",str(root/"pyproject.toml"),*targets],
 ["/opt/venv/bin/mypy","--strict","--follow-imports=silent","--no-incremental","--cache-dir=/tmp/mypy","--config-file",str(root/"pyproject.toml"),*targets]]
rows=[]
for command in commands:
    done=subprocess.run(command,capture_output=True,check=False)
    rows.append({"command":command,"exit":done.returncode,"stdout":done.stdout.decode("utf-8",errors="backslashreplace"),"stderr":done.stderr.decode("utf-8",errors="backslashreplace"),"stdout_sha256":hashlib.sha256(done.stdout).hexdigest(),"stderr_sha256":hashlib.sha256(done.stderr).hexdigest()})
metadata=types.ModuleType("tests.conftest");metadata.PROJECT_ROOT=root;sys.modules["tests.conftest"]=metadata
from tests.architecture.rules.hygiene import scan_import_time_state,scan_suppressions
from tests.architecture.rules.scope import scan_scope_law
path="src/trader_safebox/_duration.py";text=(root/path).read_bytes().decode("utf-8");tree=ast.parse(text,filename=path)
findings=[]
for scan in (scan_import_time_state,scan_scope_law):findings.extend(dataclasses.asdict(v) for v in scan(tree,path))
findings.extend(dataclasses.asdict(v) for v in scan_suppressions(text,path))
assert not any(name=="trader" or name.startswith("trader.") or name=="trader_domain" or name.startswith("trader_domain.") or name=="trader_safebox" or name.startswith("trader_safebox.") for name in sys.modules)
assert all(hashlib.sha256((root/p).read_bytes()).hexdigest()==v["sha256"] for p,v in pins.items())
print("DURATION_STATIC_RESULT "+json.dumps({"tools":rows,"original_HYG_scope_findings":findings,"product_imports_test_collection_or_functional_runs":0,"waivers":[],"python":sys.version,"machine":platform.machine(),"uid":os.getuid(),"HOME":os.path.expanduser("~")},sort_keys=True))
raise SystemExit(int(any(row["exit"] for row in rows) or bool(findings)))
'''
(out/"run_inner.py").write_bytes(inner.encode("utf-8"))
image="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
command=["docker","run","--rm","--pull=never","--name","duration-static-"+uuid.uuid4().hex[:12],
    "--platform","linux/amd64","--network","none","--read-only","--user","1000:1000","--memory","1g",
    "--cap-drop","ALL","--security-opt","no-new-privileges","--tmpfs","/tmp:rw,exec,mode=1777,size=536870912",
    "--mount","type=bind,source="+str(source)+",target=/source,readonly",
    "--mount","type=bind,source="+str(out)+",target=/control,readonly",
    "--workdir","/source","--env","LC_ALL=C.UTF-8","--entrypoint","/opt/venv/bin/python",image,
    "-I","-B","-X","utf8=1","/control/run_inner.py"]
write(out/"start.json",{"command":command,"image":image,"source_files":len(closure),"candidate_pins":candidate_pins})
started=time.monotonic()
done=subprocess.run(command,capture_output=True,timeout=300,check=False)
(out/"stdout.txt").write_bytes(done.stdout);(out/"stderr.txt").write_bytes(done.stderr)
proof=None
for line in done.stdout.splitlines():
    if line.startswith(b"DURATION_STATIC_RESULT "):proof=json.loads(line.split(b" ",1)[1])
assert all(sha(candidate/path)==expected for path,expected in candidate_pins.items())
assert all(sha(ROOT/path)==expected for path,expected in preimages.items())
assert all(sha(source/path)==v["sha256"] for path,v in closure.items())
receipt={"command":command,"image":image,"exit":done.returncode,"seconds":round(time.monotonic()-started,3),
    "candidate_pins":candidate_pins,"preimages":preimages,"closure_files":len(closure),"closure_pins_sha256":sha(out/"closure-pins.json"),
    "proof":proof,"stdout_sha256":sha(out/"stdout.txt"),"stderr_sha256":sha(out/"stderr.txt"),
    "raw_hash_semantics":"actual subprocess bytes","source_actual_preimages_before_after_exact":True,
    "functional_runs_collection_or_product_imports":0,"root_repo_or_account_mounts":False}
write(out/"receipt.json",receipt)
print(json.dumps({"receipt":str(out/"receipt.json"),"sha256":sha(out/"receipt.json"),"exit":done.returncode,
    "tools":None if proof is None else [r["exit"] for r in proof["tools"]],"HYG_scope":None if proof is None else proof["original_HYG_scope_findings"]}))
raise SystemExit(done.returncode)
