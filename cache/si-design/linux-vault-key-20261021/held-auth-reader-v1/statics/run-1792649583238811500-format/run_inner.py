import ast,dataclasses,hashlib,json,os,platform,shutil,subprocess,sys,types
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
