"""Only locked source formatting/statics; no product imports or test collection."""
import ast
import hashlib
import json
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
assert ROOT.name == "CRYPTO"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
TARGETS = ["src/trader_safebox/vault/filevault.py", "tests/safebox/vault/test_held_index_auth.py"]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = lambda b: {p.relative_to(b).as_posix():sha(p) for p in sorted(b.rglob("*")) if p.is_file()}
write = lambda p,v:p.write_bytes((json.dumps(v,indent=2)+"\n").encode())
source = HERE / "source"
before = pins(source)
assert len(before) == 22
baseline = json.loads((HERE / "baseline21-pins.json").read_bytes())
assert all(before[p] == h for p,h in baseline.items() if p != TARGETS[0])
mode = sys.argv[1] if len(sys.argv) == 2 else "check"
assert mode in ("check", "format")
out = HERE / "statics" / ("run-" + str(time.time_ns()) + "-" + mode)
out.mkdir(parents=True)
snapshot = out / "source"
shutil.copytree(source,snapshot)
write(out / "source22-pins.json", before)
scanner_base = HERE.parent / "atomic-writer-v1/statics/run0007/scanners"
scanners = out / "scanners"
shutil.copytree(scanner_base,scanners)
scanner_pins = pins(scanners)
assert len(scanner_pins) == 13
write(out / "scanner13-pins.json", scanner_pins)
inner = r'''import ast,dataclasses,hashlib,json,os,platform,shutil,subprocess,sys,types
from pathlib import Path
assert platform.python_version()=="3.14.8" and platform.machine()=="x86_64"
assert os.getuid()==os.getgid()==1000 and os.path.expanduser("~")=="/home/tester"
root=Path("/tmp/source");shutil.copytree("/source",root)
for p in root.rglob("*"):p.chmod(0o755 if p.is_dir() else 0o644)
os.chdir(root);sys.path[:0]=[str(root),str(root/"src")]
pins=json.loads(Path("/control/source22-pins.json").read_bytes())
assert all(hashlib.sha256((root/p).read_bytes()).hexdigest()==h for p,h in pins.items())
targets=["src/trader_safebox/vault/filevault.py","tests/safebox/vault/test_held_index_auth.py"]
mode=sys.argv[1]
if mode=="format":
 commands=[["/opt/venv/bin/ruff","format","--no-cache","--config",str(root/"pyproject.toml"),*targets]]
else:
 commands=[["/opt/venv/bin/ruff","check","--no-cache","--config",str(root/"pyproject.toml"),*targets],
 ["/opt/venv/bin/ruff","format","--check","--no-cache","--config",str(root/"pyproject.toml"),*targets],
 ["/opt/venv/bin/mypy","--strict","--follow-imports=silent","--no-incremental","--cache-dir=/tmp/mypy","--config-file",str(root/"pyproject.toml"),*targets]]
rows=[]
for command in commands:
 done=subprocess.run(command,capture_output=True,check=False)
 rows.append({"command":command,"exit":done.returncode,"stdout":done.stdout.decode("utf-8",errors="backslashreplace"),"stderr":done.stderr.decode("utf-8",errors="backslashreplace"),"stdout_sha256":hashlib.sha256(done.stdout).hexdigest(),"stderr_sha256":hashlib.sha256(done.stderr).hexdigest()})
findings=[]
if mode=="check":
 shutil.copytree("/scanners/tests/architecture",root/"tests/architecture")
 metadata=types.ModuleType("tests.conftest");metadata.PROJECT_ROOT=root;sys.modules["tests.conftest"]=metadata
 from tests.architecture.rules.hygiene import scan_import_time_state,scan_suppressions
 from tests.architecture.rules.scope import scan_scope_law
 path=targets[0];text=(root/path).read_bytes().decode("utf-8");tree=ast.parse(text,filename=path)
 for scan in (scan_import_time_state,scan_scope_law):findings.extend(dataclasses.asdict(v) for v in scan(tree,path))
 findings.extend(dataclasses.asdict(v) for v in scan_suppressions(text,path))
assert not any(n=="trader" or n.startswith("trader.") or n=="trader_domain" or n.startswith("trader_domain.") or n=="trader_safebox" or n.startswith("trader_safebox.") for n in sys.modules)
changed={p:(root/p).read_bytes().hex() for p in targets} if mode=="format" else {}
assert all(hashlib.sha256((root/p).read_bytes()).hexdigest()==h for p,h in pins.items() if mode!="format" or p not in targets)
proof={"tools":rows,"original_HYG_scope_findings":findings,"scanner_exemptions_or_grants":[],"functional_tests_or_collection":0,"product_runtime_imports":False,"python":sys.version,"machine":platform.machine(),"uid":os.getuid(),"HOME":os.path.expanduser("~"),"conftest":"metadata-only PROJECT_ROOT; original conftest not executed","formatted_owned_candidates_hex":changed}
print("HELD_AUTH_STATIC_RESULT "+json.dumps(proof,sort_keys=True))
raise SystemExit(int(any(r["exit"] for r in rows) or bool(findings)))
'''
(out / "run_inner.py").write_bytes(inner.encode())
command=["docker","run","--rm","--pull=never","--name","held-auth-static-"+uuid.uuid4().hex[:12],
 "--platform","linux/amd64","--network","none","--read-only","--user","1000:1000","--memory","1g",
 "--cap-drop","ALL","--security-opt","no-new-privileges","--tmpfs","/tmp:rw,exec,mode=1777,size=536870912",
 "--mount","type=bind,source="+str(snapshot)+",target=/source,readonly",
 "--mount","type=bind,source="+str(scanners)+",target=/scanners,readonly",
 "--mount","type=bind,source="+str(out)+",target=/control,readonly",
 "--workdir","/source","--env","LC_ALL=C.UTF-8","--entrypoint","/opt/venv/bin/python",IMAGE,
 "-I","-B","-X","utf8=1","/control/run_inner.py",mode]
