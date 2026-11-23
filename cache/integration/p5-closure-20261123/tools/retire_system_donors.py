"""Retire exact canceled SYSTEM donor subjects while keeping physical post-FULL failure controls."""
import ast
from datetime import datetime,timezone
import json
from pathlib import Path

repo=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
path=repo/'tests/unit/service/test_native_paper_system_journal.py'
text=path.read_text(encoding='utf-8')
retire={
 'test_real_native_store_refuses_unissued_system_before_donor_fields',
 'test_store_replay_requires_defining_completion_before_first_import_donor',
 'test_real_native_store_return_code_guard_refuses_before_donor',
 'test_real_paper_owner_context_originals_refuse_before_first_consumer_donor',
 'test_real_paper_owner_original_static_home_refuses_descriptor_before_getter',
 'test_genuine_system_post_full_supplier_replacement_accounts_refusal_before_getter',
 '_unexpected_post_full_capture_code','_substitute_source_supplier',
 '_exercise_actual_supplier_restoration','_prepare_setting_with_supplier_controls',
 '_substitute_graph_supplier','_STORE_H5_FIRST_IMPORT','_CONTEXT_FIRST_CONSUMER',
 '_SOURCE_SUPPLIER_MUTATIONS',
}
tree=ast.parse(text)
ranges=[]
found=set()
for node in tree.body:
    name=node.name if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) else (
        node.targets[0].id if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) else '')
    if name in retire:
        decorators=getattr(node,'decorator_list',[])
        ranges.append((min([node.lineno,*[d.lineno for d in decorators]])-1,node.end_lineno,name))
        found.add(name)
assert found==retire,(retire-found)
lines=text.splitlines(keepends=True)
for start,end,name in sorted(ranges,reverse=True): del lines[start:end]
text=''.join(lines)
text=text.replace('outcome = await _prepare_setting_with_supplier_controls(actual, deadline)',
                  'outcome = await actual.coordinator.prepare(original.intent, deadline_ns=deadline)')
ast.parse(text)
path.write_text(text,encoding='utf-8',newline='')
evidence=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-closure-20261123')
(evidence/'system-journal-retired-donor-nodes.json').write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'reason':'SIMPLIFY-SELF-TAMPER-FENCES-20261119 / S11 exact canceled subjects','removed':sorted(found),'real_post_full_source_error_test':'PRESERVED; helper adapting to physical Store contract next','runtime':'UNRUN'},indent=2),encoding='utf-8')
print('Retired exact canceled nodes:',len(found))
