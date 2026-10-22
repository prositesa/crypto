"""Root private fixture2 source/static audit, no product import or test execution."""
import ast
import hashlib
import json
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest(); load=lambda p:json.loads(p.read_bytes())
packetfile=here/'packet.json'; assert sha(packetfile)=='9f314a998f7ae8ba9fe836863fc4462994ffc3b99eb40e759fcdfad2c41f76c8'
packet=load(packetfile); pins=packet['source_pins']; assert len(pins)==24
new=set(packet['new2']); assert new=={'tests/unit/brain/framed_exchange_fixture.py','tests/unit/brain/test_framed_exchange_boundary.py'}
assert len(set(pins)-new)==22
for n,d in pins.items():
    assert sha(here/'source'/n)==d
    if n not in new:assert sha(root/n)==d
    else:assert not (root/n).exists()
assert pins['tests/unit/brain/framed_exchange_fixture.py']=='a00bf18f7feed7ab872769bbba2a6c1329dc2c769376cf911a7cbe09c6c5790f'
assert pins['tests/unit/brain/test_framed_exchange_boundary.py']=='9883adf39adde14fc692cdf54e7d396cd89e5d8b3481e3599d29444318be6342'
assert len(packet['evidence_pins'])==90 and all(sha(here/n)==d for n,d in packet['evidence_pins'].items())
assert len(packet['external_pins'])==3 and all(sha(root/n)==d for n,d in packet['external_pins'].items())
for n,row in packet['new2'].items():
    tree=ast.parse((here/'source'/n).read_bytes())
    assert hashlib.sha256(ast.dump(tree,include_attributes=False).encode()).hexdigest()==row['whole_AST_sha256']
    tests=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name.startswith('test_')]
    assert len(tests)==len(row['test_functions'])
    for node,old in zip(tests,row['test_functions'],strict=True):
        assert node.name==old['name'] and hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()==old['ast_sha256']
    assert sum(1 for node in ast.walk(tree) if isinstance(node,ast.Assert))==row['assertions']
receiptfile=here/packet['static_receipt']['path']; assert sha(receiptfile)==packet['static_receipt']['sha256']=='f35123a1573d328386e1d971fb08452fd33d9d2dd9678291a3b4cdb5be9dbfa3'
receipt=load(receiptfile); assert receipt['status']=='PASS' and receipt['source_pins']==pins
assert receipt['findings']==[] and receipt['no_product_runtime_import'] and not receipt['pytest_collection_or_execution']
assert receipt['architecture_projection_only_not_actual_gate'] and receipt['CFE_S01_actual_adoption']=='NONCLEAR; no core namespace opened'
assert sha(here/'run_statics_v3.py')==receipt['helper_sha256']
assert len(receipt['tools'])==5 and all(row['exit']==0 for row in receipt['tools'])
targets=['tests/unit/brain/framed_exchange_fixture.py','tests/unit/brain/test_framed_exchange_boundary.py']
for i,row in enumerate(receipt['tools']):
    stem='mypy' if i==4 else str(i//2)+'-'+row['tool']
    if i==4:assert '--strict' in row['command'] and row['command'][-2:]==targets
    else:assert row['path']==targets[i//2] and '--stdin-filename' in row['command']
    for stream in ['stdout','stderr']:assert sha(receiptfile.parent/(stem+'.'+stream))==row[stream+'_sha256']
for n,d in receipt['original_scanner_helper_pins'].items():assert sha(here/'architecture-helpers'/n)==sha(root/n)==d
assert packet['functional_tests_executed']==0 and packet['static_case_count_forecast_only']==52
out=here/'source-static-completed-root-review.json'; assert not out.exists()
out.write_text(json.dumps({'status':'ROOT_CLEAR_PRIVATE_TEST_FIXTURE2_SOURCE_STATIC_PREPARATION_ONLY','packet_sha256':sha(packetfile),'source24_all_exact_original22_raw_exact':True,'production_or_old_test_changes':False,'evidence90_external3_raw_exact':True,'whole_AST_hashes_and_all_test_function_AST_assert_counts_exact':True,'root_read_full_fixture_and_all19_new_test_functions':True,'Ruff2_format2_strictNEW2_exit0_original_scanners_projection_zero':True,'original_metadata_only_statics_driver_read':True,'typed_scope':'Fake trusted byteport once, fullheader immutable frame hashes, unchanged canonical codecs and original captured context; preserved real Parsed/parserAbstain/transportABSTAIN distinction; port cannot donate validation error classification; ordinary fixed own failures and process-control identity/owned-local cleanup.','limits':'Private test mechanism only, no production application owner or L0callback/no phaseopening; original SCOPE-EMPTY CFE-S01 actual adoption NONCLEAR. Nested DTOs INTERNAL/caller-owned; no delivery/READY/STRONG/knowledge-time/admission/journal/risk/execution/economic claim.','static_cases_forecast_only':52,'families_forecast_only':19,'functional_or_collection_execution':0,'next':'Independent source/static review then separate fresh Linux runtime grant; no old139/63/75/87 suite donation. Finite causal variants may be equivalent because original codec/type guards overlap; report PASS/equivalence without inventing kills.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'source_static_clear':True}))