write(out / "start.json",{"command":command,"mode":mode,"source22":before,"scanner13":scanner_pins})
started=time.monotonic()
done=subprocess.run(command,capture_output=True,timeout=300,check=False)
(out/"stdout.txt").write_bytes(done.stdout);(out/"stderr.txt").write_bytes(done.stderr)
proof=None
for line in done.stdout.splitlines():
 if line.startswith(b"HELD_AUTH_STATIC_RESULT "): proof=json.loads(line.split(b" ",1)[1])
assert pins(source)==before and pins(snapshot)==before and pins(scanners)==scanner_pins
if mode=="format" and done.returncode==0:
 assert proof is not None and set(proof["formatted_owned_candidates_hex"])==set(TARGETS)
 for relative,hexed in proof["formatted_owned_candidates_hex"].items():
  old=(source/relative).read_bytes();new=bytes.fromhex(hexed)
  assert ast.dump(ast.parse(old),include_attributes=False)==ast.dump(ast.parse(new),include_attributes=False)
  (source/relative).write_bytes(new)
 write(out/"format-whole-AST-proof.json",{"before":before,"after":pins(source),"whole_two_AST_exact":True,"operation":"ruff format only two owned candidates; no import sorting/fix","original_other20_bytes_exact":True})
receipt={"mode":mode,"command":command,"image":IMAGE,"exit":done.returncode,"seconds":round(time.monotonic()-started,3),"source22_before":before,"source22_after":pins(source),"source22_pins_sha256":sha(out/"source22-pins.json"),"scanner13_pins_sha256":sha(out/"scanner13-pins.json"),"proof":proof,"stdout_sha256":sha(out/"stdout.txt"),"stderr_sha256":sha(out/"stderr.txt"),"actual_repo_or_account_mounts":False,"product_imports_collection_or_functional_runs":0}
write(out/"receipt.json",receipt)
print(json.dumps({"receipt":str(out/"receipt.json"),"sha256":sha(out/"receipt.json"),"exit":done.returncode,"tools":None if proof is None else[{"exit":r["exit"],"stdout":r["stdout"],"stderr":r["stderr"]} for r in proof["tools"]],"HYG_scope":None if proof is None else proof["original_HYG_scope_findings"]}))
raise SystemExit(done.returncode)
