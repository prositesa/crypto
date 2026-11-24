from __future__ import annotations
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-risk-config-cycle-01a20b61')
AREA=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-risk-config-cycle-context-01a20b61')
PACK=AREA/'candidate-v1';OUT=AREA/'tracked-adoption-v1';OUT.mkdir(exist_ok=True)
PIN='f6f239c02184088cefeafcc9753ea1f789212484'
CODE='8fc49877567ebf9f05362be66a931586be0b91ba'
CLAIM='55a7739215de1dfad5a0de69feb1be94ea3b48a8'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args: str,check: bool=True) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(['git',*args],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=check)
def write(name: str,value: object) -> None:
    (OUT/name).write_bytes((json.dumps(value,indent=2,sort_keys=True)+'\n').encode())
assert git('rev-parse','HEAD').stdout.decode().strip()==CLAIM
assert not git('status','--porcelain=v1').stdout
assert all(path.startswith('docs/') for path in git('diff','--name-only',CODE,PIN).stdout.decode().splitlines())
assert SHA((PACK/'MANIFEST.json').read_bytes())=='76053257630f70681d69a866b46d0ff53e1cb977c1763e5fb9e4f5f45d023300'
manifest=json.loads((PACK/'MANIFEST.json').read_bytes())
assert SHA((PACK/'ROOT_8FC_CONTEXTUAL_CYCLE.patch').read_bytes())=='083f308f07aeb36774b0bdcf9e75eeaabeb471609fca49ddeb0312f8e86d5ae3'
coverage={'claim_head':CLAIM,'Root_published_claim':'ae7ffd5753/P6-ACTUAL-P5-RELEASED-CYCLE-TEN-CONTEXT-CLAIM-20261124','normal_postclaim_sync_session':63023,'terminal_exit':1,'terminal_before_source_writes':True,'result':'LOCK_HELD','lock_preserved':True,'override_or_force':False}
write('SOURCE-WRITE-COVERAGE.json',coverage)
for path,row in manifest['exact10_paths'].items():
    target=ROOT/path;assert target.resolve().is_relative_to(ROOT.resolve())
    assert (SHA(target.read_bytes()) if target.exists() else None)==row['root_before_sha256'],path
checked=git('apply','--check',str(PACK/'ROOT_8FC_CONTEXTUAL_CYCLE.patch'),check=False)
(OUT/'git-apply-check.txt').write_bytes(checked.stdout+checked.stderr);assert checked.returncode==0
git('apply',str(PACK/'ROOT_8FC_CONTEXTUAL_CYCLE.patch'))
present=manifest['present_candidate_files']
actual={}
for path,row in manifest['exact10_paths'].items():
    target=ROOT/path;after=target.read_bytes() if target.is_file() else None
    assert (SHA(after) if after is not None else None)==row['candidate_after_sha256'],path
    if after is not None:ast.parse(after,filename=path)
    actual[path]={'before_sha256':row['root_before_sha256'],'after_sha256':row['candidate_after_sha256'],'exact_reviewable_candidate':True,'state':'PRESENT' if after is not None else 'DELETED'}
changed=set(git('diff','--no-renames','--name-only').stdout.decode().splitlines())
untracked=set(git('ls-files','--others','--exclude-standard').stdout.decode().splitlines())
assert changed|untracked==set(actual),(changed,untracked)
assert not (ROOT/'src/trader/config/native_runtime.py').exists()
static={}
for name,args in [('ruff',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check',*present]),('format',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--check',*present]),('mypy',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe','--cache-dir',str(OUT/'mypy-cache'),*present])]:
    result=subprocess.run(args,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (OUT/(name+'.txt')).write_bytes(result.stdout)
    static[name]={'command':args,'exit':result.returncode,'sha256':SHA(result.stdout)}
proof=AREA/'contract-proof/contract-proof.json';assert SHA(proof.read_bytes())=='23f98c3ae9f763ad2095d918bc029c294dc890cc1a2886e0a6cd2429dd11a452'
guard={'status':'ACTUAL_ADOPTED_REALPATH_STATIC9_GREEN_RUNTIME_UNRUN' if all(row['exit']==0 for row in static.values()) else 'ACTUAL_ADOPTED_STATIC_RED_RUNTIME_UNRUN','pinned_base':PIN,'code_base':CODE,'claim_head':CLAIM,'worktree':str(ROOT),'exact10_paths':actual,'present9':present,'outside10_source_changed':False,'exact_pinned_non_document_tree_equals_CODE8fc':True,'deletion_and107line_move_exact':True,'body_caller_sameKey_and12_assertion_proof_reused_by_exact_ALL9_byte_association':SHA(proof.read_bytes()),'inherited_Root_match_record_and_all_other_financial_private_bodies_held':True,'P5_Storeperformance_and_P7_seven_and_prior9_paths_touched':False,'whole_P5_financial_file_copied':False,'old_d72_candidate_used':False,'opaque_getter_argument_ABI_not_proved':'same actual selected Key only; Callable[...,object] port limitation preserved','static_actual_realpaths':static,'source_write_coverage_sha256':SHA((OUT/'SOURCE-WRITE-COVERAGE.json').read_bytes()),'runtime_Docker_fullPG_DIAG_native_SSH':'UNRUN','SAME_actual_contextual_source_review':'PENDING_AFTER_CLEAN_PUSH_RETURN','P5release_source_and_component_review':'97a7/726/current7e/607f; source provenance only not Root acceptance'}
write('SOURCE-GUARD.json',guard)
print(json.dumps({'status':guard['status'],'guard_sha256':SHA((OUT/'SOURCE-GUARD.json').read_bytes()),'static':{name:row['exit'] for name,row in static.items()},'deleted_old_module':True,'all9_exact_cache':True}))
assert all(row['exit']==0 for row in static.values())
