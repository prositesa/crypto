"""M21 causal metadata only. No arguments/secret locals/foreign message text are recorded."""
import hashlib,json,sys
from pathlib import Path
import pytest
pytest_plugins=("strict_plugin",)
WORK=Path("/work")
STATE={"phases":[],"events":[],"observer_errors":[]}
OUTPUT=None
PHASE=None
EXPECTED={}
POLICY=None
HASHES={}
OWNER={}
NEXT_OWNER=0
MAX_EVENTS=256
def pytest_addoption(parser):
 parser.addoption("--si4-probe-telemetry",default=None)
 parser.addoption("--si4-probe-phase",default=None)
def pytest_configure(config):
 global OUTPUT,PHASE,EXPECTED,POLICY
 value=config.getoption("si4_probe_telemetry");OUTPUT=Path(value)if value else None
 PHASE=config.getoption("si4_probe_phase")
 if PHASE not in {"pristine","mutant","restored"}:raise ValueError("exact diagnostic phase required")
 POLICY=json.loads(Path("/si4-control/probe-policy.json").read_text(encoding="utf-8"))
 manifest=json.loads(Path("/si4-archive/manifest.json").read_text(encoding="utf-8"))
 EXPECTED=dict(manifest["files"])
 if PHASE=="mutant":EXPECTED[POLICY["candidate"]["source_path"]]=POLICY["candidate"]["mutant_source_sha256"]
 STATE["phase"]=PHASE
def frame_fact(frame,line=None):
 filename=Path(frame.f_code.co_filename)
 if not filename.is_absolute():return None
 path=filename.resolve()
 if not path.is_relative_to(WORK):return None
 relative=path.relative_to(WORK).as_posix()
 expected=EXPECTED.get(relative)
 if expected is None:return {"path":relative,"function":frame.f_code.co_qualname,"line":line or frame.f_lineno,"file_sha256":None,"matches_expected_trial_source":False}
 if relative not in HASHES:HASHES[relative]=hashlib.sha256(path.read_bytes()).hexdigest()
 return {"path":relative,"function":frame.f_code.co_qualname,"line":line or frame.f_lineno,"file_sha256":HASHES[relative],"matches_expected_trial_source":HASHES[relative]==expected}
def owning_call(frame):
 current=frame
 while current is not None:
  if id(current)in OWNER:return OWNER[id(current)]
  current=current.f_back
 return None
def public_outcome(value):
 # Only closed structural flags from the pinned native _ReplaceOutcome may be read.
 if type(value).__name__!="_ReplaceOutcome"or type(value).__module__!="trader_safebox.vault.filevault":return {"shape_matches_expected":False}
 allowed={"primary":{"NOT_ATTEMPTED","ATTEMPTED_UNKNOWN","REPLACE_RETURNED"},"previous":{"NOT_ATTEMPTED","ATTEMPTED_UNKNOWN","REPLACE_RETURNED"},"barrier":{"NOT_ATTEMPTED","PREVIOUS_FSYNC_RETURNED","PRIMARY_FSYNC_RETURNED"},"reason":{"OK","PERMISSIONS","STORAGE","SHAPE"}}
 result={"shape_matches_expected":True}
 for name,values in allowed.items():
  actual=getattr(value,name)
  if type(actual)is str and actual in values:result[name]=actual
  else:result[name]="<unexpected-closed-flag>";result["shape_matches_expected"]=False
 actual=getattr(value,"cleanup_failed");result["cleanup_failed"]=actual if type(actual)is bool else None
 if type(actual)is not bool:result["shape_matches_expected"]=False
 return result
def observe(frame,event,value):
 global NEXT_OWNER
 try:
  if event not in {"call","return"}or frame.f_code.co_name not in POLICY["telemetry_scope"]["functions"]:return
  fact=frame_fact(frame)
  if fact is None or fact["path"]!=POLICY["telemetry_scope"]["source_file"]:return
  if len(STATE["events"])>=MAX_EVENTS:
   if "event bound exceeded"not in STATE["observer_errors"]:STATE["observer_errors"].append("event bound exceeded")
   return
  if event=="call"and frame.f_code.co_name=="_perform_owner":
   NEXT_OWNER+=1;OWNER[id(frame)]=NEXT_OWNER
  record={"event":event,"owner_call":owning_call(frame),"source":fact}
  if event=="return"and frame.f_code.co_name=="_replace_complete_at":record["public_outcome"]=public_outcome(value)
  if event=="return"and frame.f_code.co_name=="_write_preflight":record["public_boolean"]=value if type(value)is bool else None
  STATE["events"].append(record)
  if event=="return"and frame.f_code.co_name=="_perform_owner":OWNER.pop(id(frame),None)
 except BaseException as error:
  STATE["observer_errors"].append(type(error).__name__)
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
 previous=sys.getprofile()
 if previous is not None:raise ValueError("preexisting profiler not permitted in isolated diagnostic")
 sys.setprofile(observe)
 try:yield
 finally:
  if sys.getprofile()is not observe:STATE["observer_errors"].append("observer unexpectedly replaced")
  sys.setprofile(previous);OWNER.clear()
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item,call):
 outcome=yield
 report=outcome.get_result()
 record={"id":item.nodeid,"phase":report.when,"outcome":report.outcome}
 if call.excinfo is not None:
  exception=call.excinfo.value;kind=type(exception)
  record["exception_type"]=kind.__module__+"."+kind.__name__
  prediction=POLICY["fixed_exception_prediction"]
  predicted=kind.__module__==prediction["module"]and kind.__name__==prediction["type"]
  record["is_predicted_fixed_exception"]=predicted
  # Fixed safe equality only; foreign exception text is not retained.
  record["message_matches_prediction"]=bool(predicted and str(exception)==prediction["message"])
  record["context_is_none"]=exception.__context__ is None
  frames=[];trace=exception.__traceback__
  while trace is not None:
   fact=frame_fact(trace.tb_frame,trace.tb_lineno)
   if fact is not None:frames.append(fact)
   trace=trace.tb_next
  record["project_traceback"]=frames
 STATE["phases"].append(record)
def pytest_sessionfinish(session,exitstatus):
 del session
 if OUTPUT is not None:
  OUTPUT.write_text(json.dumps({**STATE,"exit_status":int(exitstatus)},indent=2)+"\n",encoding="utf-8")
