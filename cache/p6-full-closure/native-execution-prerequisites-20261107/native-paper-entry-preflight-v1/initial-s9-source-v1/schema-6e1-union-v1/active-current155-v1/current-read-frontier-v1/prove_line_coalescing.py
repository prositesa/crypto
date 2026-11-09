from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer');Q=Path(__file__).parent
BASE='fe4ac993990a9b3d3ad06d5792086bd7ca7ca1f8';TEST='tests/unit/service/test_native_paper_initial_state.py'
def git(*args):return subprocess.check_output(['git',*args],cwd=W)
oldb=git('show',BASE+':'+TEST);newb=(W/TEST).read_bytes()
(Q/'BEFORE_LINE_COALESCING_TEST.py').write_bytes(oldb)
(Q/'LINE_COALESCING_ONLY.patch').write_bytes(git('diff',BASE,'--',TEST))
old,new=ast.parse(oldb.decode('utf-8')),ast.parse(newb.decode('utf-8'))
named=lambda t:{n.name:n for n in t.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
bn,an=named(old),named(new);assert bn.keys()==an.keys()
changed=[n for n in bn if ast.dump(bn[n])!=ast.dump(an[n])]
assert changed==['_CurrentReadObservation','observe_original_current_read_failure'],changed
norm=copy.deepcopy(new)
norm.body=[copy.deepcopy(bn[n.name]) if getattr(n,'name','') in changed else n for n in norm.body]
assert ast.dump(norm)==ast.dump(old),'WHOLEmoduleinverseexcept2observernodes'
class_old,class_new=bn['_CurrentReadObservation'],an['_CurrentReadObservation']
oldfields=[ast.unparse(n) for n in class_old.body];newfields=[ast.unparse(n) for n in class_new.body]
assert newfields[:len(oldfields)]==oldfields
assert newfields[len(oldfields):]==['repeated_lines: int = 0','repeats_capped: bool = False','line_correlation_unknown: bool = False']
ob,nb=bn['observe_original_current_read_failure'],an['observe_original_current_read_failure']
nested=lambda f:{n.name:n for n in f.body if isinstance(n,ast.FunctionDef)}
assert ast.dump(nested(ob)['root_returned'])==ast.dump(nested(nb)['root_returned'])
callbacks=lambda t:[ast.dump(n) for n in ast.walk(t) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in {'register_callback','set_local_events','free_tool_id','use_tool_id'}]
assert callbacks(ob)==callbacks(nb),'fixed2originalCode localmasks/retirement unchanged'
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='_capture_root' for n in ast.walk(nb))
assert not git('diff','--name-only',BASE,'--','src').strip()
assert ast.dump(bn['test_genuine_fresh_s9_active_full_and_current_native_paper_market'])==ast.dump(an['test_genuine_fresh_s9_active_full_and_current_native_paper_market'])
root_source=ast.parse((W/'src/trader/risk/native_paper.py').read_text(encoding='utf-8'))
cls=next(n for n in root_source.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperWork');check=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='check');guard=next(n for n in check.body if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp))
assert [n.lineno-check.lineno for n in guard.test.values]==[5,6,7,8,9,10,11,12,13,15]
assert guard.body[0].lineno-check.lineno==17
record={'grade':'DIAGNOSTIC_COUNTER_FIX_ONLY_SOURCE_NATIVE_UNRUN','before_native_source':BASE,'claim':'47eeb786713487851465d0ed946f8beb74f16834','test_sha256':hashlib.sha256(newb).hexdigest(),'patch_sha256':hashlib.sha256((Q/'LINE_COALESCING_ONLY.patch').read_bytes()).hexdigest(),'whole_module_AST_inverse':'EXACT restoreonly2already-new observernodes; ALLimports/old7/newACTIVEbody/everyoracle/defaultfixture/schedule/budgets unchanged','changed_nodes':changed,'existing_root_return_callback':'WHOLE_AST_EXACTFE4 actualdirectcaller/originalvalue vsstoredexpected comparison; no extraRootreads/getters/frame-object retention','mechanism_delta':'Per-calluniqueclauselines +saturatingrepeats256, pathclassificationUNKNOWN independently; callcap64/eventcap256 unchangedseparateflags. Exactoriginalfailedframe/lifetime/directRootreturn scalars preserved irrespectiveunclassifiedpath/tracecoverage; globalmissing/capUNKNOWN notcause. Staleframeidrecordremovedifcallcapexceeded. Sameerrorbare-raise/toolretirement/localmasksexact.','guard_lines':'sameoriginalrelative[5..13,15],raise17 verifiedstatic','actualbefore':'FE4actualRED1/CLEAN72.38s/overflowUNKNOWN,4starts9events/no oldRootpredicateinference; ACTUAL_FE4_UNKNOWN_RESULT.json6bc51751 retained','HOST_source_causal':'4387876f exactguardAST healthy11visits fromrootline1292revisit triggersoldcap10; not nativeRootcause','HOST_fixedmechanism':'95642629 exactnewobserverAST healthyduplicate+followingerror nooverflow and nonprefixpathUNKNOWN stillpreservesexactrootreturn/lifetimeflags/sameerror; HOST3.14.6_DATAonly notnativeauthority','static':'ruff/check/format/mypy1GREEN taskMYPYPATH','AGENTS':'existinglesson60 append3lines LINErepeat/coalesce/separatecaps/provedscalarfacts; no newnumber','native':'UNRUN failedONEonlyRoot/currentPG/samedeltareview; no productfix/Root-lifetime-task-budgetrelaxation/noold7-104replay','selector':TEST+'::test_genuine_fresh_s9_active_full_and_current_native_paper_market','preparation_failure':'artifactparser initiallyincluded escapedsummary JSON; refusedBEFOREHF/sourcewrite, exactrawmarkerfilter fixed; no dependentreadiness/native'}
p=Q/'LINE_COALESCING_SOURCE_PROOF.json';p.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'proof_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'test_sha256':record['test_sha256'],'whole_inverse':'EXACT2observernodesonly','products':'EXACTFE4/107'}))
