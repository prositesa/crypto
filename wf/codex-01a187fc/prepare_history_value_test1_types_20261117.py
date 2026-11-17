from pathlib import Path
import ast,hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';sha=lambda b:hashlib.sha256(b).hexdigest()
j=json.loads((R/'.cache/p5-candle-r6-first-type3/JOB.json').read_bytes()); p=Path(j['shadows']['src/trader/marketdata/candle_store.py']['original_delivery_path']);c=next(p for p in p.parents if p.name=='clock-publication-remedy-v1')
F=c/'genuine-native-paper-default-factory-r17-v1/native-history-value-assertion-repair-v1/freeze-r1'
raw=(F/'SOURCE_FREEZE_HISTORY_VALUE_TEST1.json').read_bytes();assert sha(raw)=='3f97769f3d2e6ab5f7c4c8c00ba351e544b0dc744e5208e0b0d135d7eaaac829';freeze=json.loads(raw)
raw=(F/'SOURCE_PROOF_SELECTORS.json').read_bytes();assert sha(raw)==freeze['proof_sha256'];print(raw.decode('utf-8'))
n=freeze['path'];p=F/'source'/n;raw=p.read_bytes();assert sha(raw)==freeze['after'];ast.parse(raw.decode('utf-8'));assert sha((W/n).read_bytes())==freeze['before']
D=R/'.cache/p5-history-value-test1-type';assert not D.exists();D.mkdir();(D/'shadows').mkdir();q=D/'shadows/input0.py';q.write_bytes(raw)
job={'label':'FACTORY_HISTORY_TEST1_ALL5_VALUE_ORACLE_FIRST_STRICT_TYPE','output_directory':str(D),'targets':[n],'shadows':{n:{'before_sha256':freeze['before'],'after_sha256':freeze['after'],'original_delivery_path':str(p),'short_shadow_path':str(q)}},'context_only_shadows':[],'source_freeze_sha256':sha((F/'SOURCE_FREEZE_HISTORY_VALUE_TEST1.json').read_bytes()),'physical_base_integration_sha256':'be62fa0e69773dbc109d29f8224d86d3325ae4dec8dc39ca95cc9243350a987b','runtime':False,'phase5':'OPEN'}
(D/'JOB.json').write_bytes(json.dumps(job,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'));print('JOB',sha((D/'JOB.json').read_bytes()),flush=True)
