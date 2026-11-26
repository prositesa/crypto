"""Publish explicit bounded H3 contextual adoption custody; no source/runtime edits."""
import hashlib
import json
import subprocess
from pathlib import Path

C=Path('C:/Users/NSDAA/CRYPTO')
S=C/'.cache/integration/p6-h3-gate-read-adoption-01a20b61/v1'
A=Path(__file__).parent/'h3-contextual-return-to-p5-20261126'
assert not A.exists();A.mkdir()
base='b346b4e45747f393d289a8195156d1d29ac347e1'
head='e9f4821e4ac92dca2b56e7210bcab0f3e0d957b9'
paths=['scripts/linux_gate.py','scripts/linux_si9_root_control.py','tests/unit/service/paper_gate_native_controls.py','tests/unit/scaffold/test_linux_gate_precondition.py','tests/unit/scaffold/test_linux_si9_root_control.py']
def git(*args): return subprocess.run(['git','--no-optional-locks',*args],cwd=C,capture_output=True,check=True).stdout
def sha(raw): return hashlib.sha256(raw).hexdigest()
ret=json.loads((S/'SOURCE-RETURN.json').read_bytes())
assert ret['writer_stopped'] and ret['tested_final_code']==head
patch=git('diff',base,head,'--',*paths)
assert sha(patch)=='49532fa59a2e78156fe094afe23bd02eb0c91e5b9edf5d46b2c0ae042cea3650'
assert patch==(S/'source5.patch').read_bytes()
helper=git('show',head+':'+paths[2])
assert sha(helper)=='c55c20ec289242c6b2bee0a70992337269e07f8a999345dae951bf9d0b81bf35'
(A/'paper_gate_native_controls.py').write_bytes(helper)
release={'state':'EXPLICIT_TEMPORARY_EXCLUSIVE_WRITE_RELEASE_FOR_CONTEXTUAL_H3_ADOPTION_ONLY','from':'RootP6 Codex01a20b61/win-naji','to':'RootP5 Codex01a20925/win-naji and SAME named active author','authority':'Root explicit 2026-11-26 release after Source5 RETURN; not a request for another ACK','tested_code_head':head,'tested_code_tree':ret['tested_final_tree'],'base_head':base,'paths':paths,'patch_path':str(S/'source5.patch'),'patch_sha256':sha(patch),'new_helper_path':str(A/'paper_gate_native_controls.py'),'new_helper_sha256':sha(helper),'source_return_path':str(S/'SOURCE-RETURN.json'),'source_return_sha256':sha((S/'SOURCE-RETURN.json').read_bytes()),'exclusive_shared_script_write':['scripts/linux_gate.py','scripts/linux_si9_root_control.py'],'scope':'ONLY contextual adoption of these exact H3 hunks/newhelper and two bounded expectation/own-FD test hunks. Preserve all current P5 shared-script and active financial changes. This patch excludes Source6 stop/diagnostic/consumer fixes.','P6_pause':'RootP6 and its author pause Gate/SI9 hunk edits/performance CODE until explicit P5 contextual RETURN; read-only plan allowed. Ordinary adoption of already returned frozen source is allowed, not a concurrent hunk edit.','forbidden':'No writes to RootP6 branch/carrier/native/frozen/canonical CACHE, no whole old Gate/SI9 files, no new workflow/build, no clock/FD/Root/retirement/source/judge waiver, no CP4/installed/native/phase grant.','qualification':ret['test_only_B1'],'historical_A947_A8':'RED2+1438 preserved; genuine own-FD controls passed there; no union qualification','corrective_source_review':'ac2623b9389283777c46740d84e4f445d7307e12e89c0563f9915a9f4560a54e','actual_native_gate_read':'UNRUN','P5_can_continue':'Contextual adoption now; no formal P6 closure wait. Original dedicated test3 authority/producer/current-source/artifact contracts remain theirs.','other_scopes':'PPS2defs return7ae2 and protected-three NativePaper/PFS/receiver HYG request remain separate; no implicit other lease.'}
with (A/'RELEASE.json').open('x',encoding='utf-8',newline='\n') as stream: json.dump(release,stream,indent=2,sort_keys=True);stream.write('\n')
print(json.dumps({'release':str(A/'RELEASE.json'),'sha256':sha((A/'RELEASE.json').read_bytes()),'patch':release['patch_path'],'patch_sha256':sha(patch),'source_or_target_edits':False}))
