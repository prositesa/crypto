import ast
import hashlib
import json
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime';Q=Path(__file__).parent
path='tests/unit/service/test_native_recon_adoption.py'
tree=ast.parse((WT/path).read_text(encoding='utf-8'))
names=[('test_original_source_early_reception_survives_discard_before_later_query_commit',1),('test_native_query_fill_reception_is_separate_from_order_time_and_association_is_once',2),('test_native_query_earlier_hostile_note_cannot_replace_current_effect_provenance',2)]
details=[]
for name,count in names:
    node=next(n for n in tree.body if getattr(n,'name',None)==name)
    params=[d for d in node.decorator_list if isinstance(d,ast.Call)and isinstance(d.func,ast.Attribute)and d.func.attr=='parametrize']
    if count==1:assert not params
    else:
        assert len(params)==1 and ast.literal_eval(params[0].args[0])!='request'
        assert len(ast.literal_eval(params[0].args[1]))==count
    details.append({'selector':path+'::'+name,'cases':count,'ast_sha256':hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()})
scope={'grade':'ROOT_RELEASED_ACTUAL_EARLIEST_FIXED5_LITERAL_AST_ONLY','head':'536511c8c4f2c8cb0967966561a448ceb23b325d','literal_selectors_in_order':[d['selector']for d in details],'scope_cases':5,'details':details,'Root_release':'EarliestFIRST+originalpartial/full2+newhostile2 aftercurrentPGGREEN/freeDocker<4/noexclusivegate; no28/18 replay. No old8 blinddispatch.'}
(Q/'EARLY5_SCOPE.json').write_text(json.dumps(scope,indent=2)+'\n',encoding='utf-8')
qual=(Q/'QUALIFY_NEXT.py').read_text(encoding='utf-8').replace("Q/'NATIVE_SCOPE.json'","Q/'EARLY5_SCOPE.json'").replace("Q/'NEXT_INPUTS.json'","Q/'EARLY5_INPUTS.json'")
(Q/'QUALIFY_EARLY5.py').write_text(qual,encoding='utf-8')
run=(Q/'RUN20.py').read_text(encoding='utf-8').replace('b31a4cd2c6050544d2e6b5c681a8206f3afa4522','536511c8c4f2c8cb0967966561a448ceb23b325d').replace('SOURCE-QUERY-ORAC20-b31a','SOURCE-QUERY-EARLY5-5365').replace('SUP5_PG_RECEIPT','SUP6_PG_RECEIPT').replace('SCOPE20.json','EARLY5_SCOPE.json').replace('SCOPE20_INPUTS.json','EARLY5_INPUTS.json').replace('ORAC20_','EARLY5_').replace('ROOT_RELEASED_CHANGED18_GUARD_ORACLES_PLUS_ORIGINAL_POSITIVE2_ONLY','ROOT_RELEASED_MEASURED_EARLIEST_REMEDY5_ONLY')
(Q/'RUN_EARLY5.py').write_text(run,encoding='utf-8')
print('Prepared5 exactselectors earliest1FIRST+positive2+hostile2; not executed')
