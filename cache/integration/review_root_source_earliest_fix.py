from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-reconciliation-runtime';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/query-first-reception-v1'
base='b31a4cd2c6050544d2e6b5c681a8206f3afa4522';head='536511c8c4f2c8cb0967966561a448ceb23b325d'
def text(ref,p):return subprocess.check_output(['git','show',ref+':'+p],cwd=W).decode('utf-8')
def method(tree):
 cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NativeReconRepository')
 return next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_query_fill_reception_pending')
p='src/trader/store/repos/recon_runtime.py';old=ast.parse(text(base,p));inv=ast.parse(text(head,p));f=method(inv);o=method(old)
guard=next(n for n in f.body if isinstance(n,ast.If) and ast.unparse(n.test)=='not matches or original_reception not in matches')
oldguard=next(n for n in o.body if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp) and 'original_reception not in matches' in ast.unparse(n.test))
assert ast.dump(guard.body[0])==ast.dump(oldguard.body[0]);guard.test=copy.deepcopy(oldguard.test)
new=[n for n in f.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('receptions','earliest')];assert len(new)==2
assert ast.unparse(new[0].value)=='tuple((_original_query_fill_reception(note, evidence, record, fill) for note in matches))'
assert ast.unparse(new[1].value)=='min(receptions, key=lambda item: item.received_mono_ns)'
for n in new:f.body.remove(n)
assert ast.unparse(f.body[-1])=='return _NativeFillReception(evidence, earliest.received_mono_ns, earliest.boot_id, event_id)';f.body[-1]=copy.deepcopy(o.body[-1])
assert ast.dump(inv)==ast.dump(old)
changed=subprocess.check_output(['git','diff','--name-only',base,head,'--','src'],cwd=W).decode().splitlines();assert changed==[p]
t='tests/unit/service/test_native_recon_adoption.py';oldt=ast.parse(text(base,t));invt=ast.parse(text(head,t));newtest=next(n for n in invt.body if isinstance(n,ast.FunctionDef) and n.name=='test_native_query_earlier_hostile_note_cannot_replace_current_effect_provenance');invt.body.remove(newtest);assert ast.dump(invt)==ast.dump(oldt)
report={'status':'CLOSED0_EARLIEST_RECEPTION_FIXED_DELTA_AND_BOUNDED5','reviewer':'Root01a187fc nonauthorReconfix','source':head,'result_doc_carrier':'5b9e72d013c08b2562ee397e04867135bc00b3c3','findings':[],
 'independent_whole_product_module_inverse_exact':True,'all_other_product_files_exact':True,'independent_whole_old_test_module_ast_exact':True,
 'conclusion':'Actualcurrentembeddedreceipt must remainanexactmemberofprior sameboot/samefillnotes. Everymatchingcandidate decodedbyunchangedclosedoriginalvalidator beforemin; malformedmatchingnote refuses evenwithcurrentgoodreceipt. Only historicaltime/boot comesfromearliestvalidatedsamebootnote; currentOMS evidence/eventid/dispatch/physicaleffect/outbox andallSQL/authority remainoriginal. Foreignbootcannotdonateearlierpoint. No newpass/grant/clockresampling/cache/rowrewrite orSourceissuer.',
 'native':'Official5365PASS34.44s clean: genuineboundSource earlycapture/physicalflush/quiesce+laterOMSPASSfirst, originalpartial/full2, hostilemalformed/foreign2. Originalb31 intendedRED1/0 retained. Prior supplier28/guard20/class30/interval2 retainonlyqualifiedunchangedscopes; notwholeSource/default/ARM/phase.',
 'remaining':'Original8causalnegative media-fault fixturecorrection underpreciseleasestillUNRUN; SourceSTREAM/currentstartup/defaultfactory/whole159/ARM/fullgates/integratedreview/mainmerge/deploy/phase5+6 OPEN.'}
out=Q/'ROOT_EARLY_REVIEW.json';out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(json.dumps({'status':report['status'],'sha256':hashlib.sha256(out.read_bytes()).hexdigest()}))
