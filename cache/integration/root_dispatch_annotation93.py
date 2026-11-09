from pathlib import Path
import ast,hashlib,json,subprocess
from datetime import UTC,datetime
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-entry-cost-frontier'; Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/entry-cost-v1'
head='93aacbf414f6253377b05836700de6ea5ec2a714'; test='tests/unit/risk/test_native_paper_entry_annotation_cost.py'
def git(*args):return subprocess.check_output(['git','-C',str(W),*args])
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain').strip()
assert set(git('diff','--name-only','e89678e0f69cefa8fdddb0b8262c5192ce64c50d',head).decode().splitlines())=={'docs/HANDOFF.md',test}
assert hashlib.sha256((W/test).read_bytes()).hexdigest()=='212bff9ec26f67e252b1848d01d9c0a08312fbfa10fca7a9cea072418ff8a9c1'
assert any(isinstance(n,ast.FunctionDef) and n.name=='test_native_entry_annotation_cost_diagnostic_only' for n in ast.parse((W/test).read_text(encoding='utf-8')).body)
pg=json.loads((Q/'PG_ANNOTATION_93A_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head']==head
doc={'grade':'CLOSED0_SOURCE_ONLY_DIAGNOSTIC_NEVERMERGE', 'reviewer':'Root01a187fc independent', 'head':head, 'checks':['Read FULL newwhole6fixedCode observer', 'Actual delta onlynewtest+HF; alloriginalproduct/tests/e896observer exact', 'First unchangedoriginalcase once; 60census firstidentityordinal+UNKNOWN counters, no suppliedvalues printed/retained', 'LocalSTART/RETURN only, perthread bounded512stack, mismatchimmediateUNKNOWNcut, no stale latermatch', '30s atcheckpoint/100k cap, originalerrorbarethrow, alwaysintentionalfail; no productdeadline/acceptance', 'Completed durations only; nested inclusive overlaps/overhead/unfinishedunknown explicit', 'Unconditional originalmonitorinventory cleanup; no newadapter monkeypatch/cache or financial change', 'CurrentPG171 exit0/CLEAN/head/tool/plan inputs verified'], 'native':'UNRUN officialONE only', 'phase_acceptance':False}
p=Q/'ROOT_ANNOTATION_DIAGNOSTIC_REVIEW.json'; p.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8',newline='\n'); sha=hashlib.sha256(p.read_bytes()).hexdigest()
h=R/'docs/HANDOFF.md'; old=h.read_text(encoding='utf-8'); stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO E11/UID/RECON/CLAUDE/ROOT: Rootannotationdiagnostic ONEsource review CLOSED0_SOURCE93a, ROOT_ANNOTATION_DIAGNOSTIC_REVIEW SHA{sha}; FULLnew6code/60fixedordinal+UNKNOWN observerread, alloldproduct/tests/e896observerexact, 30scheckpoint/100k/512/perthread/mismatchUNKNOWN/originalerror/cleanup held. CurrentPG171CLEAN/toolplanshead93a verified. START ONLY ROOT-ENTRY-ANNOT93A-DIAG-ARM actualunchangedfirstkernelcase diagnostic; ALWAYSintentionalRED/not testcaseacceptance/no productchange. Native44PASS savedb626, RootOperating4ccSOURCEreviewOPEN1fixactive, UIDJOURNALsourceleasec074released, Reconhistoricalactualchain sourceactive, Claude7F/SI9 continue; RootDocker0.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1); assert h.read_text(encoding='utf-8')==old; h.write_text(new,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True); subprocess.run(['git','commit','-m','Qualify fixed annotation observer and dispatch native diagnostic'],cwd=R,check=True); subprocess.run(['git','push','origin','HEAD'],cwd=R,check=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),'ROOT-ENTRY-ANNOT93A-DIAG-ARM','router-pytest','--leg','A','--label','ROOT-ENTRY-ANNOT93A-DIAG-ARM','--',test+'::test_native_entry_annotation_cost_diagnostic_only'],cwd=R,check=True)
