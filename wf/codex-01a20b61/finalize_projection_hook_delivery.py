"""Publish actual reviewed hook/control bytes; no phase or runtime acceptance."""
from pathlib import Path
import hashlib,importlib.util,json,sys
C=Path('C:/Users/NSDAA/CRYPTO');W=C/'_wf/claude-85437152';O=C/'.cache/integration/p6-pregate-hook-installation-01a20b61/v2-header-fix';R=C/'.claude/worktrees/p6-phase-join-01a20b61'
sha=lambda b:hashlib.sha256(b).hexdigest()
tool=sha((W/'pregate.py').read_bytes());module=sha((W/'strict_projection_guard.py').read_bytes())
assert tool=='15fdb4338dc02e17cba0b00d64136e00f155c1128cb9985a9556f00923d093cc' and module=='88a43925104dd7a1b6b1494a8f3afded66164623f836db9a13348ab82a6a6210'
review=O/'independent-review.json';assert sha(review.read_bytes())=='0ab4cb0faa9d2c6c44dd859f9efd08ce573e5f67af71c615541e56c3370e6681'
for p,digest in [('HOOK-CONTROLS.json','f6503456d5bdcbcf2a2564eac650997e7ee429ce231a9612d9b47d361c5bc7aa'),('C13/ACTUAL-TOOL-CONTROLS.json','c6bce6c9e2fb3fbdc9b687e3bacdd722b06e0752822456699d08dad324abe46d'),('HEADER-CONTROL-GREEN.json','e225242d2ba3b07b1fea6a23b5df0e276506305a171e7749140496ccf164400c')]:assert sha((O/p).read_bytes())==digest
record={'status':'ACTUAL_TOOL_SOURCE_CLOSED0_READY_FOR_EXISTING_QUALIFYING_WORKFLOW','tool_sha256':tool,'module_sha256':module,'review_sha256':sha(review.read_bytes()),'controls':{'actual_integration':27,'actual_historical_policy':13,'new_real_Git_header_causal':1,'same_exact_module_controls_reused':63},'original_policy':'Consumer314/history80573+8bcc and allother originalfunctions/guards/scopes held; measured header-content collision repaired, no exemption','claim_main':'7b31d44a380a4457b028f511b6061f90c306878d','actual_source_test_phase_qualification':False,'owncode_DATA_runtime_auth_added':False,'original_bad_stage':'v1 ec2 actualinstalled/269RED preserved, not relabeled','product_tests_or_full_pregate_run':False}
path=O/'TOOL-DELIVERY.json';assert not path.exists();path.write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
spec=importlib.util.spec_from_file_location('p6_hook_final_workflow',C/'_wf/claude-85437152/qualify.py');assert spec and spec.loader;q=importlib.util.module_from_spec(spec);sys.modules[spec.name]=q;spec.loader.exec_module(q)
archive,digest=q.archive_logs(O,R,'META-P6-PREGATE-PROJECTION-HOOK-CLOSED-20261124')
(O/'ARCHIVE.json').write_bytes((json.dumps({'path':str(archive),'sha256':digest,'scope':'Workflow source/controls only; no qualifying/native/phase result'},sort_keys=True,indent=2)+'\n').encode())
print(json.dumps({'tool_sha256':tool,'module_sha256':module,'delivery_sha256':sha(path.read_bytes()),'archive_sha256':digest}))
