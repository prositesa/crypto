import argparse,subprocess,json,hashlib,ast
from pathlib import Path
a=argparse.ArgumentParser();a.add_argument("--repo",type=Path,required=True);a.add_argument("--head",required=True);o=a.parse_args()
def g(*v):return subprocess.run(["git",*v],cwd=o.repo,check=True,stdout=subprocess.PIPE).stdout
assert g("rev-parse","HEAD").decode().strip()==o.head
s=json.loads(Path(__file__).with_name("static").joinpath("REPAIR-STATIC.json").read_text(encoding="utf-8"));assert s["all_green"]
for n,pin in s["inputs"].items():assert hashlib.sha256((o.repo/n).read_bytes()).hexdigest()==pin
assert set(g("diff","--name-only").decode().splitlines())=={"tests/unit/service/default_ca_native_controls.py","docs/HANDOFF.md","docs/spec/mistakes-ledger.md"}
assert not g("ls-files","--others","--exclude-standard")
assert g("show",o.head+":tests/unit/service/test_default_ca_native_controls.py")==o.repo.joinpath("tests/unit/service/test_default_ca_native_controls.py").read_bytes()
t=ast.parse(o.repo.joinpath("tests/unit/service/default_ca_native_controls.py").read_bytes());n=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=="run_controls");assert not any(isinstance(z,ast.Attribute) and z.attr=="modules" for z in ast.walk(n))
