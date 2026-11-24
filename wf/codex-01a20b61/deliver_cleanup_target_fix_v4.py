from __future__ import annotations
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-architecture-reconcile-01a20b61')
AREA=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61')
OUT=AREA/'cleanup-mutant-target-v4'
HEAD='5cbf5c8688e7af337eb54aa23f486c96f2235567';BASE='1e41a9695b45b78554747f8a31b103f5590adfc2'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args: str) -> bytes:
    return subprocess.run(['git',*args],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True).stdout
assert git('rev-parse','HEAD').decode().strip()==HEAD==git('rev-parse','origin/codex/p6-architecture-reconcile-01a20b61').decode().strip()
assert not git('status','--porcelain=v1')
paths={'tests/architecture/test_tripwires.py','docs/HANDOFF.md','docs/spec/lessons.md','docs/spec/mistakes-ledger.md'}
assert set(git('diff','--name-only',BASE,HEAD).decode().splitlines())==paths
record={'status':'ACTUAL_CLEAN_PUSHED_TEST_ONLY_TARGET_FIX_ROOT_ONE_NODE_RERUN_READY','head':HEAD,'base_head':BASE,'branch':'codex/p6-architecture-reconcile-01a20b61','worktree':str(ROOT),'only_test_code_path':'tests/architecture/test_tripwires.py','only_changed_test_function':'test_listener_grant_refuses_inherited_tls_boundary_corruptions','source_guard_sha256':SHA((OUT/'SOURCE-GUARD.json').read_bytes()),'actual_failed_original_archive_sha256':'45db97180d3c47eb5571ee5f060b0f2e002a965214d317fa86801231693a2ceb','same_source_review_carried_by_Root':'a728f88631fc76fb6685b5a644ea51b9edacdca314d126dcfc7f90f456309c5b','static_actual_realpath':'AST_RUFF_FORMAT_NORMAL_STRICT_MYPY1_GREEN','production_rules_guard_and_other_test_function_bytes_held':True,'prior123GREEN_inputs_reused':True,'runtime_by_helper':'UNRUN','Root_rerun_only':'tests/architecture/test_tripwires.py::test_listener_grant_refuses_inherited_tls_boundary_corruptions[cleanup]','new_independent_review':'NOT_REQUIRED_TEST_ONLY_ROOT_CONTEXT_CARRY','source_custody':'EXPLICITLY_RETURNED_TO_ROOT_TEST_FILE_FUNCTION_NO_HELPER_WRITER','no_P5_native_SSH_tool_or_rule_changes':True}
(OUT/'SOURCE-DELIVERY.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
members={name:(OUT/name).read_bytes() for name in ['SOURCE-DELIVERY.json','SOURCE-GUARD.json','ORIGINAL-FAILURE.json','ruff.txt','format.txt','mypy.txt','scoped-cleanup-mutant.DATA.py']}
members['test-only-delta.patch']=git('diff',BASE,HEAD)
archive=OUT/'DELIVERY-5CBF.zip';assert not archive.exists()
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,raw in members.items():z.writestr(name,raw)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and set(z.namelist())==set(members)
    assert all(z.read(name)==raw for name,raw in members.items())
archive_record={'path':str(archive),'sha256':SHA(archive.read_bytes()),'members':len(members),'CRC_all_member_bytes_verified':True}
(OUT/'DELIVERY-ARCHIVE.json').write_bytes((json.dumps(archive_record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'head':HEAD,'delivery_sha256':SHA((OUT/'SOURCE-DELIVERY.json').read_bytes()),'guard_sha256':record['source_guard_sha256'],'archive':archive_record,'custody':'RETURNED_ROOT','runtime':'UNRUN'}))
