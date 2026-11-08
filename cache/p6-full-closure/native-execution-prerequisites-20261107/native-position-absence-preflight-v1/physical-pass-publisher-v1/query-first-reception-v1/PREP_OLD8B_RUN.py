import ast
import hashlib
import json
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime';Q=Path(__file__).parent
path='tests/unit/service/test_native_recon_adoption.py'
name='test_native_query_fill_causal_join_refuses_individually_audited_inconsistent_data'
node=next(n for n in ast.parse((WT/path).read_text(encoding='utf-8')).body if getattr(n,'name',None)==name)
dec=next(d for d in node.decorator_list if isinstance(d,ast.Call))
assert ast.literal_eval(dec.args[0])=='damage'
ids=ast.literal_eval(dec.args[1]);assert len(ids)==8
scope={'grade':'ROOT_RELEASED_ORIGINALLY_UNRUN_OLD8B_LITERAL_AST_ONLY','head':'d8a8e56a667c3c2a37e539f5a10adb89903d694c','literal_selectors_in_order':[path+'::'+name],'scope_cases':8,'literal_ids':ids,'test_ast_sha256':hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest(),'Root_release':'Onlyoriginallyunrun8 aftercurrentcleanPG/free<4/noexclusivegate; no5/20/28replay; finitecomposed+exactoriginalphysicalprimitive oracles.'}
(Q/'OLD8B_SCOPE.json').write_text(json.dumps(scope,indent=2)+'\n',encoding='utf-8')
qual=(Q/'QUALIFY_NEXT.py').read_text(encoding='utf-8').replace("Q/'NATIVE_SCOPE.json'","Q/'OLD8B_SCOPE.json'").replace("Q/'NEXT_INPUTS.json'","Q/'OLD8B_INPUTS.json'")
(Q/'QUALIFY_OLD8B.py').write_text(qual,encoding='utf-8')
run=(Q/'RUN20.py').read_text(encoding='utf-8').replace('b31a4cd2c6050544d2e6b5c681a8206f3afa4522','d8a8e56a667c3c2a37e539f5a10adb89903d694c').replace('SOURCE-QUERY-ORAC20-b31a','SOURCE-QUERY-OLD8-d8a8').replace('SUP5_PG_RECEIPT','SUP8_PG_RECEIPT').replace('SCOPE20.json','OLD8B_SCOPE.json').replace('SCOPE20_INPUTS.json','OLD8B_INPUTS.json').replace('ORAC20_','OLD8B_').replace('ROOT_RELEASED_CHANGED18_GUARD_ORACLES_PLUS_ORIGINAL_POSITIVE2_ONLY','ROOT_RELEASED_OLD8B_PHYSICAL_CAUSAL_CONTROLS_ONLY')
(Q/'RUN_OLD8B.py').write_text(run,encoding='utf-8')
print('Prepared literal8 only; no native launch')
