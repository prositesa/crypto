import ast
import hashlib
import itertools
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
q = Path(__file__).parent
manifest = q / 'REMAINING_26_PLUS_11_UNRUN.json'
selectors = json.loads(manifest.read_text(encoding='utf-8'))
first = json.loads((q/'FIRST_ORIGINAL_POSITIVE_ONLY.json').read_text(encoding='utf-8'))
assert len(selectors) == len(set(selectors)) == 37
assert not set(selectors) & set(first)
head = subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True,encoding='utf-8').strip()
assert subprocess.check_output(['git','diff','--name-only','30d44a693',head],cwd=root,text=True,encoding='utf-8').splitlines()==['docs/HANDOFF.md']
assert not subprocess.check_output(['git','status','--porcelain'],cwd=root,text=True,encoding='utf-8').strip()
trees = {}
files = {}
validated = []
for selector in selectors:
    relative, target = selector.split('::')
    if relative not in trees:
        raw=(root/relative).read_bytes()
        assert subprocess.check_output(['git','show',f'30d44a693:{relative}'],cwd=root)==raw
        files[relative]=hashlib.sha256(raw).hexdigest()
        trees[relative]=ast.parse(raw.decode('utf-8'))
    tree=trees[relative]
    name=target.split('[',1)[0]
    f=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name==name)
    parts=[]
    for d in f.decorator_list:
        if not isinstance(d,ast.Call) or not isinstance(d.func,ast.Attribute) or d.func.attr!='parametrize':
            continue
        names=ast.literal_eval(d.args[0]); names=names.split(',') if isinstance(names,str) else names
        assert 'request' not in [v.strip() for v in names]
        values=ast.literal_eval(d.args[1])
        explicit=[k for k in d.keywords if k.arg=='ids']
        if explicit:
            assert len(explicit)==1
            ids=ast.literal_eval(explicit[0].value)
            assert len(ids)==len(values)
        else:
            ids=[str(value) if len(names)==1 else '-'.join(str(v) for v in value) for value in values]
        assert all(type(v) is str for v in ids)
        parts.append(ids)
    options={name} if not parts else {name+'['+'-'.join(combo)+']' for combo in itertools.product(*reversed(parts))}
    assert target in options,(selector,options)
    validated.append({'selector':selector,'node_line':f.lineno,'literal_ids':sorted(options)})
ready=json.loads((q/'STP_NATIVE_READY.json').read_text(encoding='utf-8'))
for relative,digest in ready['inputs'].items():
    assert hashlib.sha256((root/relative).read_bytes()).hexdigest()==digest,relative
source_proof=json.loads((q.parent/'restart-o2-v1'/'COMPLETE_OBSERVATION_SOURCE_PROOF.json').read_text(encoding='utf-8'))
for relative,entry in source_proof['files'].items():
    assert hashlib.sha256((root/relative).read_bytes()).hexdigest()==entry['sha256'],relative
result_path=q/'ROOT_FIRST_RESULT.json'
assert hashlib.sha256(result_path.read_bytes()).hexdigest()=='a7db293ab6b1c8a2c9c6b880f6d652edeb43e66a7942dfab77f059e83699affb'
result=json.loads(result_path.read_text(encoding='utf-8'))
assert result['head']==ready['head'] and result['outcomes']=={'passed':1} and result['complete'] is True
report={'grade':'READONLY_EXACT_REMAINING_LITERAL_SCOPE_SOURCE_QUALIFICATION_NOT_NATIVE','source':ready['head'],'current_docs_only_carrier':head,'clean':True,'first_actual_pass_excluded':first,'first_result_sha256':'a7db293ab6b1c8a2c9c6b880f6d652edeb43e66a7942dfab77f059e83699affb','manifest_sha256':hashlib.sha256(manifest.read_bytes()).hexdigest(),'literal_case_count':37,'all_nodes_and_exact_param_ids_validated':validated,'source_files':files,'product_source':'exact2ef SOURCE_CLOSED0; actual complete-observation source hashes held','interfaces_and_build_inputs':'ALL actual Source/test/AGENTS/tool/precedence/pyproject input hashes held from frozen ready; no source/callback/registry/schema/config changes','pg':'source30d GREEN159 retained; no replay needed for readonly manifest qualification','native':'Remaining37 UNRUN; Root owns sequential official router. If independent metadata3 runs first, subtract exactly its3 selectors before remaining dispatch; no passed1 or metadata replay.'}
(q/'REMAINING37_CURRENT_AST_AND_INPUT_PROOF.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(hashlib.sha256((q/'REMAINING37_CURRENT_AST_AND_INPUT_PROOF.json').read_bytes()).hexdigest())
