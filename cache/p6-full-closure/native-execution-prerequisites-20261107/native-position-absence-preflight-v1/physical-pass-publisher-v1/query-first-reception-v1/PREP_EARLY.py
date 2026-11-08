import ast
import hashlib
import json
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
path='tests/unit/service/test_native_recon_adoption.py'
name='test_original_source_early_reception_survives_discard_before_later_query_commit'
node=next(n for n in ast.parse((WT/path).read_text(encoding='utf-8')).body if getattr(n,'name',None)==name)
assert not node.decorator_list
scope={'grade':'ROOT_RELEASED_ORIGINALLY_UNRUN_EARLIEST_SINGLE_AST_ONLY','head':'b31a4cd2c6050544d2e6b5c681a8206f3afa4522',
 'literal_selectors_in_order':[path+'::'+name],'scope_cases':1,'test_function_ast_sha256':hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest(),
 'prerequisite':'Actual original healthy partial/full positivesPASS from20current, cleanunchanged PG and tools/plans. No earliestproductfixbeforeactualcause.'}
(Q/'EARLY_SCOPE.json').write_text(json.dumps(scope,indent=2)+'\n',encoding='utf-8')
q=(Q/'QUALIFY_NEXT.py').read_text(encoding='utf-8').replace("Q/'NATIVE_SCOPE.json'","Q/'EARLY_SCOPE.json'").replace("Q/'NEXT_INPUTS.json'","Q/'EARLY_INPUTS.json'")
(Q/'QUALIFY_EARLY.py').write_text(q,encoding='utf-8')
run=(Q/'RUN20.py').read_text(encoding='utf-8').replace("LABEL='SOURCE-QUERY-ORAC20-b31a'","LABEL='SOURCE-QUERY-EARLY-b31a'").replace("Q/'SCOPE20.json'","Q/'EARLY_SCOPE.json'").replace("Q/'SCOPE20_INPUTS.json'","Q/'EARLY_INPUTS.json'").replace('ORAC20_','EARLY_').replace('ROOT_RELEASED_CHANGED18_GUARD_ORACLES_PLUS_ORIGINAL_POSITIVE2_ONLY','ROOT_RELEASED_ORIGINALLY_UNRUN_EARLIEST_AFTER_ACTUAL_POSITIVES')
anchor="assert pg['exit_code']==0 and pg['clean_unchanged']"
dependency="""actual=json.loads((Q/'ORAC20_ACTUAL.json').read_text(encoding='utf-8'))
assert actual['exit_code']==0 and actual['clean_unchanged'] and actual['receipt']['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
report_path=WT/'.cache/linux-gate/SOURCE-QUERY-ORAC20-b31a/run-0001/pytest-A.log'
reports=[json.loads(line.split(' ',1)[1])for line in report_path.read_text(encoding='utf-8').splitlines()if line.startswith('LINUX-GATE-RESULT ')]
assert reports[-1]['steps']['pytest-A']['report']['outcomes']=={'passed':20}
"""
assert run.count(anchor)==1
run=run.replace(anchor,dependency+anchor)
(Q/'RUN_EARLY.py').write_text(run,encoding='utf-8')
print('Prepared original1 earliest onlyafter actual20PASS; no native launch')
