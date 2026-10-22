"""Read final source/static artifact closure only, no imports or test execution."""
import hashlib
import json
from pathlib import Path

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[5]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
packet=read(BASE/'packet.json')
assert sha(BASE/'packet.json')=='f9eb9110cb077b1c36ff8b6e19c3ba53a0be8132a249b4bd475b4647f5965a6f'
assert sha(BASE/packet['evidence']['path'])==packet['evidence']['sha256']
evidence=read(BASE/packet['evidence']['path'])
assert len(evidence)==packet['evidence']['entries']==110
for rel,h in evidence.items():assert sha(BASE/rel)==h,(rel,'evidence')
own=BASE/'source-three-inverse-independent-peer-r11-v1.json'
assert sha(own)=='fa4eb38cbc73a30daae2957c83b6fe37464fe69c9faa6dbde2bd95e4585db3f1'
proof=read(own)
assert proof['candidate_pins']==packet['candidate_pins'] and proof['preimage_pins']==packet['preimage_pins']
inventory=lambda folder:{p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file()}
assert inventory(BASE/'candidate')==inventory(BASE/packet['frozen_candidate'])==packet['candidate_pins']
assert inventory(BASE/'preimages')==packet['preimage_pins']
for rel,h in packet['preimage_pins'].items():assert sha(ROOT/rel)==h
stats=BASE/packet['final_statics']['path']
assert sha(stats)==packet['final_statics']['sha256']=='6f9c728dc79f9fff5270d61df2e3cd9d88d0864488ba6ba03fa318eb6b696ba5'
receipt=read(stats)
folder=stats.parent
assert receipt['exit']==0 and receipt['source_actual_preimages_before_after_exact']
assert receipt['candidate_pins']==packet['candidate_pins'] and receipt['preimages']==packet['preimage_pins']
assert receipt['functional_runs_collection_or_product_imports']==0 and not receipt['root_repo_or_account_mounts']
assert sha(folder/'closure-pins.json')==receipt['closure_pins_sha256']
closure=read(folder/'closure-pins.json')
assert len(closure)==receipt['closure_files']==packet['final_statics']['source_closure_files']==36
assert inventory(folder/'source')=={rel:row['sha256'] for rel,row in closure.items()}
assert {rel:row['sha256'] for rel,row in closure.items() if row['candidate']}==packet['candidate_pins']
for rel,row in closure.items():
    assert sha(ROOT/rel)==row['actual_preimage_sha256']
    if not row['candidate']:assert row['actual_preimage_sha256']==row['sha256']
command=receipt['command'];start=read(folder/'start.json')
assert start['command']==command and start['candidate_pins']==packet['candidate_pins']
assert command[:4]==['docker','run','--rm','--pull=never']
for flag,value in (('--platform','linux/amd64'),('--network','none'),('--user','1000:1000'),('--memory','1g'),('--cap-drop','ALL'),('--security-opt','no-new-privileges'),('--workdir','/source'),('--entrypoint','/opt/venv/bin/python')):
    assert command[command.index(flag)+1]==value
assert '--read-only' in command and '--privileged' not in command
assert [command[n+1] for n,arg in enumerate(command) if arg=='--mount']==['type=bind,source='+str(folder/'source')+',target=/source,readonly','type=bind,source='+str(folder)+',target=/control,readonly']
assert command[command.index('--env')+1]=='LC_ALL=C.UTF-8'
image='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
assert command[command.index(image)+1:]==['-I','-B','-X','utf8=1','/control/run_inner.py']
assert receipt['image']==start['image']==image
assert sha(folder/'stdout.txt')==receipt['stdout_sha256'] and sha(folder/'stderr.txt')==receipt['stderr_sha256']
assert not (folder/'stderr.txt').read_bytes()
lines=(folder/'stdout.txt').read_text(encoding='utf-8').splitlines()
payloads=[json.loads(line.split(' ',1)[1]) for line in lines if line.startswith('VENUE_REPAIR_STATIC_RESULT ')]
assert len(payloads)==1 and payloads[0]==receipt['proof']
payload=payloads[0]
assert payload['original_HYG_scope_findings']==[] and payload['waivers']==[]
assert payload['product_imports_test_collection_or_functional_runs']==0 and payload['python'].startswith('3.14.8 ') and payload['machine']=='x86_64' and payload['uid']==1000 and payload['HOME']=='/home/tester'
targets=list(packet['candidate_pins'])
commands=[['/opt/venv/bin/ruff','check','--no-cache','--config','/tmp/source/pyproject.toml',*targets],['/opt/venv/bin/ruff','format','--check','--no-cache','--config','/tmp/source/pyproject.toml',*targets],['/opt/venv/bin/mypy','--strict','--follow-imports=silent','--no-incremental','--cache-dir=/tmp/mypy','--config-file','/tmp/source/pyproject.toml',*targets]]
assert [row['command'] for row in payload['tools']]==commands
assert [row['exit'] for row in payload['tools']]==[0,0,0]
for row in payload['tools']:
    assert hashlib.sha256(row['stdout'].encode('utf-8')).hexdigest()==row['stdout_sha256']
    assert hashlib.sha256(row['stderr'].encode('utf-8')).hexdigest()==row['stderr_sha256']
result={'status':'CLEAR_EXACT_THREE_PATH_CACHE_SOURCE_STATIC_PREPARATION_FOR_ROOT_ACTUAL_REVIEW','reviewer':'/root/r11_feasibility','packet_sha256':sha(BASE/'packet.json'),'evidence110_all_exact':True,'own_independent_whole_module_inverse_sha256':sha(own),'candidate3_frozen3_and_actualpreimage3_exact_now':True,'candidate_pins':packet['candidate_pins'],'statics_receipt_sha256':sha(stats),'static36closure_candidate3_original33_exact':True,'Ruff_check_format_strict_exits':[0,0,0],'strict_scope':'Direct3 targets --strict --follow-imports=silent; not whole-project mypy acceptance','original_HYG_scope_findings':[],'full_author_harness_and_inner_read':True,'scanner_harness_limit':'Static-only original architecture scanners use metadata tests.conftest.PROJECT_ROOT shim; no functional production-import or pytest assertion, no runtime result donated. Immutable original scanner code and closure pinned.','source_and_oracle_assessment':proof['source_semantics']+' '+proof['architecture_semantics']+' '+proof['domain_tests'],'historical_RED_preserved':packet['history'],'forecast165_not_collected_or_executed':True,'findings':[],'actual_adoption_or_functional_acceptance':False,'whole_or_full_R11_acceptance':False,'review_operations':'Stdlib completed artifact/source AST/hash inspection only; no product imports/collection/tests/tool rerun or actual/HF/SAME2/Git/sync writes. Root owns claim/adoption/runtime.','auditor_sha256':sha(Path(__file__))}
out=BASE/'source-static-completed-independent-peer-r11-v1.json'
assert not out.exists()
out.write_bytes((json.dumps(result,indent=2)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out),'status':result['status']}))
