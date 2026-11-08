from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
R=Path('C:/Users/NSDAA/CRYPTO')
Q=Path(__file__).parent
old=json.loads((Q/'pg2/PG_RECEIPT.json').read_text(encoding='utf-8'))
p=json.loads((Q/'PASS_CARRIER.json').read_text(encoding='utf-8'))
assert old['source_command_exit']==0 and old['clean_unchanged'] is True
def git(*args): return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
now={'head':git('rev-parse','HEAD'),'status':git('status','--porcelain=v1'),'mergebase':git('merge-base','HEAD','origin/main'),'origin_main':git('rev-parse','origin/main'),'tools':{name:hashlib.sha256((R/name).read_bytes()).hexdigest() for name in old['before']['tools']},'canonical_plans':{name:hashlib.sha256((R/name).read_bytes()).hexdigest() for name in old['before']['canonical_plans']},'worktree_decisions':{name:hashlib.sha256((W/name).read_bytes()).hexdigest() for name in old['before']['worktree_decisions']}}
assert now['head']==p['carrier'] and now['status']==''
for key in ('mergebase','tools','canonical_plans','worktree_decisions'):
    assert now[key]==old['before'][key],key
paths=git('diff','--name-only',old['before']['origin_main'],now['origin_main']).splitlines()
assert paths in ([],['docs/HANDOFF.md']),paths
p.update({'current_effective_inputs':now,'all_current_tool_plan_decision_mergebase_equal_to_clean_pg2':True,'aux_current_main_changed_paths':paths,'original_clean_pg2_unchanged':True,'qualification':'PENDING_ROOT_EXACT_DOC_CARRIER_INPUT_EQUIVALENCE_ONLY; currentHEAD differs onlytaskHFresult. No source/test/tool/plan/lease/API change or159replay.'})
(Q/'PASS_CARRIER_INPUTS.json').write_text(json.dumps(p,indent=2)+'\n',encoding='utf-8')
print(json.dumps(p,indent=2))
