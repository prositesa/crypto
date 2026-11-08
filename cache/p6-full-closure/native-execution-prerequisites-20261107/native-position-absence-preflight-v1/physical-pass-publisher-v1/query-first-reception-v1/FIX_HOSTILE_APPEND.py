import ast
import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime';Q=Path(__file__).parent
path=WT/'tests/unit/service/test_native_recon_adoption.py'
original=subprocess.check_output(['git','-C',str(WT),'show','e27ba05cad8fea1c98786ffa77975c738df60bd4:tests/unit/service/test_native_recon_adoption.py'])
broken=path.read_bytes();(Q/'HOSTILE_APPEND_PREP_BROKEN.txt').write_bytes(broken)
base=ast.parse(original);current=ast.parse(broken)
name='test_native_query_earlier_hostile_note_cannot_replace_current_effect_provenance'
node=next(n for n in current.body if getattr(n,'name',None)==name)
prior=current.body[current.body.index(node)-1]
old=next(n for n in base.body if getattr(n,'name',None)==prior.name)
last=next(n for n in node.body if isinstance(n,ast.With)).body[-1]
original_last=next(n for n in old.body if isinstance(n,ast.With)).body[-1]
assert ast.dump(last,include_attributes=False)==ast.dump(original_last,include_attributes=False)
hostile_last=next(n for n in node.body if isinstance(n,ast.With)).body[-2]
assert isinstance(hostile_last,ast.Assert)
assert 'financial_snapshot' in ast.unparse(hostile_last)
lines=broken.decode('utf-8').splitlines()
start=min(n.lineno for n in node.decorator_list)-1
new='\n'.join(lines[start:hostile_last.end_lineno])
new=new.replace('  # noqa: PLR0915 -- One actual note/effect/read-only trace keeps hostile DATA separate from original provenance.','')
new=new.replace('match="^RECON_QUERY_FILL_RECEPTION_CHANGED$"','match=r"^RECON_QUERY_FILL_RECEPTION_CHANGED$"')
correct=original.decode('utf-8').rstrip()+'\n\n\n'+new+'\n'
tree=ast.parse(correct)
assert ast.dump(ast.Module(body=tree.body[:-1],type_ignores=[]),include_attributes=False)==ast.dump(base,include_attributes=False)
assert tree.body[-1].name==name
path.write_text(correct,encoding='utf-8')
result={'grade':'AUTHOR_PREPARATION_ONLY_NO_NATIVE_OR_PRODUCT_FAILURE','broken_sha256':hashlib.sha256(broken).hexdigest(),'original_complete_module_prefix_exact_AST':True,'new_node_at_verified_module_end':True,'moved_original_select1_assert_restored':True,'base':'e27ba05cad8fea1c98786ffa77975c738df60bd4'}
(Q/'HOSTILE_APPEND_PREP.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))
