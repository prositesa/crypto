from pathlib import Path
import hashlib,json,subprocess
E=Path(__file__).parent
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';REL='tests/unit/ctl/test_stage_a_wiring.py'
def xp(p):
 s=str(p);return p if s.startswith('\\\\?\\') else Path('\\\\?\\'+s.replace('/','\\'))
def read(p):return xp(p).read_bytes()
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,b):
 p=xp(p);assert not p.exists(),str(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
def dump(n,v):write(E/n,(json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode('utf-8'))
original=read(E/'candidate'/REL);current=read(E/'original'/REL)
assert sha(original)=='fd2c2f9e9d2e72e7224a8021f2f274b46160b50d3d56ce5bc17ea7e77497f8d9'
assert sha(current)=='97493cba4df6f3046a159c0b51c40a4ffade58bbb4ab12cbadfcea6d1e16b200'
proof=json.loads(read(E/'RETIREMENT_SCOPE_PROOF.json'));assert proof['restored_entire_RAW_to_verified_preobserver'] and proof['literal_case_count']==101
config=xp(W/'pyproject.toml');tool=xp(R/'.venv/Scripts/ruff.exe');assert sha(read(config))=='ce02eb06e15eae0fc13ccdeddf2e5b074dcd758a3b50f54a63b60c698d5673fe'
rows=[]
for name,flags in [('check',['check']),('format',['format','--check'])]:
 argv=[str(tool),*flags,'--config',str(config),'--no-cache','--stdin-filename',REL,'-']
 run=subprocess.run(argv,input=original,capture_output=True,cwd=W,check=False)
 rows.append({'action':name,'exit':run.returncode,'stdout':run.stdout.decode('utf-8'),'stderr':run.stderr.decode('utf-8'),'argv':argv})
dump('STATIC2_RESULT.json',{'source_sha256':sha(original),'config_sha256':sha(read(config)),'tool_sha256':sha(read(tool)),'rows':rows,'logical_filename_relative_to_actual_W':REL,'previous_attempt':'STATIC1_RESULT.json retained: NT-prefix filename did not match existing tests/** per-file policy'})
assert all(row['exit']==0 for row in rows),[(r['action'],r['exit'],r['stdout'][:500]) for r in rows]
assert read(W/REL)==current
compile(original,REL,'exec')
write(E/'delivery'/REL,original)
freeze={'status':'FROZEN_SOURCE_STATIC_ONLY','lease':'1733a4e0c5d9dae617d39facb15d3ed21936dfdec2e5db4d206b0ca118e9c1c2','files':{REL:{'before_sha256':sha(current),'after_sha256':sha(original),'candidate':str(E/'candidate'/REL),'delivery':str(E/'delivery'/REL)}},'scope_proof_sha256':sha(read(E/'RETIREMENT_SCOPE_PROOF.json')),'patch_sha256':sha(read(E/'RETIRE_OBSERVER_ONLY.patch')),'static_sha256':sha(read(E/'STATIC2_RESULT.json')),'selectors_sha256':sha(read(E/'SELECTORS_AST_PREFLIGHT.json')),'preserved_actual_failure':'d54ead3d2f725ef5a6e4d96b4c7a22ac7172a29e79338cc356675ff4f527425b','preserved_actual_cause':'01de98055f246a61faed5a71fb5943e0159d6a049de4d05e4325c92da58295a2','old_observer_R1_R4_files':'all untouched','physical_test_unchanged':True,'Mypy':'UNRUN','runtime':'UNRUN','phase5':'OPEN'}
dump('SOURCE_FREEZE.json',freeze)
print(json.dumps({'E':str(E),'source':sha(original),'freeze':sha(read(E/'SOURCE_FREEZE.json')),'patch':freeze['patch_sha256'],'proof':freeze['scope_proof_sha256'],'static':freeze['static_sha256'],'selectors':freeze['selectors_sha256'],'static_exits':[r['exit'] for r in rows]},indent=2))
