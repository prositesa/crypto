from pathlib import Path
import ast,hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';sha=lambda b:hashlib.sha256(b).hexdigest()
p=R/'_wf/codex-01a187fc/run_current_fixture_base_shadow_type_job_v5_20261117.py';b=p.read_bytes();assert sha(b)=='8a982ac1b878c80413bf5c84f1145f81d4d5f835e5309f8a7b95c52b9593f1a7'
s=b.decode('utf-8').replace('factory-offloop-fixture1-integration-20261117-v1','service-absence1-integration-20261117-v1').replace('8b11b5cce576b219adf6fd86eaae68b88a243c2bd8a86641246cd6d370fe4446','be62fa0e69773dbc109d29f8224d86d3325ae4dec8dc39ca95cc9243350a987b').replace('5784f266e1e373b0b4e5027e7fe9f9c970f02347dc99c25b503ca65ef4008bfa','ec1be4c8f69f8bf57e5378698d84b294f3780881094716af4922c137a9bab7ae')
old='assert base_result["source_review"] == "002b4f360c7acf28eabe94cd2697e8fda7514fbf36820c49ebbe7e46f7f5b901"'
assert s.count(old)==1
s=s.replace(old,'assert base_result["source_freeze"] == "774b06e00bb9490c316f4edeaf97b6331cf68f21dfc052a2d47c30bb1b68da4f"\nassert base_result["actual_type1"] == "f2078f900599c752e4267f66b6f8e939495e47ebb37b4fc7963b6db3ad72c219"\nassert "final independentintegratedbatch beforemerge remainsOPEN" in base_result["review"]')
ast.parse(s); runner=p.with_name('run_current_service_base_shadow_type_job_v6_20261117.py');assert not runner.exists();runner.write_bytes(s.encode('utf-8'))
j=json.loads((R/'.cache/p5-candle-r6-first-type3/JOB.json').read_bytes());p=Path(j['shadows']['src/trader/marketdata/candle_store.py']['original_delivery_path']);E=next(p for p in p.parents if p.name=='clock-callback-issuer-remedy-r4-v1')
p=E/'source-context-typing-r7-v1/SOURCE_FREEZE_FAILED2_TYPED_R7.json';b=p.read_bytes();assert sha(b)=='37da5ffe73689079041259141e879752408c3cef54439a5dd6d8548df2d868ef';f=json.loads(b)
D=R/'.cache/p5-candle-r7-failed2-type';assert not D.exists();D.mkdir();(D/'shadows').mkdir();rows={}
for i,(n,row) in enumerate(sorted(f['files'].items())):
    raw=Path(row['path']).read_bytes();assert sha(raw)==row['sha256'];ast.parse(raw.decode('utf-8'));q=D/'shadows'/('input'+str(i)+'.py');q.write_bytes(raw)
    rows[n]={'before_sha256':sha((W/n).read_bytes()),'after_sha256':row['sha256'],'original_delivery_path':row['path'],'short_shadow_path':str(q)}
job={'label':'CANDLE_R7_ACTUAL_FAILED2_CURRENT_SERVICE_BASE_WITH_ALL5_CONTEXT','output_directory':str(D),'targets':sorted(f['changed2']),'shadows':rows,'context_only_shadows':sorted(set(rows)-set(f['changed2'])),'source_freeze_sha256':'37da5ffe73689079041259141e879752408c3cef54439a5dd6d8548df2d868ef','physical_base_integration_sha256':'be62fa0e69773dbc109d29f8224d86d3325ae4dec8dc39ca95cc9243350a987b','runtime':False,'phase5':'OPEN'}
(D/'JOB.json').write_bytes(json.dumps(job,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
print('RUNNER',sha(runner.read_bytes()),'JOB',sha((D/'JOB.json').read_bytes()),flush=True)
