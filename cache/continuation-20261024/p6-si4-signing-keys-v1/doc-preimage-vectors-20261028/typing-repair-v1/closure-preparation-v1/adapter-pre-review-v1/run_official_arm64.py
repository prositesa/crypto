import argparse,sys,traceback
from pathlib import Path
import importlib.util
_spec=importlib.util.spec_from_file_location("acceptance_common",Path(__file__).resolve().parent/"acceptance_common.py")
assert _spec and _spec.loader
_common=importlib.util.module_from_spec(_spec)
sys.modules[_spec.name]=_common
_spec.loader.exec_module(_common)
from acceptance_common import CONTROL,HERE,check_bundle,inspect_image,load_gate,release,result_identity,source_held,write
def run():
 release("official-ARM46")
 source_held()
 image=inspect_image("arm64")
 gate=load_gate()
 assert len(gate.ARM64_SPOT_TESTS)==46 and len(set(gate.ARM64_SPOT_TESTS))==46
 assert gate.ARM64_SPOT_TESTS[-1]=="tests/safebox/vault/test_atomic_batch.py"
 label=CONTROL["arm_label"]
 assert not (HERE/"arm-gate"/label).exists(),"NO_ARM_COHORT_REPLAY"
 run_dir=gate.new_run_directory(label,HERE/"arm-gate")
 # Same spec as official arm64_main, immutable local image ID instead of mutable tag.
 spec=gate.ContainerSpec(image=image,command=gate.inner_command("arm64"),platform="linux/arm64",mounts=(gate.source_mount(gate.ROOT),gate.Mount(target=gate.SCRATCH)),labels=gate._labels(label,"arm64"))
 outcomes=gate._run_parallel({"arm64":(spec,gate.ARM64_TIMEOUT_S)},run_dir)
 infra=gate._infra_problems(outcomes)
 summary={"source":CONTROL["source"],"archive_sha256":CONTROL["archive_sha256"],"judge_sha256":CONTROL["judge_sha256"],"ARM46":list(gate.ARM64_SPOT_TESTS),"mode":"official ARM inner; pip-check/runtime-dev-import/src-Ruff/spot; no skip permitted"}
 source_held()
 assert inspect_image("arm64")==image
 summary["source_and_image_before_after_held"]=True
 if infra:
  summary.update(verdict="INFRA",findings=infra);write(run_dir/"summary.json",summary);return gate.EXIT_INFRA
 outcome=outcomes["arm64"];result=outcome.result
 result_identity(result,"arm64")
 findings=gate.single_findings(result.get("steps",{}))
 if outcome.exit_code!=0: findings.append("nonzero ARM container exit")
 report=result.get("steps",{}).get(gate.SPOT_STEP,{}).get("report",{})
 if report.get("exit_status")!=0 or report.get("deselected")!=0 or report.get("failures") or report.get("skips"):findings.append("ARM strict complete spot report required")
 summary.update(actual_container=result,process_exit=outcome.exit_code,verdict="RED"if findings else"GREEN",findings=findings)
 write(run_dir/"summary.json",summary)
 print(summary["verdict"],report.get("outcomes"),flush=True)
 return gate.EXIT_RED if findings else gate.EXIT_GREEN
if __name__=="__main__":
 parser=argparse.ArgumentParser();parser.add_argument("--run",action="store_true");args=parser.parse_args()
 if not args.run:
  check_bundle();source_held();print("PREPARED_ONLY; --run requires exact ROOT release; official ARM46 not executed")
 else:
  try: sys.exit(run())
  except Exception as error:
   write(HERE/"arm-adapter-error.json",{"status":"UNQUALIFIED","source":CONTROL["source"],"error":type(error).__name__,"detail":str(error),"traceback":traceback.format_exc()});raise
