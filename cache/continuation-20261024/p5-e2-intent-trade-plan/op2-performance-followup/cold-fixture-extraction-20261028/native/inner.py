"""Correctness only; A includes Pfile7, B excludes Pfile for separate reviewed cold timing."""
import hashlib,importlib.util,json,subprocess,sys
from pathlib import Path
control=Path("/cold-control");out=Path("/cold-evidence");leg=sys.argv[1]
spec=importlib.util.spec_from_file_location("cold_fixture_official_gate",Path("/src/scripts/linux_gate.py"));gate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gate;spec.loader.exec_module(gate)
selectors=json.loads((control/"selectors.json").read_text(encoding="utf-8"))
result={"leg":leg,"status":"RUNNING","timing_credit":0}
if leg=="A":
 command=[gate.VENV_PYTHON,"-I",str(control/"verify_factories.py")]
 with (out/"fixture-equivalence.log").open("wb") as log: done=subprocess.run(command,cwd="/work",env=gate.child_environment(gate.LEG_ENVIRONMENTS[leg]),stdout=log,stderr=subprocess.STDOUT,check=False)
 result["fixture_equivalence_exit"]=done.returncode
 if done.returncode:
  result["status"]="FIXTURE_EQUIVALENCE_RED";(out/"native-result.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");raise SystemExit(done.returncode)
else:selectors=selectors[1:]
command=gate.leg_command(str(out/"pytest-official.json"),["--hypothesis-profile=dev","--hypothesis-show-statistics",*selectors])
with (out/"pytest.log").open("wb") as log:done=subprocess.run(command,cwd="/work",env=gate.child_environment(gate.LEG_ENVIRONMENTS[leg]),stdout=log,stderr=subprocess.STDOUT,check=False)
result.update(pytest_exit=done.returncode,selectors=selectors,official_report=json.loads((out/"pytest-official.json").read_text(encoding="utf-8")) if (out/"pytest-official.json").is_file() else None,status="CORRECTNESS_ONLY_GREEN" if done.returncode==0 else "PYTEST_RED")
(out/"native-result.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");print(json.dumps(result),flush=True);raise SystemExit(done.returncode)
