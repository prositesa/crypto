from pathlib import Path
import ast
import hashlib
import json

root=Path('C:/Users/NSDAA/CRYPTO')
packet=root/'.cache/p6-full-closure/p5-financial-wait-integration-20261104/future-completion-event-v2'
inputs=json.loads((packet/'readonly-input-pins.json').read_text(encoding='utf-8'))
different={}
for name,pin in inputs['17_declared_sha256'].items():
    raw=(root/name).read_bytes()
    current=hashlib.sha256(raw).hexdigest()
    if current!=pin:
        prior=Path(inputs['source'])/name
        different[name]={'current':current,'author_input':pin}
        if name.endswith('durable_repository.py'):
            old_tree=ast.parse(raw.decode('utf-8'))
            new_tree=ast.parse(prior.read_text(encoding='utf-8'))
            for node in new_tree.body:
                if isinstance(node,ast.ClassDef):
                    original=next((item for item in old_tree.body if isinstance(item,ast.ClassDef) and item.name==node.name),None)
                    if original:
                        original_names={getattr(item,'name',None) for item in original.body}
                        added=[item.name for item in node.body if isinstance(item,(ast.FunctionDef,ast.AsyncFunctionDef)) and item.name not in original_names]
                        node.body=[item for item in node.body if not isinstance(item,(ast.FunctionDef,ast.AsyncFunctionDef)) or item.name not in added]
                        if added:
                            different[name]['only_extra_methods']=added
            different[name]['all_original_global_and_member_AST_exact_after_new_method_removal']=ast.dump(old_tree)==ast.dump(new_tree)
proof={'state':'CURRENT_MAIN_INPUT_PREFLIGHT','declared17':len(inputs['17_declared_sha256']),'differences':different,'phase_closed':False}
(packet/'ROOT-MAIN-INPUT-PREFLIGHT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
