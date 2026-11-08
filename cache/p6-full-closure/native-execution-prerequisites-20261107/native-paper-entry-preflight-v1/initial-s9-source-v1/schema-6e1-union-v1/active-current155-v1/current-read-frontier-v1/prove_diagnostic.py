from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer');Q=Path(__file__).parent
BASE='107ecadb28527d1484d083fe0ec6e4ff4c544c40';TEST='tests/unit/service/test_native_paper_initial_state.py'
def git(*args):return subprocess.check_output(['git',*args],cwd=W)
oldb=git('show',BASE+':'+TEST);newb=(W/TEST).read_bytes()
(Q/'BEFORE_DIAGNOSTIC_TEST.py').write_bytes(oldb)
(Q/'DIAGNOSTIC_ONLY.patch').write_bytes(git('diff',BASE,'--',TEST))
old,new=ast.parse(oldb.decode('utf-8')),ast.parse(newb.decode('utf-8'))
named=lambda t:{n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
bn,an=named(old),named(new)
added=sorted(an.keys()-bn.keys())
assert added==['_CurrentReadObservation','_read_lifetime_flags','observe_original_current_read_failure']
changed=[n for n in bn if ast.dump(bn[n])!=ast.dump(an[n])]
assert changed==['test_genuine_fresh_s9_active_full_and_current_native_paper_market'],changed
norm=copy.deepcopy(new)
class Unwrap(ast.NodeTransformer):
    count=0
    def visit_With(self,node):
        self.generic_visit(node);kept=[]
        for item in node.items:
            if isinstance(item.context_expr,ast.Call) and isinstance(item.context_expr.func,ast.Name) and item.context_expr.func.id=='observe_original_current_read_failure':
                assert not item.context_expr.args and not item.context_expr.keywords and item.optional_vars is None
                self.count+=1
            else:kept.append(item)
        node.items=kept
        return node if kept else node.body
un=Unwrap();norm=un.visit(norm)
assert un.count==1
norm.body=[n for n in norm.body if not isinstance(n,(ast.Import,ast.ImportFrom)) and getattr(n,'name','') not in added]
baseline=copy.deepcopy(old);baseline.body=[n for n in baseline.body if not isinstance(n,(ast.Import,ast.ImportFrom))]
assert ast.dump(norm)==ast.dump(baseline),'WHOLEoriginalmoduleinverse'
assert not git('diff','--name-only',BASE,'--','src').strip()
bindings=lambda t:{(n.module if isinstance(n,ast.ImportFrom) else None,n.level if isinstance(n,ast.ImportFrom) else 0,a.name,a.asname) for n in t.body if isinstance(n,(ast.Import,ast.ImportFrom)) for a in n.names}
assert bindings(old)<=bindings(new)
source=ast.parse((W/'src/trader/risk/native_paper.py').read_text(encoding='utf-8'))
c=next(n for n in source.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperWork')
check=next(n for n in c.body if isinstance(n,ast.FunctionDef) and n.name=='check')
guard=next(n for n in check.body if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp))
assert [n.lineno-check.lineno for n in guard.test.values]==[5,6,7,8,9,10,11,12,13,15]
assert guard.body[0].lineno-check.lineno==17
for call in ast.walk(new):
    if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=='parametrize':
        names=ast.literal_eval(call.args[0]);names=[x.strip() for x in names.split(',')] if isinstance(names,str) else names
        assert 'request' not in names
result={'grade':'DIAGNOSTIC_SOURCE_PREPARATION_ONLY_NATIVE_UNRUN','base_actualRED':BASE,'claim':git('rev-parse','HEAD').decode().strip(),'test_sha256':hashlib.sha256(newb).hexdigest(),'patch_sha256':hashlib.sha256((Q/'DIAGNOSTIC_ONLY.patch').read_bytes()).hexdigest(),'whole_module_AST_inverse':'EXACT remove3newnodes/newimports+ONEwithitem aroundunchangedfinalcurrent_read; everyoriginalACTIVEoracle/defaultfixture/old7body/schedule/budgets preserved','original_named_nodes_exact_exceptwrappingfinalread':[n for n in bn if n not in changed],'added_nodes':added,'all_product_src':'BYTE_EXACT107 no Runtime/native_paper/UID/Rootunion5a2 edit','added_imports':sorted(bindings(new)-bindings(old),key=str),'fixed_original_CodeObjects':'NativePaperWork.check START/LINE +NativePaperRiskRepository._capture_root RETURN localonly; actualdirectcallercheck; exactguardrelativeoffsets[5,6,7,8,9,10,11,12,13,15]/raise17 provenAST','actual_original_return_measure':'Callback uses actualvalue returnedtooriginalcheck, boolidentityagainstwork._before/accounted only; no ownerRoot recapture, noRoot/frame/object retained or printed; 8rootcomponentbools, 8lifetimebools+caller/taskinapplicable atoriginalraise, 64calls/256scalareventcap; correlatedsamecode/thread/ephemeralframeid+exactexception orUNKNOWN','no_acceptance':'Diagnostic preserves sameerrorbare-raise beforecleanup; no guards/values/clock/horizons changed, no nativefailingpredicate inferredbeforeactualevents','source_checks':'ruff/check/format/mypy1GREEN; initialnewdiagnostic191charliteralE501 preserved/fixedbeforecommit,no native','metadata_probe':'STDLIB_DIRECT_RETURN_CORRELATION.json1cc8b96048a5bb8078e725fba65c28e25d22a72806d93f5434b3f2572eb46a61 HOST3.14.6 only, native3.14.8 stillUNRUN','literal_selector':TEST+'::test_genuine_fresh_s9_active_full_and_current_native_paper_market','reserved_request':'ABSENT','next':'freeze/currentPG/sameRootsource review thenfailedONEonly/Rootnative; noold7/104replay'}
p=Q/'DIAGNOSTIC_SOURCE_PROOF.json';p.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'proof_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'test_sha256':result['test_sha256'],'whole_inverse':'EXACT','products':'EXACT107'}))
