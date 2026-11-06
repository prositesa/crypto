from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
T=P/'implementation/root/lookup-failed8-v4';A=T/'native-preparation/committed0722';A.parent.mkdir(parents=True)
def sha(b):return hashlib.sha256(b).hexdigest()
driver=R/'.cache/p6-full-closure/lookup_failed8_native_20261106.py'
original=(R/'.cache/p6-full-closure/frozen_native.py').read_bytes();candidate=driver.read_bytes()
assert sha(candidate)=='9540558844e614ae268412330cc58a04f420f2430f2e918210a2948a13b1414a'
ta,tb=ast.parse(original.decode('utf-8')),ast.parse(candidate.decode('utf-8'))
pb=next(x for x in tb.body if isinstance(x,ast.FunctionDef) and x.name=='preflight')
outer=next(x for x in ast.walk(pb) if isinstance(x,ast.If) and isinstance(x.test,ast.Name) and x.test.id=='selected')
assert len(outer.body)==1 and isinstance(outer.body[0],ast.If)
extra=outer.body[0];assert ast.unparse(extra.test)=="name == 'test_retained_root_data_refuses_borrowed_or_mutated_terminal'"
outer.body=extra.orelse
assert ast.dump(ta,include_attributes=False)==ast.dump(tb,include_attributes=False)
ir={'reviewer':'Root01a187fc NONAUTHOR failed8driver','status':'CLOSED_ZERO_SOURCE_FINDINGS_NATIVE_PENDING',
 'driver_sha256':sha(candidate),'original_sha256':sha(original),
 'review':['Only exact UIDfile/function/newliteral888...64 parameter ID permitted after soledefaultids(field,bad_value) parametrize and unique8*64 AST proof; no evalimports or broaderIDs.',
  'All oldmoduleAST exact after unwrapping oldsignal9else; run/image/sourceZIP/snapshot/strictsummary/count/cleanup behavior unchanged.',
  'Six selectors target onlyoriginalCore7failures+UID1no-op-dataremedy. Author negative preflight probes reused, no112GREEN replay.'],
 'phase_accepted':False}
dest=P/'implementation/root/lookup29-integrated-v4/failed8-driver-review/INDEPENDENT_REVIEW_ROOT.json';assert not dest.exists()
dest.write_text(json.dumps(ir,indent=2)+'\n',encoding='utf-8')
root_driver=R/'.cache/p6-full-closure/root_supplement_lookup29_20261106.py'
assert sha(root_driver.read_bytes())=='0d797cd4ee8ca8985919b18c41e457601b41e2b4cbaf7c47dd76f85aef074ad7'
root_ir=P/'implementation/root/lookup29-integrated-v4/rootfs-driver-review/INDEPENDENT_DRIVER_REVIEW_E11.json'
assert sha(root_ir.read_bytes())=='b90aed2b2df6651dd5e1e61fc1e168c5f1342c32be2b39efbba6364e86611df5'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
assert api['checked'](W,'git','rev-parse','HEAD')=='0722d7b17191e6cb0c993f752fbda8408cbe2b99'
assert not api['checked'](W,'git','status','--porcelain')
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/p6-full-closure/frozen_native.py'),
 'freeze',str(W),str(A)],cwd=R,check=True)
m=json.loads((A/'manifest.json').read_text(encoding='utf-8'))
assert m['all_git_blobs_match'] is True and m['file_count']==2309
assert all((A/'source'/n).stat().st_nlink==1 for n in m['files']),'No hardlinked image/test source copies'
selectors=(T/'FAILED8_SELECTORS.txt').read_text(encoding='utf-8').splitlines();assert len(selectors)==6
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT'
status=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
status += ' DISPATCHONCE: actualcommitted0722/2309 allGitblobs/sourceZIPvalidated/nooverlays/nlink1. Failed8 newx86B P6-LOOKUP-FAILED8-0722-X86 viareviewed954055; RootFS29 P6-LOOKUP-ROOT29-0722-X86 via0d797+IRb90a. Nativeordinary8 andsupplementalRootFS29 aredistinct scopes, no112/oldRoot4/oldpolicy7replay; Root29NOactualCLI/UID1120/ARM/factory/releaseapproval. Rawoldfailuresretained.'
repls=[(prefix,prefix+' (Root01a187fc / win-naji; PR48DRAFT):** '+status),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / win-naji | '+status+' |')]
records={}
for work in [W,R]:
 records[str(work)]=api['update'](work,api['checked'](work,'git','rev-parse','HEAD'),
  'docs: dispatch corrected lookup failures and first Root prefix filesystem controls',repls,
  '- ROOT جُمّد المصدر المصحح0722 على Git الحقيقي؛ أُرسل فحص الثماني المصححة وفحصRootFS29 الأول بنطاقين منفصلين. لا إعادة للـ112 الناجحة أو لفحوصRoot السابقة، ولا اعتماد للمرحلتين من نتائج جزئية.',cleanup_root_summaries=True)
(T/'FAILED8_ROOT29_DISPATCH.json').write_text(json.dumps({'claims':records,'source_head':m['head'],
 'archive_sha256':m['archive_sha256'],'failed8_driver_review_sha256':sha(dest.read_bytes()),
 'root29_driver_review_sha256':sha(root_ir.read_bytes()),'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
commands=[('failed8',[sys.executable,'-I','-B',str(driver),'pytest',str(A),'P6-LOOKUP-FAILED8-0722-X86','B',*selectors]),
 ('root29',[sys.executable,'-I','-B',str(root_driver),str(A),'P6-LOOKUP-ROOT29-0722-X86','retained-lookup-rootfs'])]
children=[]
for name,cmd in commands:
 log=A/(name+'-controller.log');handle=log.open('w',encoding='utf-8')
 process=subprocess.Popen(cmd,cwd=R,stdout=handle,stderr=subprocess.STDOUT)
 children.append((name,process,handle))
 (A/(name+'-controller-process.json')).write_text(json.dumps({'pid':process.pid,'command':cmd,'log':str(log)},indent=2)+'\n',encoding='utf-8')
 print(json.dumps({'state':'STARTED','scope':name,'pid':process.pid,'log':str(log)}),flush=True)
results=[]
for name,process,handle in children:
 code=process.wait();handle.close();results.append({'scope':name,'exit':code})
 print(json.dumps(results[-1]),flush=True)
(A/'BOTH_FOCUSED_CONTROLLER_RESULTS.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
raise SystemExit(0 if all(x['exit']==0 for x in results) else 1)
