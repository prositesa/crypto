import argparse,sys,traceback
from pathlib import Path
import importlib.util
_spec=importlib.util.spec_from_file_location("acceptance_common",Path(__file__).resolve().parent/"acceptance_common.py")
assert _spec and _spec.loader
_common=importlib.util.module_from_spec(_spec)
sys.modules[_spec.name]=_common
_spec.loader.exec_module(_common)
from acceptance_common import CONTROL,HERE,check_bundle,inspect_image,load_gate,release,result_identity,source_held,tools_result,write
def run():
 release("full-A-B")
 source_held()
 image=inspect_image("amd64")
 gate=load_gate()
 retained=tools_result(gate)
 label=CONTROL["full_label"]
 assert not (HERE/"full-gate"/label).exists(),"NO_FULL_COHORT_REPLAY"
 run_dir=gate.new_run_directory(label,HERE/"full-gate")
 # Empty extra list is the official complete suite; no selector, -k, ignore, floor or waiver.
 jobs={f"pytest-{leg}":(gate.leg_spec(image,label,leg),gate.PYTEST_TIMEOUT_S)for leg in gate.LEGS}
 outcomes=gate._run_parallel(jobs,run_dir)
 summary={"source":CONTROL["source"],"archive_sha256":CONTROL["archive_sha256"],"files":CONTROL["files"],"judge_sha256":CONTROL["judge_sha256"],"mode":"official-full-A-B-reusing-actual-same-source-tools","reused_tools":CONTROL["retained_tools"],"run_directory":str(run_dir),"tools_rerun":False,"policy":"unchanged frozen official observe/compare; no exceptions/floor/skip changes"}
 infra=gate._infra_problems(outcomes)
 fresh={name:outcome.result for name,outcome in outcomes.items()if isinstance(outcome,gate.ContainerOutcome)and outcome.result is not None}
 summary["actual_containers"]=fresh
 summary["process_exits"]={name:outcome.exit_code for name,outcome in outcomes.items()if isinstance(outcome,gate.ContainerOutcome)}
 source_held()
 assert inspect_image("amd64")==image
 summary["source_and_image_before_after_held"]=True
 if infra:
  summary.update(verdict="INFRA",findings=infra);write(run_dir/"summary.json",summary);return gate.EXIT_INFRA
 for value in fresh.values(): result_identity(value,"amd64")
 combined={"tools":retained,**fresh}
 observed=gate.observe(combined)
 findings,notes=gate.compare(observed)
 findings += [name+": nonzero container exit" for name,code in summary["process_exits"].items()if code!=0]
 summary.update(verdict="RED" if findings else "GREEN",findings=findings,notes=notes,counts=gate._counts(combined))
 write(run_dir/"observed-results.json",gate.observed_results(observed,{"source":CONTROL["source"],"label":label}))
 write(run_dir/"failures.json",{"source":CONTROL["source"],"failures":gate.failure_evidence(observed)})
 write(run_dir/"summary.json",summary)
 print(summary["verdict"],summary["counts"],flush=True)
 return gate.EXIT_RED if findings else gate.EXIT_GREEN
if __name__=="__main__":
 parser=argparse.ArgumentParser();parser.add_argument("--run",action="store_true");args=parser.parse_args()
 if not args.run:
  check_bundle();source_held();print("PREPARED_ONLY; --run requires exact ROOT release; complete A/B not executed")
 else:
  try: sys.exit(run())
  except Exception as error:
   write(HERE/"full-adapter-error.json",{"status":"UNQUALIFIED","source":CONTROL["source"],"error":type(error).__name__,"detail":str(error),"traceback":traceback.format_exc()});raise
