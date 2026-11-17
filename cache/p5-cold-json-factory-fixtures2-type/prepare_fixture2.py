from pathlib import Path
import ast,difflib,hashlib,json

R=Path('C:/Users/NSDAA/CRYPTO');D=R/'.cache/p5-cold-json-factory-fixtures2-type'
W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
P=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1'
A=P/'candle-completeness-observation-producer-preflight-v1/clock-callback-issuer-remedy-r4-v1/actual-r8-history-preparation-failure-v1/retire-temporary-observer-test1-v1'
B=P/'genuine-native-paper-default-factory-r17-v1/factory-declared-statistics-peer-test1-r19-v1'
I=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/source-imported-helper-home1-integration-20261117-v1'

def xp(p):
 s=str(p);return p if s.startswith('\\\\?\\') else Path('\\\\?\\'+s.replace('/','\\'))
def read(p):return xp(p).read_bytes()
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,b):
 p=xp(p);assert not p.exists(),str(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
def enc(v):return (json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode('utf-8')
def dump(n,v):write(D/n,enc(v))

old_runner=R/'_wf/codex-01a187fc/run_current_source_imported_helper_home_shadow_type_job_v11_20261117.py'
runner=R/'_wf/codex-01a187fc/run_current_cold_json_factory_fixture2_shadow_type_job_v12_20261117.py'
old=read(old_runner);assert sha(old)=='1847e36e9ca5f08a0f01e0b78f02c572f7d749822c8ff67419b1c81d9937ae76'
integration_raw=read(I/'SOURCE_INTEGRATION.json');assert sha(integration_raw)=='7f451e69231e573fbb2f6b81bbc97fd5c62b7ecce5b717227dcfcf2076dd2405'
integration=json.loads(integration_raw)
base_raw=read(I/'STATIC_PHYSICAL2112_AFTER.json');assert sha(base_raw)==integration['static2112_map_sha256']=='006c76dc5b5f21208b2a64667890f4e056d5603406a19893aa65b322544f45c7'
base=json.loads(base_raw);assert len(base['physical2112'])==2112
stage_freeze=read(A/'SOURCE_FREEZE.json');assert sha(stage_freeze)=='42924ff0d6b80c1609edbbb09f51f547eb71923596eace3af967934c572d2d1b'
factory_freeze=read(B/'SOURCE_FREEZE.json');assert sha(factory_freeze)=='4f3de9f545948d6a5127b0c38f2eb6f4b711f084a0dfdcd3aa92238a8ab76a6c'
stage=json.loads(stage_freeze);factory=json.loads(factory_freeze)
a_name='tests/unit/ctl/test_stage_a_wiring.py';b_name='tests/unit/service/test_native_paper_inputs.py'
a_row=stage['files'][a_name];b_row=next(r for r in factory['files'] if r['logical_path']==b_name)
fixtures=[(a_name,a_row['delivery'],a_row['before_sha256'],a_row['after_sha256']),(b_name,b_row['path'],b_row['before_sha256'],b_row['sha256'])]
shadows={}
for index,(name,long_path,before,after) in enumerate(fixtures):
 assert base['physical2112'][name]['sha256']==before
 assert sha(read(W/name))==before
 raw=read(Path(long_path));assert sha(raw)==after
 short=D/'shadows'/f'input{index}.py';write(short,raw)
 shadows[name]={'original_delivery_path':long_path,'short_shadow_path':str(short),'before_sha256':before,'after_sha256':after}
helper=read(D/'root_delegate_capture.py');assert sha(helper)=='9e88ed25a92f5d087c17837927b45164041b93eb32db97dd21512daaf141a0f1'
delegate=read(D/'ROOT_SRC_DELEGATE_BASE.json');assert sha(delegate)=='8818c5000b6218d4c033bb34559cb571e389e302588a32159279ddfb911efdc5'
root=json.loads(delegate)
w_sources={name[4:]:row for name,row in base['physical2112'].items() if name.startswith('src/')}
changed=[name for name in sorted(set(w_sources)&set(root['files'])) if w_sources[name]!=root['files'][name]]
dump('ROOT_VERSUS_W_SOURCE_MAP.json',{'canonical_src_count':len(root['files']),'W_src_count':len(w_sources),'different':{name:{'R_src':root['files'][name],'W_src':w_sources[name]} for name in changed},'only_R':sorted(set(root['files'])-set(w_sources)),'only_W':sorted(set(w_sources)-set(root['files'])),'interpretation':'Independent declared Mypy delegation inputs. R/src bytes are not treated as equal to W/src and are not copied or shadowed.'})
pair={'status':'FROZEN_PREPARED_NOT_EXECUTED','files':shadows,'author_artifacts':{str(A/'SOURCE_FREEZE.json'):sha(stage_freeze),str(B/'SOURCE_FREEZE.json'):sha(factory_freeze)},'runtime':False,'phase5':'OPEN'}
pair_raw=enc(pair);write(D/'FIXTURE_PAIR_FREEZE.json',pair_raw)
job={'context_only_shadows':[],'label':'COLD_JSON_FACTORY_FIXTURE2_FIRST_STRICT_TYPES','output_directory':str(D),'phase5':'OPEN','physical_base_integration_sha256':sha(integration_raw),'runtime':False,'shadows':shadows,'source_freeze_sha256':sha(pair_raw),'targets':[a_name,b_name],'root_delegate_base_path':str(D/'ROOT_SRC_DELEGATE_BASE.json'),'root_delegate_base_sha256':sha(delegate),'author_artifacts':{**pair['author_artifacts'],str(D/'FIXTURE_PAIR_FREEZE.json'):sha(pair_raw)}}
job_raw=enc(job);write(D/'JOB.json',job_raw)
base_changes=[
 ('candle-observer-r4-test1-integration-20261117-v1','source-imported-helper-home1-integration-20261117-v1'),
 ('1ae9801fef989bd59d360fd2cdd3752583ed3eb20c1b7835907cb8c90e4d4105','7f451e69231e573fbb2f6b81bbc97fd5c62b7ecce5b717227dcfcf2076dd2405'),
 ('3e8cf62d77ddfffdc79bf7c7cb821c42c60952391c4838e6c8eedd02232a3cd1','006c76dc5b5f21208b2a64667890f4e056d5603406a19893aa65b322544f45c7'),
 ('5520dd9f2971c801fe2fa5a863a59ea91e3699b6701915bb879a3a092bcd10e9','38502f0d4a88eb59fdaf32480eb59548358b763a30845ac54e29a18849d9896c'),
 ('e6607c25759e36c5898c03fd61bd642f01fae01a3971b2bc4012152df035489e','8681ba138c5e84112270bd9c8a00faf079ae9c1adea45c2702c91b1bc890e431'),
 ('a6504899f41e141197b90b086154e73751a941205bab4e74bdc8b1185e4f622a','4b93fe0373b290b9445bd860d9f05aedc0a86a405a4fc710222a623db36f34e1'),
 ('Candle observer R4 physical integration','Source imported-helper home physical integration'),
]
assert '1ae9801fef989bd59d360fd2cdd3752583ed3eb20c1b7835907cb8c90e4d4105' in old.decode('utf-8')
insert_header='delegate_base_raw = Path(job["root_delegate_base_path"]).read_bytes()\nassert digest(delegate_base_raw) == job["root_delegate_base_sha256"]\ndelegate_base = json.loads(delegate_base_raw)\n'
insert_capture='    author_artifacts = {}\n    for artifact_path, expected in job["author_artifacts"].items():\n        actual = digest(xp(Path(artifact_path)).read_bytes())\n        assert actual == expected, "author freeze drift"\n        author_artifacts[artifact_path] = actual\n    assert digest(Path(job["root_delegate_base_path"]).read_bytes()) == job["root_delegate_base_sha256"]\n    canonical_src_delegate = capture_root_delegate()\n    assert canonical_src_delegate == delegate_base, "canonical R/src or editable pointer drift"\n'
changes=[*base_changes,
 ('import os\n','import os\nimport stat\n'),
 ('tools = json.loads(tool_raw)\n','tools = json.loads(tool_raw)\n'+insert_header),
 ('def capture():\n',helper.decode('utf-8')+'\n\ndef capture():\n'),
 ('    return {"physical2112": physical,',''+insert_capture+'    return {"canonical_src_delegate": canonical_src_delegate, "author_artifacts": author_artifacts, "root_delegate_base_sha256": job["root_delegate_base_sha256"], "physical2112": physical,')]
text=old.decode('utf-8')
for before,after in changes:
 assert text.count(before)==1,before;text=text.replace(before,after)
restored=text
for before,after in reversed(changes):
 assert restored.count(after)==1;restored=restored.replace(after,before)
assert restored.encode('utf-8')==old
new=text.encode('utf-8');compile(new,str(runner),'exec');write(runner,new)
old_ast=ast.parse(old);new_ast=ast.parse(new)
old_defs={n.name:ast.dump(n,include_attributes=False) for n in old_ast.body if isinstance(n,ast.FunctionDef)}
new_defs={n.name:ast.dump(n,include_attributes=False) for n in new_ast.body if isinstance(n,ast.FunctionDef)}
assert old_defs['save']==new_defs['save']
assert set(new_defs)-set(old_defs)=={'_delegate_safe_component','_delegate_source_name','_delegate_native_entry','capture_root_delegate'}
write(D/'RUNNER_DELEGATE_ONLY.patch',''.join(difflib.unified_diff(old.decode('utf-8').splitlines(True),text.splitlines(True),fromfile=old_runner.name,tofile=runner.name)).encode('utf-8'))
dump('RUNNER_SCOPE_PROOF.json',{'old_runner_sha256':sha(old),'new_runner_sha256':sha(new),'whole_raw_inverse':True,'base_metadata_updated_only_to_qualified_Source_home_integration':True,'changes':changes,'existing_Mypy_argv_config_plugin_and_shadow_protocol_unchanged':True,'new_readonly_manifest_separate_from_W2112':True,'no_R_src_writes_or_symlink_following':True,'canonical_src_count':len(root['files']),'editable_pth_sha256':'d459e8ea4d6ee997a3964fc1e50d206c4fe3f81e7bc7ca180bf1d79d10a2f02a','unknown_alias_hardlink_security_guarantee':'not claimed','runtime':'UNRUN','Mypy':'UNRUN'})
dump('PREPARATION.json',{'status':'PREPARED_NOT_EXECUTED_WAIT_ROOT_AND_FACTORY_IR','expected_W_head_from_Root':'129d96880ef7933fa842c94aa08ca667e608b0e2','runner':{'path':str(runner),'sha256':sha(new)},'job':{'path':str(D/'JOB.json'),'sha256':sha(job_raw)},'source_pair_freeze_sha256':sha(pair_raw),'root_delegate_base_sha256':sha(delegate),'root_versus_W_map_sha256':sha(read(D/'ROOT_VERSUS_W_SOURCE_MAP.json')),'scope_proof_sha256':sha(read(D/'RUNNER_SCOPE_PROOF.json')),'targets':[a_name,b_name],'shadow_count':2,'W_static_count':2112,'canonical_R_src_count':len(root['files']),'argv':['C:/Python314/python.exe','-I',str(runner),'--root-execute-job',str(D/'JOB.json')],'product_imports':False,'Mypy':'UNRUN','runtime':False})
print(json.dumps({'runner':sha(new),'job':sha(job_raw),'pair':sha(pair_raw),'delegate':sha(delegate),'different_R_W_sources':len(changed),'R_only':len(set(root['files'])-set(w_sources)),'W_only':len(set(w_sources)-set(root['files'])),'proof':sha(read(D/'RUNNER_SCOPE_PROOF.json')),'prep':sha(read(D/'PREPARATION.json'))},indent=2))
