from pathlib import Path
import json,subprocess,hashlib
Q=Path(__file__).parent;W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings');p=Q/'PG_FIXED_8B.json';v=json.loads(p.read_text(encoding='utf-8'))
before,after=v['before'],v['after'];changed=[key for key in before if before[key]!=after[key]];assert v['exit']==0 and changed==['origin_main'],changed
def git(*a):return subprocess.run(['git',*a],cwd=W,capture_output=True,check=True).stdout.decode().strip()
assert git('rev-parse','HEAD')==before['head'];assert not git('status','--porcelain')
oldbase=git('merge-base',before['head'],before['origin_main']);newbase=git('merge-base',after['head'],after['origin_main'])
assert oldbase==newbase==before['effective_base']==after['effective_base']
log=(Q/'PG_FIXED_8B.log').read_bytes();assert hashlib.sha256(log).hexdigest()==v['log_sha256']
assert b'PREGATE GREEN (static)' in log and b'171 affected paths' in log
result={'grade':'TOOL_STATIC_GREEN_171_EFFECTIVE_INPUTS_QUALIFIED_NOT_NATIVE','head':before['head'],'original_receipt_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'original_wrapper_identity_mismatch_retained':True,'only_changed_field':'origin/main moving sharedref','before_origin_main':before['origin_main'],'after_origin_main':after['origin_main'],'same_effective_merge_base':oldbase,'source_tree_index_tool_plans_decisions_clean_identical':True,'log_sha256':v['log_sha256'],'printed_affected_scope':v['printed_affected_scope'],'native':0,'no_replay':'no source/tool/effective-base/input change; original mismatched wrapper preserved separately'}
raw=(json.dumps(result,indent=2)+'\n').encode();(Q/'PG_EFFECTIVE_INPUTS_8B_QUALIFIED.json').write_bytes(raw);print(json.dumps({'sha256':hashlib.sha256(raw).hexdigest(),'tool_exit':0,'static_paths':171,'only_drift':changed}))
