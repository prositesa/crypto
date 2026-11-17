from pathlib import Path
import ast,difflib,hashlib,json
R=Path('C:/Users/NSDAA/CRYPTO');D=R/'.cache/p5-cold-json-factory-runtime2-prep-v1';OLD=R/'.cache/p5-source-home-followup-diagnostics-prep-v1'
def read(p):return p.read_bytes()
def sha(b):return hashlib.sha256(b).hexdigest()
def enc(v):return (json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode('utf-8')
def write(p,b):
 assert not p.exists(),str(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
def literal(name,value):return f'assert INTEGRATION[{name!r}]=={value!r}'
schema=json.loads(read(D/'INTEGRATION_RECEIPT_REQUIREMENTS.json'))
new_header='EXPECTED_FILES='+repr(schema['files'])+'\nassert INTEGRATION["files"]==EXPECTED_FILES\n'
for key in ['fixture_pair_freeze','actual_type2','retirement_freeze','factory_freeze','factory_independent_review']:
 new_header+=literal(key,schema[key])+'\n'
new_header+="assert INTEGRATION['physical_integration_source_only'] is True"
packets={}
for key,count,label,stem,old_runner_name,old_archive_name in [
 ('A',1,'DIAG-P5-COLD-JSON-RESTORED1-A','cold_json_restored1','run_candle_failed53_home.py','archive_candle_failed53_home.py'),
 ('B',7,'DIAG-P5-FACTORY-DECLARED-STATS7-A','factory_declared_stats7','run_factory_failed7_home.py','archive_factory_failed7_home.py')]:
 selector_packet=json.loads(read(D/f'SELECTORS_{key}.json'));selectors=tuple(row['selector'] for row in selector_packet['selectors'])
 raw=read(OLD/key/old_runner_name);archive_raw=read(OLD/key/old_archive_name)
 assert sha(raw)==('66f137a9b84a24ac35cb5e38d00ca99648d77266caf23c4a5b81759bd487fcfb' if key=='A' else '7320a47ccdbc7aae190c5883f285707747c133da73013b8129b2ee708d493bfa')
 text=raw.decode('utf-8');header_start=text.index("assert INTEGRATION['path']");header_end=text.index("assert INTEGRATION['physical_integration_source_only'] is True",header_start)+len("assert INTEGRATION['physical_integration_source_only'] is True");old_header=text[header_start:header_end]
 old_label='DIAG-P5-CANDLE-FAILED53-HOME-A' if key=='A' else 'DIAG-P5-FACTORY-FAILED7-HOME-A';old_stem='candle-failed53-home' if key=='A' else 'factory-failed7-home'
 old_select=next(line for line in text.splitlines() if line.startswith('SELECTORS='))
 common=[(f'p5-{old_stem}-a',f'p5-{stem.replace("_","-")}-a'),(f'p5-{old_stem}/',f'p5-{stem.replace("_","-")}/'),(old_label,label)]
 edits=[*common,(old_header,new_header),(old_select,'SELECTORS='+repr(selectors)),("assert before['files'][INTEGRATION['path']]['sha256']==INTEGRATION['after_sha256']",'assert all(before["files"][name]["sha256"]==row["after_sha256"] for name,row in EXPECTED_FILES.items())'),("assert before['files']['tests/unit/ctl/test_stage_a_wiring.py']['sha256']=='97493cba4df6f3046a159c0b51c40a4ffade58bbb4ab12cbadfcea6d1e16b200'","assert before['files']['tests/unit/ctl/test_stage_a_wiring.py']['sha256']=='fd2c2f9e9d2e72e7224a8021f2f274b46160b50d3d56ce5bc17ea7e77497f8d9'"),("'source_freeze':INTEGRATION['source_freeze']","'source_freeze':INTEGRATION['fixture_pair_freeze']"),("'actual_type1':INTEGRATION['actual_type1']","'actual_type2':INTEGRATION['actual_type2']"),("'independent_review':INTEGRATION['independent_review']","'independent_review':INTEGRATION['factory_independent_review']")]
 if key=='A':
  edits.extend([('assert len(literal_inputs)==23 and total_cases==53','assert len(literal_inputs)==1 and total_cases==1'),("'expected_cases':53","'expected_cases':1"),('CANDLE_FAILED54_MINUS_CURRENT_HEALTHY1_NO_OLD14_REPLAY','ONLY_PREVIOUS_COLD_JSON_FAILURE_NO_OLD52_REPLAY')])
 else:
  edits.extend([("assert before['files']['tests/unit/service/test_native_paper_inputs.py']['sha256']=='f1bc7e7f88b2766a2a1fb499d16f14d8ffc6595b47ace8c1edeb0c280cc21194'","assert before['files']['tests/unit/service/test_native_paper_inputs.py']['sha256']=='20b620208cdab41a195340ec5494514fe5821848ca57142cb9a5acca18588823'"),('FACTORY_ORIGINAL_FAILED1_UNRUN6_NO_OLD9_REPLAY','ONLY_FACTORY_ORIGINAL_FAILED1_UNRUN6_DECLARED_STATS_FIXTURE_NO_OLD9_REPLAY')])
 def apply(original,changes):
  result=original.decode('utf-8')
  for old,new in changes:
   assert old in result,old;result=result.replace(old,new)
  restored=result
  for old,new in reversed(changes):
   assert new in restored,new;restored=restored.replace(new,old)
  assert restored.encode('utf-8')==original
  return result.encode('utf-8')
 new=apply(raw,edits)
 archive_edits=[*common]
 if key=='A':archive_edits.append(("assert start['expected_cases']==outer['expected_cases']==53","assert start['expected_cases']==outer['expected_cases']==1"))
 new_archive=apply(archive_raw,archive_edits)
 folder=D/key;runner=folder/f'run_{stem}.py';archiver=folder/f'archive_{stem}.py';write(runner,new);write(archiver,new_archive)
 compile(new,str(runner),'exec');compile(new_archive,str(archiver),'exec')
 def fns(source):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(source).body if isinstance(n,ast.FunctionDef)}
 assert fns(raw)==fns(new) and fns(archive_raw)==fns(new_archive)
 write(folder/'RUNNER.patch',''.join(difflib.unified_diff(raw.decode('utf-8').splitlines(True),new.decode('utf-8').splitlines(True),fromfile=old_runner_name,tofile=runner.name)).encode('utf-8'))
 write(folder/'ARCHIVE.patch',''.join(difflib.unified_diff(archive_raw.decode('utf-8').splitlines(True),new_archive.decode('utf-8').splitlines(True),fromfile=old_archive_name,tofile=archiver.name)).encode('utf-8'))
 proof={'source_runner':sha(raw),'source_archive':sha(archive_raw),'whole_runner_RAW_inverse':True,'whole_archive_RAW_inverse':True,'all_original_helper_function_AST_unchanged':True,'changes':edits,'archive_changes':archive_edits,'maxfail':1,'expected_cases':count,'no_deadline_or_product_guard_changes':True,'public2593_metadata2592_RAW_original845_f108_no_protected_IO_preserved':True,'runtime':'UNRUN','integration_HEAD':'PENDING_ROOT_RECEIPT'}
 write(folder/'DERIVATION_PROOF.json',enc(proof))
 packets[key]={'runner':{'path':str(runner),'sha256':sha(new)},'archive':{'path':str(archiver),'sha256':sha(new_archive)},'proof_sha256':sha(read(folder/'DERIVATION_PROOF.json')),'selector_sha256':sha(read(D/f'SELECTORS_{key}.json')),'label':label,'worktree':str(R/'.claude/worktrees'/('p5-'+stem.replace('_','-')+'-a')),'output':str(R/'.cache'/('p5-'+stem.replace('_','-'))/label),'expected_cases':count,'maxfail':1,'state':'AWAIT_EXACT_ROOT_INTEGRATION_RECEIPT_NO_EXECUTION'}
write(D/'RUNNERS_PENDING_INTEGRATION_FREEZE.json',enc({'status':'PREPARED_SOURCE_ONLY_PENDING_ROOT_HEAD_SCHEMA_CONFIRMATION','schema_sha256':sha(read(D/'INTEGRATION_RECEIPT_REQUIREMENTS.json')),'packets':packets,'parallel_execution':'Only later explicit Root release and original Docker resource/lock availability; otherwise sequential','source_fixtures':schema['files'],'old52_and_old9_not_replayed':True}))
print(json.dumps({'freeze':sha(read(D/'RUNNERS_PENDING_INTEGRATION_FREEZE.json')),'packets':packets},indent=2))
