"""Prepare exactly four affected old modules; no Docker execution."""
from pathlib import Path
import ast
import hashlib
import json

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
own=HERE/'source20-test24-final20-union76-completed-audit.json'
peer=HERE/'final20-union76-independent-terminal-peer-r11-v2.json'
assert sha(own)=='747364ced12ca9027645690dee557d3fb0c55bd8cf62d7ce99b83d8f7dd527f3'
assert sha(peer)=='8fe9821c9958e80b59495e7505863c5e1a159db9352aec4754a5bfa0ecad7d6f'
names=['tests/unit/marketdata/test_quality_publication.py','tests/unit/marketdata/test_publisher.py',
       'tests/unit/risk/test_market_source.py','tests/unit/ctl/test_market_source_wiring.py']
frame_tree=ast.parse((ROOT/'src/trader_domain/market_source.py').read_bytes())
frame=next(n for n in frame_tree.body if isinstance(n,ast.ClassDef) and n.name=='MarketSourceFrame')
frame_fields=[n.target.id for n in frame.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)]
assert len(frame_fields)==16
counts={}
for name in names:
    total=0
    for fn in ast.parse((ROOT/name).read_bytes()).body:
        if not isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)) or not fn.name.startswith('test_'):
            continue
        count=1
        for dec in fn.decorator_list:
            if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
                values=dec.args[1]
                if isinstance(values,(ast.List,ast.Tuple)):
                    count*=len(values.elts)
                else:
                    assert fn.name=='test_every_public_frame_field_is_required_even_when_its_value_is_nullable'
                    assert ast.dump(values)==ast.dump(ast.parse('[item.name for item in fields(MarketSourceFrame)]',mode='eval').body)
                    count*=len(frame_fields)
        total+=count
    counts[name]=total
assert counts==dict(zip(names,[76,70,42,14],strict=True)) and sum(counts.values())==202
inner=(HERE/'run_final20_linux_source20_test24.py').read_text(encoding='utf-8')
before="'tests/unit/ctl/test_native_quality_producer.py::test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate'"
assert inner.count(before)==1
inner=inner.replace(before,', '.join(repr(n) for n in names))
for before,after in {'final20':'affected202','FINAL20':'AFFECTED202',"'expected_cases': 20":"'expected_cases': 202"}.items():
    assert before in inner,before
    inner=inner.replace(before,after)
inner_path=HERE/'run_affected202_linux_source20_test24.py'
assert not inner_path.exists()
inner_path.write_bytes(inner.encode())
host=(HERE/'run_final20_host_source20_test24.py').read_text(encoding='utf-8')
for before,after in {'run_final20_linux_source20_test24.py':inner_path.name,'FINAL20':'AFFECTED202','final20':'affected202'}.items():
    assert before in host,before
    host=host.replace(before,after)
host_path=HERE/'run_affected202_host_source20_test24.py'
assert not host_path.exists()
host_path.write_bytes(host.encode())
ast.parse(inner)
ast.parse(host)
out=HERE/'affected202-four-modules-harness-preparation.json'
assert not out.exists()
out.write_bytes((json.dumps({
    'status':'PREPARED_NOT_RUN_AWAIT_ROOT_UNION_CLOSURE',
    'selectors':names,'static_expected_case_counts':counts,'total_expected_cases':202,
    'frame_field_count_literal_AST16':frame_fields,
    'selected_original_test_pins':{n:sha(ROOT/n) for n in names},
    'bundle_sha256':sha(HERE/'candidate-bundle-source20-test24-pinned.json'),
    'freeze_sha256':sha(HERE/'quality-runtime76-fresh-root-v21.json'),
    'host_helper_sha256':sha(host_path),'inner_helper_sha256':sha(inner_path),
    'new76_not_rerun_and_old_guard_whole_not_selected':True,
    'union76_own_audit_sha256':sha(own),'union76_independent_peer_sha256':sha(peer),
    'no_Docker_execution_product_import_or_actual_edits':True,
},indent=2)+'\n').encode())
print(json.dumps({'receipt':str(out),'sha256':sha(out),'expected_cases':202,'host':str(host_path)}))
