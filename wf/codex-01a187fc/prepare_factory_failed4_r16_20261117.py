from pathlib import Path
import hashlib,json,ast
R=Path('C:/Users/NSDAA/CRYPTO');sha=lambda b:hashlib.sha256(b).hexdigest();xp=lambda p:Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p))
old=json.loads((R/'.cache/p5-factory-r15-failed8/JOB.json').read_text(encoding='utf-8'));base=Path(old['shadows']['src/trader/risk/__init__.py']['original_delivery_path']);F=next(p for p in base.parents if p.name=='factory-f17-core-caller-r9-v1')
p=F/'type-r16-three-v1/freeze-r2/SOURCE_FREEZE_THREE_R16.json';b=xp(p).read_bytes();assert sha(b)=='5e3169632681cc18fa76f9753cfa055d9953ea04b7ece08668f7412006f475b1';three=json.loads(b)
p=R/'.cache/p5-factory-r16-test1-type-repair/SOURCE_FREEZE_TEST1_R16.json';b=p.read_bytes();assert sha(b)=='c095b45bf36b8a7025b3682208b30371f2acf9c8e8c80059af288d755182b0dd';test=json.loads(b)
D=R/'.cache/p5-factory-r16-failed4-v2';assert not D.exists();D.mkdir();(D/'shadows').mkdir();targets=set(three['rows'])|{test['path']};assert len(targets)==4;rows={}
for i,(n,row) in enumerate(sorted(old['shadows'].items())):
 p=Path(row['original_delivery_path']);h=row['after_sha256']
 if n in three['rows']:p=F/'type-r16-three-v1/freeze-r2/source'/n;h=three['rows'][n]['after_r16_sha256']
 elif n==test['path']:p=Path(test['source']);h=test['sha256']
 b=xp(p).read_bytes();assert sha(b)==h;ast.parse(b.decode('utf-8'));q=D/'shadows'/('input'+str(i)+'.py');q.write_bytes(b);rows[n]={**row,'after_sha256':h,'original_delivery_path':str(p),'short_shadow_path':str(q)}
j={'label':'F17_R16_ACTUAL_FAILED4_HELD_JOINT_CONTEXT','output_directory':str(D),'targets':sorted(targets),'shadows':rows,'context_only_shadows':sorted(set(rows)-targets),'source_freeze_sha256':['5e3169632681cc18fa76f9753cfa055d9953ea04b7ece08668f7412006f475b1','c095b45bf36b8a7025b3682208b30371f2acf9c8e8c80059af288d755182b0dd'],'prior_result':'f0db66a406bb6b33797b39257a6a04650a16a6ffd83aadd3ec2b09e897e5f8ba','runtime':False,'phase5':'OPEN'}
(D/'JOB.json').write_bytes(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'));print('JOB',sha((D/'JOB.json').read_bytes()),'targets',len(targets),'context',len(rows)-len(targets))
