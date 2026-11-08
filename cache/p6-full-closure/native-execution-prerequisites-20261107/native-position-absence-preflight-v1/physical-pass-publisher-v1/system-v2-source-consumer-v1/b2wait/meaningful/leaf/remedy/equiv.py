from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent/'pg'
receipt=Q/'PG_RECEIPT.json'
p=json.loads(receipt.read_text(encoding='utf-8'))
before=p['before']; after=p['after']
assert p['source_command_exit']==0 and p['clean_unchanged'] is False
changed=[key for key in before if before[key]!=after[key]]
assert changed==['origin_main'],changed
def git(*args): return subprocess.check_output(['git',*args],cwd=W)
paths=git('diff','--name-only',before['origin_main'],after['origin_main']).decode('utf-8').splitlines()
assert paths==['docs/HANDOFF.md'],paths
diff=git('diff','--no-ext-diff','--unified=1',before['origin_main'],after['origin_main'],'--','docs/HANDOFF.md')
(Q/'AUX_MAIN_HF.diff').write_bytes(diff)
assert git('rev-parse','HEAD').decode().strip()==before['head']
assert git('status','--porcelain=v1').decode().strip()==''
assert hashlib.sha256(git('ls-files','--stage')).hexdigest()==before['index']
log=(Q/'PREGATE.log').read_text(encoding='utf-8')
command=next(line.strip() for line in log.splitlines() if 'run_with_receipt.py' in line)
affected=command.split(' -- ',1)[1].split()
assert len(affected)==159,len(affected)
(Q/'AFFECTED_ARGV.json').write_text(json.dumps(affected,indent=2)+'\n',encoding='utf-8')
packet={'grade':'SUPPLEMENTAL_BASELINE_DOC_ONLY_INPUT_EQUIVALENCE_PENDING_ROOT_DISPOSITION','actual_source_command_exit':0,'printed_affected_path_count':159,'original_outer_receipt_clean_unchanged':False,'original_receipt_unchanged_sha256':hashlib.sha256(receipt.read_bytes()).hexdigest(),'original_log_sha256':hashlib.sha256((Q/'PREGATE.log').read_bytes()).hexdigest(),'changed_identity_keys':changed,'before_origin_main':before['origin_main'],'after_origin_main':after['origin_main'],'all_source_HEAD_tree_index_status_mergebase_tool_plans_decisions_equal':True,'actual_origin_main_changed_paths':paths,'exact_diff_sha256':hashlib.sha256(diff).hexdigest(),'current_source_still_frozen_clean':True,'HF_semantics':'Only Root result/queue and status summaries: S9four RED, Rootpin native start, Recon9f SOURCE-only review and pendingPG. No B2 source/lease/API/oracles/tool/plan amendment. Parent independently reviews exact diff; original unqualified receipt is never relabeled.','native':'Not launched; Root only B2none FIRST after independent disposition. No replay159.'}
(Q/'EQUIVALENCE.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps(packet,indent=2))
