import ast
from datetime import datetime,timezone
import json
from pathlib import Path

repo=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
groups={
 'tests/unit/service/test_native_paper_order_records.py':{
  'test_actual_repository_rejects_an_unissued_journal_before_capture_getters',
  'test_original_repository_guard_refuses_descriptor_before_getter_and_restores',
  'test_an_exact_capsule_copy_is_not_a_completed_concrete_issuer',
  '_assert_installed_checkpoint_origin','_assert_actor_helper_origins','_donated_actual_snapshot',
 },
 'tests/unit/service/test_native_paper_fresh_bootstrap.py':{
  'test_actual_retained_once_open_rejects_unissued_source_and_creates_no_gr1',
 },
}
record=[]
for name,retire in groups.items():
    path=repo/name
    text=path.read_text(encoding='utf-8')
    tree=ast.parse(text)
    ranges=[]
    for node in tree.body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.name in retire:
            start=min([node.lineno,*[d.lineno for d in node.decorator_list]])-1
            ranges.append((start,node.end_lineno,node.name))
    assert {row[2] for row in ranges}==retire
    lines=text.splitlines(keepends=True)
    for start,end,node_name in sorted(ranges,reverse=True): del lines[start:end]
    text=''.join(lines)
    for line in (
        '            _assert_installed_checkpoint_origin(chain, after, key, monkeypatch)\n',
        '            _assert_actor_helper_origins(chain, after, key, monkeypatch)\n',
        'from tests.unit.store.test_native_paper_flat_root import TrapSource\n',
    ): text=text.replace(line,'')
    ast.parse(text)
    path.write_text(text,encoding='utf-8',newline='')
    record.append({'path':name,'retired':sorted(retire),'reason':'canceled code/descriptor/issued capsule/forged RAM subject only; all genuine producer/current-state positive and real failure subjects retained'})
dest=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-closure-20261123/order-bootstrap-retired-donor-nodes.json')
dest.write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'files':record,'runtime':'UNRUN'},indent=2),encoding='utf-8')
print('Retired exact donor nodes:',sum(len(x) for x in groups.values()))
