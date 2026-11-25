"""One original Linux x86 Gate DIAG of only real own-FD/PID mechanisms."""
import hashlib,importlib.util,json,sys
from pathlib import Path
C=Path(r"C:/Users/NSDAA/CRYPTO");A=Path(__file__).resolve().parent;SOURCE=C/".claude/worktrees/p6-core-portal-host-import-01a20b61";H="66488808ed24257d6cdec9c03cad1c82d576f023";L="DIAG-P6-E694-PRECHECK-DIAGNOSTIC-6648-X86-20261125"
spec=importlib.util.spec_from_file_location("p6_custody_control_original_qualify",C/"_wf/claude-85437152/qualify.py");assert spec and spec.loader
q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
before=q.receipt.ident(SOURCE);assert before["head"]==H and not before["status_porcelain"]
output=A/"linux-controls";output.mkdir(exist_ok=False);parent=C/".cache/integration/frozen";frozen=parent/L;assert not q.receipt.present(frozen)
q.receipt.git(C,"worktree","add","--detach",str(frozen),H)
fixture=frozen/".cache/p6-custody-workflow";fixture.mkdir(parents=True,exist_ok=False)
pins={}
for name in ("diagnostic_selfcheck.py","projection_selfcheck.py","native_disposition.py","native_readonly_probe.py","actual-root-facts.json"):
 raw=(A/name).read_bytes();(fixture/name).write_bytes(raw);pins[name]=hashlib.sha256(raw).hexdigest()
actual=q.receipt.ident(frozen);assert actual["head"]==H and actual["detached"] and not actual["status_porcelain"]
args=["run","--label",L,"--","/opt/venv/bin/python","-I","-B","/src/.cache/p6-custody-workflow/diagnostic_selfcheck.py"]
q.receipt.write_json(output/"COMMAND.json",{"label":L,"head":H,"source":str(SOURCE),"frozen":str(frozen),"before":actual,"argv":[str(sys.executable),"-I","scripts/linux_gate.py",*args],"explicit_workflow_CACHE_files":pins,"scope":"WORKFLOW_MECHANICS_NO_PRODUCT_IMPORT_NO_NATIVE_PROFILE_NO_CENSUS_NO_SSH","tracked_source_delta":[]})
code,receipt=q.receipt.run_receipted(frozen,L,args,diagnostic=True,expected=actual)
q.receipt.write_json(output/"RESULT.json",{"head":H,"label":L,"exit":code,"receipt":receipt,"workflow_only":True,"native_or_phase":False})
print(json.dumps({"label":L,"exit":code,"identity":receipt["identity"],"workflow_only":True}));raise SystemExit(code)
