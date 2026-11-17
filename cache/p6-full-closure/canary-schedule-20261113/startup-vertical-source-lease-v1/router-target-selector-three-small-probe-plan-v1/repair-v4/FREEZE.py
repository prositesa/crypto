from pathlib import Path
import ast,base64,hashlib,json
V=Path(__file__).parent;old=V.parent/'repair-v3';rows={}
for name in ('batch_driver.py','REMOTE_METRICS.py'):
 a=(old/name).read_bytes();b=(V/name).read_bytes();compile(ast.parse(b.decode()),str(V/name),'exec',dont_inherit=True)
 rows[name]={'before_sha256':hashlib.sha256(a).hexdigest(),'after_sha256':hashlib.sha256(b).hexdigest(),'before_b64':base64.b64encode(a).decode(),'after_b64':base64.b64encode(b).decode(),'inverse_exact':base64.b64decode(base64.b64encode(a))==a,'AST_compile':'PASS'}
(V/'INVERSES.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
out={'status':'SOURCE_ONLY_REPAIR_V4_FROZEN_PENDING_REVIEW','changes':'PriorV3 one-read originalpin and post-artifactpin retained. New immutable858 objectmetadata fence fromcanonicalGit BEFOREworktree creation; first3frozenworktree doublesasmaster; no livebranchHF3643 capture. Metrics unchanged19e3.','files':{n:{'path':str(V/n),'sha256':r['after_sha256']} for n,r in rows.items()},'inverse_sha256':hashlib.sha256((V/'INVERSES.json').read_bytes()).hexdigest(),'no_runtime':True}
p=V/'CHECKPOINT.json';p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps({'checkpoint_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),**out},indent=2))
