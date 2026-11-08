import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-issuer'
A=Path(__file__).parent/'active-current155-v1'
BASE='cc9baff5aa135a9a0403d09f28178ef29b1e98b8'
TEST='tests/unit/service/test_native_paper_initial_state.py'
def git(*args):return subprocess.check_output(['git',*args],cwd=W)
def dump(n):return ast.dump(n)
def sha(b):return hashlib.sha256(b).hexdigest()
oldb=git('show',BASE+':'+TEST);newb=(W/TEST).read_bytes()
(A/'BEFORE_ACTIVE_TEST.py').write_bytes(oldb)
(A/'ACTIVE_TEST_ONLY.patch').write_bytes(git('diff',BASE,'--',TEST))
old,new=ast.parse(oldb.decode('utf-8')),ast.parse(newb.decode('utf-8'))
named=lambda t:{n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
bn,an=named(old),named(new)
added=sorted(an.keys()-bn.keys())
assert added==['fresh_public_peer_then_quiet','test_genuine_fresh_s9_active_full_and_current_native_paper_market'],added
changed=sorted(n for n in bn if dump(bn[n])!=dump(an[n]))
assert changed==['InitialCase','actual_initial_case','observe_original_setup_failure'],changed
oldtests=sorted(n for n in bn if n.startswith('test_'))
assert all(dump(bn[n])==dump(an[n]) for n in oldtests)
normalize=copy.deepcopy(new)
nn=named(normalize)
fields={'wiring','public_source','public_funding','peer_emitting','peer_quiet'}
cls=nn['InitialCase']
newfields=[n for n in cls.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in fields]
assert len(newfields)==5
cls.body=[n for n in cls.body if n not in newfields]
class FixtureInverse(ast.NodeTransformer):
    quiet_init=quiet_reset=raw_conditional=constructor=0
    def visit_Assign(self,node):
        if len(node.targets)==1:
            target=node.targets[0]
            if isinstance(target,ast.Name) and target.id=='quiet_public_data':
                assert ast.literal_eval(node.value)==[False]
                self.quiet_init+=1
                return None
            if isinstance(target,ast.Subscript) and isinstance(target.value,ast.Name) and target.value.id=='quiet_public_data':
                assert ast.literal_eval(target.slice)==0 and ast.literal_eval(node.value) is False
                self.quiet_reset+=1
                return None
            if isinstance(target,ast.Name) and target.id=='raw' and isinstance(node.value,ast.IfExp):
                assert ast.unparse(node.value.test)=='quiet_public_data[0]'
                assert ast.literal_eval(node.value.body) is None
                node.value=node.value.orelse
                self.raw_conditional+=1
            if isinstance(target,ast.Name) and target.id=='case' and isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name) and node.value.func.id=='InitialCase':
                assert [ast.unparse(n) for n in node.value.args[5:]]==['wiring','source','warm','emitting','quiet_public_data']
                node.value.args=node.value.args[:5]
                self.constructor+=1
        return self.generic_visit(node)
fi=FixtureInverse();fi.visit(nn['actual_initial_case'])
assert [fi.quiet_init,fi.quiet_reset,fi.raw_conditional,fi.constructor]==[1,1,1,1]
assert dump(nn['actual_initial_case'])==dump(bn['actual_initial_case'])
observer=nn['observe_original_setup_failure']
old_clause=next(n for n in bn['observe_original_setup_failure'].body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='clause_lines' for t in n.targets))
observer.body=[n for n in observer.body if not (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in {'point_line','refusal_line'} for t in n.targets))]
replaced_clause=0
for i,n in enumerate(observer.body):
    if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='clause_lines' for t in n.targets):
        assert ast.unparse(n.value)=='tuple(range(point_line + 14, point_line + 24))'
        observer.body[i]=copy.deepcopy(old_clause);replaced_clause+=1
class RefusalInverse(ast.NodeTransformer):
    count=0
    def visit_Name(self,node):
        if node.id=='refusal_line':
            self.count+=1
            return ast.Constant(value=229)
        return node
