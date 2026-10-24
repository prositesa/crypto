"""Select concrete saved oracles for changed CORE placement; no pytest collection."""
from pathlib import Path
import ast
import hashlib
import json

OUT=Path(__file__).with_name('format-key-candidate')
files=sorted((OUT/'source/tests/unit/vault').glob('test_*.py'))
priorities={
'test_vault_key.py':['generated','golden','parse','malformed','constructor','foundation'],
'test_key_intake.py':['real_pipe','cap_filling','regular_fd','registered_keys','environment','registration_uses_no'],
'test_file_header.py':['golden','unsupported','cap','only_struct'],
'test_subkeys.py':['independent','caller','failure','closed_derivation'],
'test_authenticated_payload.py':['literal','independent','cap','precedence','callback','no_clock'],
'test_entry_payload.py':['literal','snapshot','callback','own_frames','closed_imports'],
'test_index_codec.py':['canonical','budget','512','decode','four_functions'],
'test_file_composition.py':['literal','order_snapshot','donate','key_auth','closed_error','four_wrappers'],
}
selected=[]
for p in files:
    rel=p.relative_to(OUT/'source').as_posix()
    functions=[n.name for n in ast.parse(p.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
    if p.name=='test_linux_vault_vectors.py':
        selected.append({'selector':rel,'reason':'All new25 source-enumerated expected cases; actual count must come from native collection, no prior run.'})
        continue
    matched=[name for name in functions if any(word in name for word in priorities[p.name])]
    assert matched,(p,functions)
    for name in matched:
        selected.append({'selector':rel+'::'+name,'reason':'Actual saved assertion, now binds changed CORE single-file namespace/opaque-owner globals. No SAFE_BOX old execution donated.'})
receipt={'status':'PROPOSED_FOCUSED_NATIVE_AFTER_ROOT_COHERENT_CHECKPOINT_NOT_EXECUTED',
 'source_ready_sha256':'356235687054edb6d62a1f62795ad85188b4b8893c811cc17130a1fd33d230f1',
 'selection':selected,'named_selectors':len(selected),'functional_runs':0,
 'scope':'No old1429 campaign replay.25 new KAT/roles controls + actual affected placement/crypto/snapshot/failure/cap/codec wrappers. Exact collected count and regressions remain native obligations; ROOT may broaden only for concrete new concern.'}
path=OUT/'proof/native-selection-proposed.json'
assert not path.exists()
path.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'selectors':len(selected)}))
for item in selected:print(item['selector'])
