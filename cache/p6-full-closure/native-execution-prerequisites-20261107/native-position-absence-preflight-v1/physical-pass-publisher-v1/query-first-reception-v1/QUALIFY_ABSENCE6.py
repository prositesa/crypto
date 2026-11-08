import ast
import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime';Q=Path(__file__).parent
HEAD='91558c3b3892a9012acb4912feff776a35f738aa';BASE='d8a8e56a667c3c2a37e539f5a10adb89903d694c'
def git(*args):return subprocess.check_output(['git','-C',str(WT),*args]).decode('utf-8').strip()
assert git('rev-parse','HEAD')==HEAD and not git('status','--porcelain=v1')
changed=git('diff','--name-only',BASE,HEAD).splitlines();assert changed==['docs/HANDOFF.md'],changed
pg=json.loads((Q/'SUP8_PG_RECEIPT.json').read_text(encoding='utf-8'));assert pg['exit_code']==0 and pg['clean_unchanged']
assert pg['after']['head']==BASE
assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==v for p,v in pg['after']['inputs'].items())
path='tests/unit/execution/test_position_absence_cut.py';tree=ast.parse((WT/path).read_text(encoding='utf-8'))
pos='test_original_absence_consumer_preserves_actual_owned_corrected_cut';count='test_original_absence_consumer_refuses_bypassed_count_before_any_effect';maximum='test_original_absence_consumer_accepts_inclusive_sql_count_max_as_data'
nodes={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
for name,ids in [(pos,['positive-offset','negative-offset']),(count,['bool','negative','overflow'])]:
    decorators=[d for d in nodes[name].decorator_list if isinstance(d,ast.Call)and isinstance(d.func,ast.Attribute)and d.func.attr=='parametrize'];assert len(decorators)==1
    d=decorators[0];assert ast.literal_eval(d.args[0])!='request'
    assert isinstance(d.args[1],ast.List)and len(d.args[1].elts)==len(ids)
    actualids=next(k.value for k in d.keywords if k.arg=='ids');assert ast.literal_eval(actualids)==ids
assert not nodes[maximum].decorator_list
selectors=[path+'::'+pos+'[positive-offset]',path+'::'+pos+'[negative-offset]',*[path+'::'+count+'['+i+']'for i in ['bool','negative','overflow']],path+'::'+maximum]
scope={'grade':'ROOT_RELEASED_ORIGINAL_ABSENCE6_AFTER_HF_ONLY_PG_REQUALIFICATION','head':HEAD,'base_qualified_pg_head':BASE,'literal_selectors_in_order':selectors,'scope_cases':6,'test_sha256':hashlib.sha256((WT/path).read_bytes()).hexdigest(),'boundaries':'ActualnativeStore/ownedClockprobe and syntheticserver/proofpositionDATA; noSourcepass/absenceexchange/RootREADY/financial/LIVE grant. No sourceedit before actualintendedcause; setup/clock/codec failures distinct.'}
(Q/'ABSENCE6_SCOPE.json').write_text(json.dumps(scope,indent=2)+'\n',encoding='utf-8')
qualification={'grade':'HF_ONLY_SOURCE_INPUT_PG_REUSE_QUALIFIED_NOT_REPLAYED','base':BASE,'head':HEAD,'tree':git('rev-parse','HEAD^{tree}'),'only_changed_paths':changed,'clean':True,'all_other_tracked_bytes_git_equal':True,'prior_pg_receipt_sha256':hashlib.sha256((Q/'SUP8_PG_RECEIPT.json').read_bytes()).hexdigest(),'tool_plans_inputs_unchanged':pg['after']['inputs'],'no_overrides':'No fresh403mypy replay because source/tests/grants/config/tools/plans unchanged; official native receipt willpin actualcurrentHEAD.'}
(Q/'ABSENCE6_PG_INPUTS.json').write_text(json.dumps(qualification,indent=2)+'\n',encoding='utf-8')
qual=(Q/'QUALIFY_NEXT.py').read_text(encoding='utf-8').replace("Q/'NATIVE_SCOPE.json'","Q/'ABSENCE6_SCOPE.json'").replace("Q/'NEXT_INPUTS.json'","Q/'ABSENCE6_HELPERS.json'")
(Q/'QUALIFY_ABSENCE6_HELPERS.py').write_text(qual,encoding='utf-8')
print(json.dumps({'head':HEAD,'diff':changed,'ordered_cases':selectors,'PG':'SOURCE_INPUTS_REUSED_CURRENT_HF_ONLY_NO_OVERRIDES'}))
