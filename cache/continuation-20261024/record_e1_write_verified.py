from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';tree=root/'.claude/worktrees/codex-p5-e1-vocabulary'
archive=base/'linux-archives/P5-E1-WRITE-V2';out=base/'phase5-continuation/E1-outcomes/root-native-review-v2'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(raw):return hashlib.sha256(raw).hexdigest()
def git(place,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
def rawgit(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree)
head='2c902aff3adfaa2f4f346e1393456c8a1aeec78b'
manifest=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
result_path=archive/'P5-E1-WRITE-NATIVE/result.json';result=json.loads(result_path.read_text(encoding='utf-8'))
assert manifest['head']==result['head']==git(tree,'rev-parse','HEAD')==head
assert result['status']=='FOCUSED_AND_NEW_OP4_TWO_10000_GREEN' and result['exit']==0 and result['source_unchanged'] is True
assert len(manifest['files'])==1288
for name,pin in manifest['files'].items():assert sha(archive/'source'/name)==pin,name
log=archive/'P5-E1-WRITE-NATIVE/run.log';assert sha(log)==result['log_sha256']
report=result['native']['steps']['pytest-B']['report']
assert report['outcomes']=={'passed':426} and not report['failures'] and not report['skips'] and report['exit_status']==report['deselected']==0
assert [p['generate'] for p in result['properties']]==[[10000,0,335],[10000,0,553]]
assert all(p['max_examples_10000_stop'] for p in result['properties'])
ready_path=base/'phase5-continuation/E1-outcomes/final-v2/source-ready.json'
assert sha(ready_path)=='e8ed89f0de1768d156429aac75ece730a31ff927bd12fe3eebf117d7a009ad1d'
ready=json.loads(ready_path.read_text(encoding='utf-8'))
qualified=[]
for name,wtpin in ready['paths'].items():
 assert sha(tree/name)==wtpin,name
 committed=rawgit('show',head+':'+name);assert digest(committed)==manifest['files'][name]
 current=(tree/name).read_bytes()
 if current!=committed:
  assert current.replace(b'\r\n',b'\n')==committed,name
  qualified.append(name)
def nodes(raw):return {n.name:n for n in ast.parse(raw.decode('utf-8')).body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
def dump(n):return ast.dump(n,include_attributes=False)
original=rawgit('show','7a2d2e25f4b3a4bf9fbed6479fe756116bc87866:src/trader_domain/outcomes.py')
old=nodes(original);new=nodes((archive/'source/src/trader_domain/outcomes.py').read_bytes())
preserved=[]
for name,node in old.items():
 if name=='OutcomeClass':
  oldvalues=[dump(n) for n in node.body];newvalues=[dump(n) for n in new[name].body]
  assert newvalues[:len(oldvalues)]==oldvalues and len(newvalues)==len(oldvalues)+1
 else:assert dump(node)==dump(new[name]),name;preserved.append(name)
old_module=ast.parse(original.decode('utf-8'));new_module=ast.parse((archive/'source/src/trader_domain/outcomes.py').read_text(encoding='utf-8'))
tables={n.target.id:n for n in old_module.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)}
new_tables={n.target.id:n for n in new_module.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)}
for name,node in tables.items():assert dump(node)==dump(new_tables[name]),name
readpath='tests/unit/exchange_core/test_outcomes.py';oldtests=nodes(rawgit('show','7a2d2e25f4b3a4bf9fbed6479fe756116bc87866:'+readpath));newtests=nodes((archive/'source'/readpath).read_bytes())
class RemoveLastClass(ast.NodeTransformer):
 def visit_List(self,node):
  self.generic_visit(node);node.elts=[x for x in node.elts if not isinstance(x,ast.Constant) or x.value!='NOT_SENT'];return node
for name,node in oldtests.items():
 current=copy.deepcopy(newtests[name])
 if name=='test_the_seven_classes_of_the_table_in_order':current=RemoveLastClass().visit(current)
 assert dump(node)==dump(current),name
out.mkdir()
receipt={'reviewer':'ROOT independent of sixpath MV author; ROOT Glossary separate','head':head,'source_files':1288,'all_archive_pins_unchanged':True,'actual_native_result_sha256':sha(result_path),'raw_log_sha256':sha(log),'actual_passed':426,'native_runtime':{k:result['native'][k] for k in ['machine','python']},'properties':result['properties'],'old_read_definitions_ast_exact':preserved,'old_read_annassign_tables_ast_exact':sorted(tables),'old_read_oracles_exact_except_NOT_SENT_literal_append':sorted(oldtests),'WT_CRLF_only_qualified_not_rewritten':qualified,'closed_findings':['R1 HTTP418 ban metadata preserved on uncertain/contradictory evidence','R1 explicit success requires native True','negative code plus native acknowledgement stays INDETERMINATE'],'issues':[],'full_E1_or_Phase5_acceptance':False,'no_old_ids_or_40_property_or_whole_read_replay':True}
(out/'review.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
note='''
- 2026-10-24, Codex01a16a93 ROOT / mv14c_review / kr4_review / win-naji: E1 writevocabulary bounded426 CLOSED.
  ActualnativeLinuxx86_64/Python3.14.8 source2c902aff3/1288immutablepins unchanged:426PASS/0fail/
  skip/deselect. ONEcombinedfocused run includes bothNEWOP4 actual10000validpassing each/0failing,
  max_examples10000stop; internalgenerationinvalid335/553 preservedhonestly, not0 andnotpasses.
  P5-E1-WRITE-V2 ZIPeed458f8abd70b7e9399922cfade6d29586f8584c02bebfb5c2f03d767fb97dc.
  ROOTindependentv2review issues[]: HTTP418banpreserved, malformedsuccess/ack-codecontradictions
  uncertain; oldreaddefinitions/tables/oracles ASTexact exceptNOT_SENTliteralappend; CRLF-onlyWT
  differences qualifiedinreceipt, notrewritten. All92oldcodes/messages retained+24append.
  No IDs94/old40properties/wholeoldreadcohort replay. Models4separateKR4work; onlyE3actualUserEvent
  port remainsa concretevocabularydependency, notformalE1acceptance. E0source11pins integrated,
  PR14gate53913/PR10gate18911 stillrequired; fullPhase5/6OPEN, Phase4CLOSED/MERGED.
'''
heads={}
for place,branch in [(tree,'codex/p5-e1-vocabulary'),(root,'claude/project-status-remaining-dd262f')]:
 p=place/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8');marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+note,1);oldrow=next(x for x in after.splitlines() if x.startswith('| P5 E1 write outcomes/codes/OP4 |'))
 row='| P5 E1 write outcomes/codes/OP4 | win-naji; Codex01a16a93 ROOT / mv14c_review; SAME PR15 | Boundedcomponent CLOSED: actualnative426PASS,2NEWOP4x10000valid,1288pins unchanged/staticGREEN/ROOTpeerissues[]. Oldread/92codeprefix retained. Models/events/fullE1 gate separateOPEN. |'
 after=after.replace(oldrow,row,1);assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=place,check=True)
 assert git(place,'diff','--cached','--name-only')=='docs/HANDOFF.md'
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: close native write vocabulary and two thorough OP4 proofs'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
(out/'heads.json').write_text(json.dumps(heads,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'heads':heads,'review_sha256':sha(out/'review.json'),'actual_passed':426,'property_valid':[p['generate'][0] for p in result['properties']],'CRLF_only_qualified':qualified}),flush=True)
