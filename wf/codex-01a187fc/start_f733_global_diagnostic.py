from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/run-system-f733-diag-a'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/pre-p4-quality-v1'
head='f7333f521d677403d9d71cf8836deca6ad87c27d'
def git(*a):return subprocess.check_output(['git',*a],cwd=W)
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain')
assert subprocess.run(['git','symbolic-ref','-q','HEAD'],cwd=W,capture_output=True).returncode==1
pg=json.loads((Q/'PG_QUALITY_F733.json').read_text(encoding='utf-8'));assert pg['exit']==0 and pg['identity_stable']
assert pg['before']['head']==pg['after']['head']==head
assert git('rev-parse','HEAD^{tree}').decode().strip()==pg['after']['tree']
assert hashlib.sha256((R/'_wf/claude-85437152/pregate.py').read_bytes()).hexdigest()==pg['after']['tool_sha256']
file='tests/unit/service/test_native_paper_order_records.py'
old=ast.parse(git('show','b92c733b1a489ad0e2977c3459cc4e34ed94ad78:'+file).decode('utf-8'))
new=ast.parse((W/file).read_text(encoding='utf-8'))
class Inverse(ast.NodeTransformer):
    def visit_If(self,n):
        self.generic_visit(n)
        if any(isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id=='quality_data' for x in n.body):
            begin=next(i for i,x in enumerate(n.body) if isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id=='quality_data')
            end=next(i for i,x in enumerate(n.body) if i>begin and isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='diagnostics' for t in x.targets))
            n.body=n.body[:begin]+n.body[end:]
        return n
    def visit_JoinedStr(self,n):
        self.generic_visit(n);out=[];skip=False;trim=False
        for v in n.values:
            if isinstance(v,ast.Constant) and isinstance(v.value,str) and 'paired_quality=' in v.value:
                keep=v.value.replace('paired_quality=','');
                if keep:out.append(ast.Constant(value=keep))
                skip=True;continue
            if skip and isinstance(v,ast.FormattedValue):skip=False;trim=True;continue
            if trim and isinstance(v,ast.Constant) and isinstance(v.value,str):
                assert v.value.startswith('; ')
                v.value=v.value[2:];trim=False
            if isinstance(v,ast.Constant) and isinstance(v.value,str) and out and isinstance(out[-1],ast.Constant) and isinstance(out[-1].value,str):out[-1].value+=v.value
            else:out.append(v)
        n.values=out;return n
assert ast.dump(Inverse().visit(new),include_attributes=False)==ast.dump(old,include_attributes=False)
(Q/'ROOT_DETACHED_DIAGNOSTIC_SOURCE_REVIEW.json').write_text(json.dumps({'grade':'FAILURE_ONLY_OBSERVER_SOURCE_REVIEW_CLOSED0_MEASUREMENT_UNRUN','head':head,'detached_worktree':str(W),'full_module_AST_inverse_exact':True,'original_outcome_data_clock_schedule_and_fail_held':True,'one_existing_paired_reader_and_samepass_identity_gate':True,'bounded29closedintkeys_6plus6_inputs_unknown_on_unsupported':True,'source_PG_reused_exact_same_head_tree_and_tool_no_replay':True},indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md';b=p.read_bytes();s=b.decode('utf-8');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry='ANSWER '+stamp+' TO CLAUDE/ROOT/E11/UID/RECON: STARTONLY DIAG-SYSTEM-GLOBAL-F733-X86-A ONE actualfailedsubject measurement fromOWN DETACHEDcleanfrozen C:/Users/NSDAA/CRYPTO/.claude/worktrees/run-system-f733-diag-a exactf7333f521d677403d9d71cf8836deca6ad87c27d. RootindependentwholemoduleASTinverse/sourceReview0 forfailure-onlypairedqualityobserver; SourcecurrentPG171GREEN identitystable/sourcehead/tree/toolheld reusedwithoutreplay. Oneoriginalpairedreader/identity+samepass/6+6/29closedintegerkeys, unsupportedUNKNOWN; originalclock/data/scheduling/pytest.fail unchanged. Thisisdiagnostic causemeasurement notfullaffectedqualification/pieceREADY/focusedgate; full171importgraphqualification remainsfinalcoherentacceptance duty. E11authorW sourcefreeze RELEASED now detachedcopy held, mayordinaryconsumeFINALUIDrestorehead+ONEissuerrole whilethismeasurementruns; no edits/switch/removaltoDETACHEDrunW untilRootterminal/rawarchived. NATIVEpathfurtheststill8d7startup/P4approved/FIRSTorderrefused, noacceptedorder/durableresult/restartproof; currentSourceb92bootcompleteX86only. .3blockedretirement, .4/.5selector/probespending. No E2Eprogressclaim fromcomponent reviews/tests.'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry+'\n',1)
assert p.read_bytes()==b;p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m','Measure the actual pre-order quality blocker from a detached source'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True)
label='DIAG-SYSTEM-GLOBAL-F733-X86-A';selector='tests/unit/service/test_native_paper_system_journal.py::test_genuine_manual_p4_system_setting_publishes_full_and_original_outcome_once'
raise SystemExit(subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'pytest','--leg','A','--label',label,'--','-x',selector],cwd=R).returncode)