ri=RefusalInverse();ri.visit(observer)
assert replaced_clause==ri.count==1
assert dump(observer)==dump(bn['observe_original_setup_failure'])
normalize.body=[n for n in normalize.body if not isinstance(n,(ast.Import,ast.ImportFrom)) and getattr(n,'name','') not in added]
before=copy.deepcopy(old);before.body=[n for n in before.body if not isinstance(n,(ast.Import,ast.ImportFrom))]
assert dump(normalize)==dump(before),'WHOLE module inverse'
bindings=lambda t:{(n.module if isinstance(n,ast.ImportFrom) else None,n.level if isinstance(n,ast.ImportFrom) else 0,a.name,a.asname) for n in t.body if isinstance(n,(ast.Import,ast.ImportFrom)) for a in n.names}
assert bindings(old)<=bindings(new)
for call in ast.walk(new):
    if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=='parametrize':
        names=ast.literal_eval(call.args[0]);names=[n.strip() for n in names.split(',')] if isinstance(names,str) else names
        assert 'request' not in names
assert not git('diff','--name-only',BASE,'--','src').strip()
point=next(n for n in ast.parse((W/'src/trader/sys/service/paper_funding.py').read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name=='_point')
guard=next(n for n in point.body if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp))
assert [n.lineno-point.lineno for n in guard.test.values]==list(range(14,24))
assert guard.body[0].lineno-point.lineno==25
result={
 'grade':'GENUINE_FRESH_ACTIVE_TEST_SOURCE_ONLY_NATIVE_UNRUN',
 'merge_head':BASE,'test_sha256':sha(newb),'patch_sha256':sha((A/'ACTIVE_TEST_ONLY.patch').read_bytes()),
 'whole_module_AST_inverse':'EXACT remove2newnodes/newimports +5fieldexposures +quietdefaultFalse/resetFalse/oneIfExp/actual5ownerconstructorargs +concretelyaffectedpointlineanchors',
 'all_old_test_functions_AST_exact':oldtests,'old_test_count':'6functions/7cases; prior7nativePASS retained within changedfixture/dependency input qualification, no104legacy replay',
 'added_nodes':added,'product_changes_after_dependency':[],
 'old_import_bindings_all_retained':len(bindings(old)),'added_imports':sorted(bindings(new)-bindings(old),key=str),
 'actual_fixture_owners':'OriginalsameWiring/Source/WarmFunding/list controls exposed fromgenuineconstructor, no DTO/provider/authority donation. quietFalse default=>original7scheduleexact. Opt-in newcase observesnewactual native/raw mark reception beforequiet3period drain, original4s/READ1000/TOTAL6000/30s allunchanged.',
 'physical_positive':'OriginalGR1->nativeinitialS9->actualNativeConfigurationOwner.activate_initial_async originalsamePaperFULL. Audit/configevent/digest+feeorigins/assertACTIVE afteractualreceipt; financial/latest/order/fill/reservationconservation; sameTaskactualsourcecapture. Thenactualwiring.paper_runtime boundNativePaperClock/actualownerRoot/borrowedHTTP; originalRISK_LISTING-beforehub, realWS/HTTP/fundingpair/currentness/no financialeffects/unconditionalretire.',
 'point_anchor_input_change':{'measured':'Root155import-onlyaliases +4lines, exactpointASTunchanged:218..227/raise229 ->222..231/raise233','remedy':'sameclosedoriginalcode.co_firstlineno+fixed14..23/25 offsets; actualAST proves eachcurrentline; no guard reread/newcallback/globalprofiler; priorb36observerandnative2 proofretained'},
 'literal_selector':TEST+'::test_genuine_fresh_s9_active_full_and_current_native_paper_market',
 'reserved_request_param':'ABSENT',
 'static_preparation_failures':['Initialfixturecomplexity13 fromnewnestedquietif; usedequivalentquietIfExp/originalFalsepath,no rulewaiver. One101charlineformat fixed.','mypy caught originaljournal.current_digest needs actualWriter; corrected realowner.run(originalboundmethod), notfakewriter. HttpTransport protocol narrowed by actualexactHttpx2Transport before _closed assertions. No nativefromthese.'],
 'native':'UNRUN; Root coherentintegratedreview/currentdefaultPG +coordinatedRootdispatch only; initialACTIVE/default500/fullfactory/ENTRY/generalS9/whole5-6OPEN',
 'pending_dependency':'Root owns measuredH2 GapReplayCore constructor native_flat_pool cofactor; do not patch venue_gap/Runtime/Store/UID6 here; adopt exactsuppliedqualifiedfix separately beforeaffectednative ifneeded',
}
out=A/'GENUINE_ACTIVE_SOURCE_PROOF.json';out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'proof_sha256':sha(out.read_bytes()),'test_sha256':sha(newb),'whole_inverse':'EXACT','old7':'TESTBODY_AST_EXACT/defaultscheduleFalse','new_cases':1,'product_changes':0}))
