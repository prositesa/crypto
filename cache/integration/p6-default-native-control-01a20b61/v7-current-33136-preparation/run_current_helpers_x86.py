"""One original receipted Linux helper diagnostic; no native or phase authority."""
from __future__ import annotations
import importlib.util
import json
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace
C=Path("C:/Users/NSDAA/CRYPTO")
A=Path(__file__).resolve().parent
HEAD="33136aab3f86001f19f55d2a451760b37acb85ef"
LABEL="DIAG-P6-CORE-PORTAL-CURRENT-33136-X86-B-20261125"
PARENT=C/".cache/integration/frozen"
PREP=PARENT/"PREP-P6-CORE-PORTAL-33136-V7-20261125"
FROZEN=PARENT/LABEL
O=A/"x86"
spec=importlib.util.spec_from_file_location("p6_v7_original_qualify",C/"_wf/claude-85437152/qualify.py")
assert spec and spec.loader
q=importlib.util.module_from_spec(spec);sys.modules[spec.name]=q;spec.loader.exec_module(q)
facts=json.loads((A/"X86-INPUT-PREFLIGHT.json").read_bytes());selectors=facts["selectors"]
if PREP.exists() or FROZEN.exists() or O.exists():raise RuntimeError("Fresh owned preparation and diagnostic paths required")
O.mkdir()
PARENT.mkdir(parents=True,exist_ok=True)
q.receipt.git(C,"worktree","add","--detach",str(PREP),HEAD)
prepared=q.receipt.ident(PREP)
assert prepared["detached"] and prepared["head"]==HEAD and not prepared["status_porcelain"]
q.receipt.write_json(A/"PREPARED-SOURCE.json",{"owner":"/root/p6_current_native_binding","source":str(PREP),"before":prepared,"purpose":"Immutable prepared native source; no job started by this leaf","native_or_phase_accepted":False})
q.receipt.git(C,"worktree","add","--detach",str(FROZEN),HEAD)
before=q.receipt.ident(FROZEN)
assert before["head"]==HEAD and before["detached"] and not before["status_porcelain"]
command=["pytest","--leg","B","--label",LABEL,"--",*selectors]
q.receipt.write_json(O/"INPUT.json",{"source_head":HEAD,"source":str(FROZEN),"before":before,"selectors":selectors,"command":command,"diagnostic":True,"native":False,"phase_accepted":False})
primary=None
terminal=False
result={"head":HEAD,"label":LABEL,"selectors":selectors,"scope":"DIAGNOSTIC_NOT_QUALIFYING","native_or_phase_or_full_qualification":False}
try:
 code,receipt=q.receipt.run_receipted(FROZEN,LABEL,command,diagnostic=True,expected=before)
 result.update(exit=code,receipt=receipt)
 terminal=q.terminal_summary(FROZEN,SimpleNamespace(target="x86",label=LABEL),receipt)
 summaries=list((FROZEN/".cache/linux-gate"/LABEL).glob("run-*/summary.json"))
 if len(summaries)!=1:raise RuntimeError("Exactly one original helper summary required")
 summary=json.loads(summaries[0].read_bytes());report=summary["steps"]["pytest-B"]["report"]
 result.update(verdict=summary["verdict"],outcomes=report["outcomes"],step_seconds=summary["steps"]["pytest-B"]["seconds"],archived_summary_member="linux-gate/"+str(summaries[0].relative_to(FROZEN/".cache/linux-gate"/LABEL)).replace("\\","/"),archived_receipt_member="receipts/"+LABEL+".json")
 result["clean_terminal"]=terminal and receipt["identity"]=="PROVEN_CLEAN_AND_UNCHANGED"
except BaseException as error:
 primary=error
 (O/"error.txt").write_text(traceback.format_exc(),encoding="utf-8")
 result.update(status="ERROR_PRESERVE_ORIGINAL",error_type=type(error).__name__)
finally:
 after=q.receipt.ident(FROZEN);clean=q.receipt.unchanged(before,after) and not after["status_porcelain"]
 result["after"]=after;result["source_clean_unchanged"]=clean
 q.receipt.write_json(O/"RESULT.json",result)
 archive,digest=q.archive_logs(O,FROZEN,LABEL)
 result.update(archive=str(archive),archive_sha256=digest)
 if terminal and clean:
  q.cleanup(FROZEN,PARENT,PREP,before);result["owned_x86_frozen_removed"]=True
 else:result["owned_x86_frozen_removed"]=False
 assert q.receipt.unchanged(prepared,q.receipt.ident(PREP))
 q.receipt.write_json(A/"X86-COMPONENT-RESULT.json",result)
 print(json.dumps({"head":HEAD,"status":"TERMINAL" if terminal else "HELD","exit":result.get("exit"),"outcomes":result.get("outcomes"),"archive_sha256":digest,"owned_x86_frozen_removed":result["owned_x86_frozen_removed"],"prepared_native_source_retained":str(PREP)}),flush=True)
if primary is not None:raise primary
raise SystemExit(result["exit"])
