from __future__ import annotations
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-risk-config-cycle-01a20b61')
AREA=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-risk-config-cycle-context-01a20b61')
PACK=AREA/'candidate-v1';OUT=AREA/'tracked-adoption-v1'
HEAD='a8005dfa746d94f441cad5c02bf6ebbfa3bdb548';PIN='f6f239c02184088cefeafcc9753ea1f789212484'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args: str,check: bool=True) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(['git',*args],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=check)
assert git('rev-parse','HEAD').stdout.decode().strip()==HEAD==git('rev-parse','origin/codex/p6-risk-config-cycle-01a20b61').stdout.decode().strip()
assert not git('status','--porcelain=v1').stdout
manifest=json.loads((PACK/'MANIFEST.json').read_bytes());guard=json.loads((OUT/'SOURCE-GUARD.json').read_bytes())
assert guard['status']=='ACTUAL_ADOPTED_REALPATH_STATIC9_GREEN_RUNTIME_UNRUN'
paths=set(manifest['exact10_paths']);docs={'docs/HANDOFF.md','docs/spec/lessons.md','docs/spec/mistakes-ledger.md'}
assert set(git('diff','--no-renames','--name-only',PIN,HEAD).stdout.decode().splitlines())==paths|docs
assert set(path for path in git('diff','--no-renames','--name-only',guard['code_base'],HEAD).stdout.decode().splitlines() if not path.startswith('docs/'))==paths
for path,row in manifest['exact10_paths'].items():
    result=git('show',f'{HEAD}:{path}',check=False)
    assert (SHA(result.stdout) if result.returncode==0 else None)==row['candidate_after_sha256']
old_imports=git('grep','-n','-F','trader.config.native_runtime',HEAD,'--','src','scripts','tests',check=False)
assert old_imports.returncode==1 and not old_imports.stdout
(OUT/'old-module-importer-check.txt').write_bytes(old_imports.stdout+old_imports.stderr)
record={'status':'ACTUAL_CLEAN_PUSHED_CURRENT_CONTEXT_CYCLE10_READY_FOR_SAME_REVIEW','head':HEAD,'base_head':PIN,'code_base':guard['code_base'],'claim_head':guard['claim_head'],'Root_claim':'ae7ffd5753','branch':'codex/p6-risk-config-cycle-01a20b61','worktree':str(ROOT),'exact10_paths':guard['exact10_paths'],'present9':guard['present9'],'coordination_docs_only':sorted(docs),'all_outside10_non_document_paths_byte_held':True,'old_module_deleted_and_no_old_qualified_importers':True,'same6_current_import_sites_and107line_move_exact':True,'actual9_bytes_bound_to_body_caller_Key_assertion_inverses':'23f98c3ae9f763ad2095d918bc029c294dc890cc1a2886e0a6cd2429dd11a452','source_guard_sha256':SHA((OUT/'SOURCE-GUARD.json').read_bytes()),'source_write_coverage_sha256':SHA((OUT/'SOURCE-WRITE-COVERAGE.json').read_bytes()),'CACHE_manifest7605_patch083f_applied_exactly':True,'actual_realpath_static':'AST_RUFF9_FORMAT9_NORMAL_STRICT_MYPY9_GREEN','P5_actual_source_release_component_provenance':'97a7/726/current7e/CLOSED0_SOURCE607f; Root actual contextual review pending','opaque_getter_argument_ABI_not_proved':guard['opaque_getter_argument_ABI_not_proved'],'no_Storeperformance_P7seven_prior9_or_sharedtool_writes':True,'no_Runtime_fullPG_DIAG_Docker_native_SSH':True,'source_custody':'EXPLICITLY_RETURNED_ALL_TEN_PATHS_TO_ROOT_NO_HELPER_WRITER','pending':['SAME integrated actual contextual source review on a800','Root prescribed official changed-importer/owner-positive/affected Linux before whole integration scope','P5/PAPER/native/phase/release/deploy acceptance remains OPEN']}
(OUT/'SOURCE-DELIVERY.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
members={}
for name in ['SOURCE-DELIVERY.json','SOURCE-GUARD.json','SOURCE-WRITE-COVERAGE.json','ruff.txt','format.txt','mypy.txt','git-apply-check.txt','old-module-importer-check.txt']:
    members['evidence/'+name]=(OUT/name).read_bytes()
members['evidence/contract-proof.json']=(AREA/'contract-proof/contract-proof.json').read_bytes()
members['evidence/independent-combined-review-7e.json']=(PACK/'p5-release-evidence/independent-combined-review-7e.json').read_bytes()
members['evidence/CACHE-MANIFEST.json']=(PACK/'MANIFEST.json').read_bytes()
members['ROOT-current-context.patch']=git('diff','--binary','--find-renames=100%',PIN,HEAD).stdout
for path in guard['present9']:
    members['source/'+path]=git('show',f'{HEAD}:{path}').stdout
archive=OUT/'ACTUAL-CYCLE-TEN-A800.zip';assert not archive.exists()
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,raw in members.items():z.writestr(name,raw)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and set(z.namelist())==set(members)
    assert all(z.read(name)==raw for name,raw in members.items())
archive_record={'path':str(archive),'sha256':SHA(archive.read_bytes()),'members':len(members),'CRC_unique_names_all_member_bytes_verified':True,'head':HEAD,'runtime':'UNRUN'}
(OUT/'DELIVERY-ARCHIVE.json').write_bytes((json.dumps(archive_record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'head':HEAD,'delivery_sha256':SHA((OUT/'SOURCE-DELIVERY.json').read_bytes()),'source_guard_sha256':record['source_guard_sha256'],'archive':archive_record,'custody':'ALL10_RETURNED_ROOT','runtime':'UNRUN'}))
