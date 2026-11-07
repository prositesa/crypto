from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p6-installed-registry-control'
SOURCE='a1a57aac8b35b8f7680c125bb738eadd0d527d5c';BASE='508ebc0c64473169af21665784e930888ba4a4bd'
def git(work,*args):return subprocess.check_output(['git',*args],cwd=work,encoding='utf-8').strip()
ready=json.loads((Q/'SOURCE_READY.json').read_text(encoding='utf-8'))
assert ready['head']==SOURCE
assert not git(WORK,'status','--porcelain')
assert git(WORK,'diff','--name-only',SOURCE,'HEAD').splitlines()==['docs/HANDOFF.md']
for name,pin in ready['source_pins'].items():assert hashlib.sha256((WORK/name).read_bytes()).hexdigest()==pin
prior=json.loads((ROOT/'.cache/p6-full-closure/native-image-channel-profile-20261107/ROOT_INSTALLED_REGISTRY_SEVEN_FILE_REVIEW.json').read_text(encoding='utf-8'))
for name,pin in prior['pins'].items():assert hashlib.sha256((WORK/name).read_bytes()).hexdigest()==pin
old_counts={}
for name in ['tests/unit/scaffold/test_linux_gate_router.py','tests/unit/scaffold/test_linux_si9_root_control.py']:
    old=ast.parse(git(WORK,'show',BASE+':'+name));new=ast.parse((WORK/name).read_text(encoding='utf-8'))
    named=lambda tree:{n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
    a,b=named(old),named(new)
    assert all(b.get(n)==body for n,body in a.items());old_counts[name]=len(a)
control=ast.parse((WORK/'scripts/linux_si9_root_control.py').read_text(encoding='utf-8'))
oracle_names={'_metadata_read','_metadata_retirement','_metadata_oracle_case','_metadata_oracle'}
nodes=[n for n in control.body if isinstance(n,ast.FunctionDef) and n.name in oracle_names]
assert len(nodes)==4
oracle_hash=hashlib.sha256(ast.dump(ast.Module(body=nodes,type_ignores=[]),include_attributes=False).encode()).hexdigest()
assert oracle_hash=='c85cfddc36f2186cb0f9efe60008c1cbf85cc9c6ed5a179d2ab13b8000d0e538'
assert sum(isinstance(n,ast.Assert) for f in nodes for n in ast.walk(f))==15
result=json.loads((Q/'ACTUAL_ORDINARY20_RESULT.json').read_text(encoding='utf-8'))
assert result['source_head']==SOURCE and result['passed']==20 and result['afterguard_errors']==[]
assert result['raw_log_sha256']=='d756c37115070f5f7f42c43aaf83eccd68e2938e295ecfc4f2b6e1fd7ba3b859'
review={'status':'ROOT_INDEPENDENT_WHOLE_FOUR_FILE_INTEGRATED_REVIEW_CLOSED_ZERO','source_head':SOURCE,'current_docs_head':git(WORK,'rev-parse','HEAD'),'base':BASE,'source_pins':ready['source_pins'],'unchanged_registry_seven_pins':prior['pins'],'original_test_named_nodes_exact':old_counts,'oracle_ast_sha256':oracle_hash,'oracle_assertions':15,
 'boundaries_reviewed':[
 'Exact RouterJob/parser/step/inner-main/strict findings distinguish the new fixed metadata purpose from the unchanged maintenance purpose. No arbitrary Root command, argument, path, FD or pytest API; no ordinary leg floor waiver.',
 'Separate fixed packet path, exact8 artifacts, actual full Git/source/ZIP and168 original producer inputs. The eighth public artifact is re-derived by the original captured build_image_context helper with only its exact ast import allowed. Original seven distribution/wheel validations remain unchanged.',
 'New fixed seventh prefix is precreated and captured Root:1001/0750 before children. Other prefix guards remain strict. Metadata reads require actual Root/core0440 singlelink file custody, held FD/path/bytes stability and original bound.',
 'Actual installed IMAGE bytes, original native vps Role transition, original publisher/native parser and source JSON tables are exercised. Registry rows/counts/hashes and policy body are exact. No key/slot/init/factory/deploy claim. Original setpriv1010 command execution is real; no independently measured child UID receipt is asserted.',
 'The complete fixed oracle runs in an owned child monitored by the original operation timer/_wait. Exact internally owned small-pipe lock receipt is accepted only after successful child/parser/Role retirement; absent/malformed receipt cannot adopt a lock. Original shared180+cleanup2/subreaper/census/pidfd/native waits remain.',
 'Both policy and registry foreign same-custody replacement refusals preserve the exact oracle-owned replacement; only that held replacement is removed by its oracle creator. Parent retirement permits only the captured original empty Root0:0 singlelink0600 policy.lock. Foreign siblings or identity/descendant uncertainty keep namespace retirement unconfirmed.',
 'Final native fence proves ECHILD plus all original6 and new7th prefix absence before owned namespace retirement. Original maintenance oracle18/seven payloads and three earlier unknown namespaces are neither replayed nor adopted.'
 ],'ordinary20':result,'source_ready_for_coherent_packet_and_caller_review':True,'installed_target_invocation_released':False,'remaining':'E11 must bind exact current real Git head/full source/ZIP/ordered inventory/168inputs/eightpayload packet and original canonical-cache collector caller. Root checks that concrete caller/cohort before ONE native installed-metadata invocation. Current whole acceptance/release/full5/6 remain open.','phase_accepted':False}
review_path=Q/'ROOT_INTEGRATED_FOUR_FILE_SOURCE_REVIEW.json'
review_path.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
for name,pin in ready['source_pins'].items():assert hashlib.sha256((WORK/name).read_bytes()).hexdigest()==pin
print(json.dumps({'status':review['status'],'source':SOURCE,'receipt_sha256':hashlib.sha256(review_path.read_bytes()).hexdigest(),'target_released':False,'old_test_nodes':old_counts}),flush=True)
