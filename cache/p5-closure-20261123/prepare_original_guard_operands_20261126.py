"""Reuse the finite observer; retain original short-circuit values, no extra Clock read."""
from pathlib import Path
import ast, copy, hashlib, importlib.util, json, subprocess
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); C=Path('C:/Users/NSDAA/CRYPTO'); A=C/'.cache/integration/p5-continuity-20261124'; BASE='b13c6bedfc8d3365bee8bbddc3d10d3e26aacdba'; W=R/'.cache/p5-workers/original-guard-operands-20261126'; D=A/'original-guard-operands-20261126'; BR='codex/p5-original-guard-operands-20261126'; N='tests/unit/service/test_native_paper_fill_protection.py'; P='src/trader/sys/service/paper_financial_source.py'; S=A/'guard-finite-f934-20261125/core'
def mod(name,path):
 s=importlib.util.spec_from_file_location(name,path); o=importlib.util.module_from_spec(s); s.loader.exec_module(o); return o
g=mod('guard_operand_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py'); c=mod('guard_operand_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BASE and not g.git(R,'status','--porcelain'); assert (R/N).read_bytes()==(S/'fill.before.py').read_bytes(); observer=(S/'fill.candidate.py').read_bytes(); assert hashlib.sha256(observer).hexdigest()=='6bc533f0b31cd970f14e32a50194c9e95ac872e29446ab35417d0ef89a895039'
D.mkdir(exist_ok=False); assert not W.exists(); before=(R/P).read_bytes(); text=before.decode('utf-8')
old='''        operation.phase.task is not task
        or operation.phase.revoked
        or operation.caller.done()
        or operation.caller.cancelling()
        or origin.clock.monotonic_ns() >= operation.deadline_ns
        or not venue._lock.locked()'''
new='''        (_p5_guard_0 := operation.phase.task is not task)
        or (_p5_guard_1 := operation.phase.revoked)
        or (_p5_guard_2 := operation.caller.done())
        or (_p5_guard_3 := operation.caller.cancelling())
        or (
            _p5_guard_4 := (_p5_guard_mono := origin.clock.monotonic_ns())
            >= (_p5_guard_deadline := operation.deadline_ns)
        )
        or (_p5_guard_5 := not venue._lock.locked())'''
assert text.count(old)==1; text=text.replace(old,new)
probe=observer.decode('utf-8'); anchor='''                    row["phase_task_matches"] = operation.phase.task is actual_task'''
insert='''                    labels = (
                        "phase_task_mismatch", "phase_revoked", "caller_done",
                        "caller_cancelling", "deadline_expired", "venue_unlocked",
                    )
                    original = {
                        label: values.get(f"_p5_guard_{index}")
                        for index, label in enumerate(labels)
                    }
                    row["original_guard_operands"] = original
                    row["original_clock_read_mono_ns"] = values.get("_p5_guard_mono")
                    row["original_deadline_ns"] = values.get("_p5_guard_deadline")
                    failed = next((label for label in labels if original[label]), None)
                    if failed is not None:
                        row["original_failed_operand"] = failed
                        row["sampling"] = "EXACT_ORIGINAL_SHORT_CIRCUIT_EVALUATIONS"
                    # Values are original branch reads, not one atomic state snapshot.
                    row["sampling_atomic"] = False
'''
assert probe.count(anchor)==1; probe=probe.replace(anchor,insert+anchor)
pending={P:text.encode(),N:probe.encode()}
for name,data in list(pending.items()):
 p=subprocess.run([str(C/'.venv/Scripts/python.exe'),'-I','-m','ruff','format','--stdin-filename',name,'-'],input=data,capture_output=True,check=True); pending[name]=p.stdout
class Inverse(ast.NodeTransformer):
 count=0
 def visit_NamedExpr(self,node):
  assert isinstance(node.target,ast.Name) and node.target.id.startswith('_p5_guard_'); self.count+=1; return self.visit(node.value)
tree=ast.parse(pending[P]); original_tree=ast.parse(before)
# Only the newly inserted assignments are erased, including the original clock/comparand.
fn=next(x for x in ast.walk(tree) if isinstance(x,ast.FunctionDef) and x.name=='_economic_operation_current'); original_fn=next(x for x in ast.walk(original_tree) if isinstance(x,ast.FunctionDef) and x.name=='_economic_operation_current'); inverse=Inverse(); fixed=inverse.visit(fn); assert inverse.count==8 and ast.dump(fixed,include_attributes=False)==ast.dump(original_fn,include_attributes=False)
others=lambda t:{x.name:ast.dump(x,include_attributes=False) for x in t.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and x.name!='_economic_operation_current'}
assert others(tree)==others(original_tree)
oldtest=ast.parse(observer); newtest=ast.parse(pending[N]); defs=lambda t:{x.name:ast.dump(x,include_attributes=False) for x in t.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and x.name!='_FiniteDiagnostic'}; assert defs(oldtest)==defs(newtest)
oldcls=next(x for x in oldtest.body if isinstance(x,ast.ClassDef) and x.name=='_FiniteDiagnostic'); newcls=next(x for x in newtest.body if isinstance(x,ast.ClassDef) and x.name=='_FiniteDiagnostic'); methods=lambda x:{v.name:ast.dump(v,include_attributes=False) for v in x.body if isinstance(v,(ast.FunctionDef,ast.AsyncFunctionDef)) and v.name!='_economic_after_failure'}; assert methods(oldcls)==methods(newcls)
g.runner(['git','-C',str(R),'worktree','add','-b',BR,str(W),BASE])
for name,data in pending.items():(W/name).write_bytes(data)
for label,values in [('before',{P:before,N:(R/N).read_bytes()}),('candidate',pending)]:
 for name,data in values.items():
  p=D/label/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(data)
note='Existing finite observer6bc is reused with its unchanged monitor/cap/lifecycle and unit77b04. Only original six short-circuit operand VALUES plus original Clock read and deadline comparand are stored in local named expressions. No condition/order/Clock call/deadline/permission/success path changes: erase8 assignments -> exact original function AST; all other production definitions held. Failure-only existing observer reads these traceback locals; original failed operand is exact evaluated truth, while entire state is NOT an atomic snapshot. Old non-atomic postfailure samples remain distinct and do not prove cause. Original permanent Fill/5s6s assertions unchanged; no new test/framework/unit replay. Diagnostic only, NEVER MERGE or phase acceptance.'
for rel in ['docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md']:
 p=W/rel; p.write_text(p.read_text(encoding='utf-8')+'\n\nD-P5-ORIGINAL-GUARD-OPERANDS-20261126: '+note+'\n',encoding='utf-8',newline='\n')
c.pipeline(W,'test: retain original guard operand values in isolated diagnostic',[P,N,'docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md'],None,g.runner,expected_head=BASE)
head=g.git(W,'rev-parse','HEAD'); proof={'base':BASE,'head':head,'source':str(W),'clean':not g.git(W,'status','--porcelain'),'paths':[{'path':n,'sha256':hashlib.sha256(b).hexdigest()} for n,b in pending.items()],'test_sha256':hashlib.sha256(pending[N]).hexdigest(),'original_guard_inverse_AST_exact':True,'clock_reads_added':0,'condition_order_held':True,'monitor_and_lifecycle_unit_held':True,'unit_replayed':False,'qualifying':False,'never_merge':True}; (D/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n'); g.runner(['git','-C',str(W),'push','origin','HEAD:'+BR]); print(json.dumps(proof))
