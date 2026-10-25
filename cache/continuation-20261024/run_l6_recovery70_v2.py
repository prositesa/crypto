from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");base=root/".cache/continuation-20261024"
cli=base/"linux-runtime-reconciliation/l6-recovery-cli-candidate/v1/source-ready.json"
owner=base/"linux-runtime-reconciliation/reinitialize-owner-candidate/proof/native-selection-proposed.json"
assert hashlib.sha256(cli.read_bytes()).hexdigest()=="8c3e0f5ff388f00d535105d8f50078685532abf99b7aa051be8125a871d991f5"
assert hashlib.sha256(owner.read_bytes()).hexdigest()=="befea3a13baa6527839c1f98df328938bf4888781a7a9359a8719200de46e625"
a=json.loads(cli.read_text())["native_plan"];b=json.loads(owner.read_text())
def selectors(plan):
    return [x if isinstance(x,str) else x["selector"] for x in plan["selectors"]]
assert b["static_expected_cases"]==43
selected=selectors(a)+[x["node"] for x in b["tests"]];assert len(selected)==len(set(selected))
archive=base/"linux-archives/L6-RECOVERY-SOURCE"
record={"base_source":"d7a2ad00fd53f7ae08c7cd144cb8afc7a5e18158","CLI_expected":27,"owner_expected":43,"actual_count_from_native_only":True,"selectors":selected,"no_oldcohort_replay":True,"selection_authority":{"CLI":hashlib.sha256(cli.read_bytes()).hexdigest(),"owner":hashlib.sha256(owner.read_bytes()).hexdigest()}}
p=archive/"recovery-selection.json";assert not p.exists();p.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"selectors":len(selected),"expected_not_actual":70}),flush=True)
raise SystemExit(subprocess.run([r"C:/Python314/python.exe","-I",str(base/"run_pinned_linux.py"),str(archive),"L6-RECOVERY70",*selected],cwd=root).returncode)