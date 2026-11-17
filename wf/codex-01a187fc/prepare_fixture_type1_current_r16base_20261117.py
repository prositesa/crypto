from pathlib import Path
import hashlib,json,ast
R=Path('C:/Users/NSDAA/CRYPTO');sha=lambda b:hashlib.sha256(b).hexdigest();xp=lambda p:Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p))
p=R/'_wf/codex-01a187fc/run_hyg_base_shadow_type_job_v3_context_20261114.py';b=p.read_bytes();assert sha(b)=='6d63c4eb150d43eecf6c0f4bd6ad982a74eae9bc002c454287b16ac4925e1168';s=b.decode('utf-8');a=s.index('base_dir = R /');z=s.index('tool_path = R /',a)
block='''base_dir = R / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/factory-r16-physical-integration-20261117-v1"
base_result_raw = (base_dir / "SOURCE_INTEGRATION.json").read_bytes()
assert digest(base_result_raw) == "bee8082990d4004c6c3485c7f9a323e81af1428a7615dafbf81eb67d8aadc912"
base_result = json.loads(base_result_raw)
base_raw = (base_dir / "STATIC_PHYSICAL2112_AFTER.json").read_bytes()
assert digest(base_raw) == base_result["static2112_map_sha256"] == "f8f95a0a79e385dcab08e36aabb01fecf5efdd920653e5e33581cdfccc41e0c7"
base_map = json.loads(base_raw)
assert base_map["physical_integration_source_only_not_a_whole_type_or_runtime_gate"] is True
assert base_result["exact_source_review"] == "5660af570f64e9aee8f87c79a23e2ee7b469b7bda7c1466e9c312f651582c01c"
base = {"effective2112": base_map["physical2112"]}
'''
s=s[:a]+block+s[z:];s=s.replace('actual current physical static context changed since reviewed HYG2 physical integration','actual current physical static context changed since reviewed FactoryR16 physical integration').replace('physical_base_result_sha256','physical_base_integration_sha256');ast.parse(s);runner=p.with_name('run_r16_base_shadow_type_job_v4_20261117.py');assert not runner.exists();runner.write_bytes(s.encode('utf-8'))
j=json.loads((R/'.cache/p5-factory-r16-failed4-v2/JOB.json').read_bytes());p=Path(j['shadows']['src/trader/risk/__init__.py']['original_delivery_path']);F=next(p for p in p.parents if p.name=='genuine-native-paper-default-factory-r17-v1');P=F/'actual-loop-fixture-test1-r17-v1/freeze-r3';p=P/'SOURCE_FREEZE_TEST1_OFFLOOP_CORE_R3.json';b=xp(p).read_bytes();assert sha(b)=='6aa1cc6d01d429ee15d6d4ed773c20a63a7d0c22e626d07dc3ae735676085360';f=json.loads(b);n=f['path'];p=P/'source'/n;b=xp(p).read_bytes();assert sha(b)==f['source_after_sha256'];D=R/'.cache/p5-factory-offloop-fixture-first-type1';assert not D.exists();D.mkdir();q=D/'test_shadow.py';q.write_bytes(b)
job={'label':'F17_ACTUAL_FAILED16_FIXTURE1_FIRST_TYPES','output_directory':str(D),'targets':[n],'shadows':{n:{'before_sha256':f['source_before_sha256'],'after_sha256':f['source_after_sha256'],'original_delivery_path':str(p),'short_shadow_path':str(q)}},'context_only_shadows':[],'source_freeze_sha256':'6aa1cc6d01d429ee15d6d4ed773c20a63a7d0c22e626d07dc3ae735676085360','physical_base_integration_sha256':'bee8082990d4004c6c3485c7f9a323e81af1428a7615dafbf81eb67d8aadc912','runtime':False,'phase5':'OPEN'}
(D/'JOB.json').write_bytes(json.dumps(job,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'));print('RUNNER',sha(runner.read_bytes()),'JOB',sha((D/'JOB.json').read_bytes()),flush=True)
