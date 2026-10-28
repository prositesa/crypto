import argparse,sys,traceback
from pathlib import Path
import importlib.util
_spec=importlib.util.spec_from_file_location("acceptance_common",Path(__file__).resolve().parent/"acceptance_common.py")
assert _spec and _spec.loader
_common=importlib.util.module_from_spec(_spec)
sys.modules[_spec.name]=_common
_spec.loader.exec_module(_common)
from acceptance_common import CONTROL,HERE,canonical_summary,capture_binding,check_bundle,finish_binding,inspect_image,load_gate,result_identity,source_held,tools_result,write
def run():
 binding_before,authority=capture_binding("full-A-B")
 source_held()
 image=inspect_image("amd64")
 gate=load_gate()
 retained=tools_result(gate)
 label=CONTROL["full_label"]
 assert not (HERE/"full-gate"/label).exists(),"NO_FULL_COHORT_REPLAY"
 run_dir=gate.new_run_directory(label,HERE/"full-gate")
 # Empty extra list is the official complete suite; no selector, -k, ignore, floor or waiver.
 jobs={f"pytest-{leg}":(gate.leg_spec(image,label,leg),gate.PYTEST_TIMEOUT_S)for leg in gate.LEGS}
 try:
  outcomes=gate._run_parallel(jobs,run_dir)
 finally:
  binding_after=finish_binding("full-A-B",binding_before,authority)
 infra=gate._infra_problems(outcomes)
 fresh={name:outcome.result for name,outcome in outcomes.items()if isinstance(outcome,gate.ContainerOutcome)and outcome.result is not None}
 combined={"tools":retained,**fresh}
 summary=canonical_summary(gate,label,run_dir,image,combined)
 summary.update(source=CONTROL["source"],archive_sha256=CONTROL["archive_sha256"],files=CONTROL["files"],judge_sha256=CONTROL["judge_sha256"],mode="official-full-A-B-reusing-actual-same-source-tools",reused_tools=CONTROL["retained_tools"],actual_raw_results=combined,tools_rerun=False,binding_before=binding_before,binding_after=binding_after,binding_bytes_held=True,root_release=authority,process_exits={name:outcome.exit_code for name,outcome in outcomes.items()if isinstance(outcome,gate.ContainerOutcome)})
 source_held()
 assert inspect_image("amd64")==image
 summary["source_and_image_before_after_held"]=True
 if infra:
  summary.update(verdict="INFRA",findings=infra);write(run_dir/"summary.json",summary);return gate.EXIT_INFRA
 for value in fresh.values():result_identity(value,"amd64")
 observed=gate.observe(combined)
 findings,notes=gate.compare(observed)
 findings += [name+": nonzero container exit"for name,code in summary["process_exits"].items()if code!=0]
 summary.update(verdict="RED"if findings else"GREEN",findings=findings,notes=notes)
 about={"label":label,"run":run_dir.name,"head":CONTROL["source"]}
 write(run_dir/"observed-results.json",gate.observed_results(observed,about))
 write(run_dir/"failures.json",{**about,"failures":gate.failure_evidence(observed)})
 write(run_dir/"summary.json",summary)
 print(summary["verdict"],summary["counts"],flush=True)
 return gate.EXIT_RED if findings else gate.EXIT_GREEN
if __name__=="__main__":
 parser=argparse.ArgumentParser();parser.add_argument("--run",action="store_true");args=parser.parse_args()
 if not args.run:
  check_bundle();source_held();print("PREPARED_ONLY; --run requires exact ROOT release; complete A/B not executed")
 else:
  try:sys.exit(run())
  except Exception as error:
   write(HERE/"full-adapter-error.json",{"status":"UNQUALIFIED","source":CONTROL["source"],"error":type(error).__name__,"detail":str(error),"traceback":traceback.format_exc()});raise
