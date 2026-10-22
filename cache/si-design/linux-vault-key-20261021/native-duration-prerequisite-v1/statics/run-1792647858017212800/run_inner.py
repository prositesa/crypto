import ast,dataclasses,hashlib,json,os,platform,shutil,subprocess,sys,types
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
