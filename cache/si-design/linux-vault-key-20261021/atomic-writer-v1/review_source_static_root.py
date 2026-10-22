"""Root source/static review, no product import or test execution."""
import ast
import hashlib
import json
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest(); load=lambda p:json.loads(p.read_bytes())
packetfile=here/'source-static-preparation-packet-01a16039.json'; assert sha(packetfile)=='2d145530d6f466c4dd586c46b9441f64be77ade9233ebf9ba0f89208ae21f4ca'
packet=load(packetfile); current=here/'source'; frozen=here/packet['frozen_snapshot']; baseline=here.parent/'authenticated-reader-v1/source'
assert len(packet['source21_pins'])==21 and len(packet['base20_pins'])==20
for n,d in packet['source21_pins'].items(): assert sha(current/n)==sha(frozen/n)==d
for n,d in packet['base20_pins'].items():
    assert sha(baseline/n)==d
    if n!=packet['source_delta']:assert sha(current/n)==d
assert set(packet['source21_pins'])-set(packet['base20_pins'])=={packet['NEW_test_delta']}
source=packet['source_delta']; tests=packet['NEW_test_delta']
assert sha(current/source)=='ecaa37a9387399d533733e5d88c644c36144858f0f87b45c146f5adc9874cca1'
assert sha(current/tests)=='ddadc7db2e8c1fb412204946e1d7dc11c9d301c17047cb8924760fa798e6ad88'
oldtree=ast.parse((baseline/source).read_bytes()); newtree=ast.parse((current/source).read_bytes())
end=next(i for i,n in enumerate(newtree.body) if isinstance(n,ast.FunctionDef) and n.name=='read_index')
nonimports=lambda rows:[ast.dump(n,include_attributes=False) for n in rows if not isinstance(n,(ast.Import,ast.ImportFrom))]
assert nonimports(oldtree.body)==nonimports(newtree.body[:end+1])
oldfunctions={n.name:ast.dump(n,include_attributes=False) for n in ast.walk(oldtree) if isinstance(n,ast.FunctionDef)}
newfunctions={n.name:ast.dump(n,include_attributes=False) for n in ast.walk(newtree) if isinstance(n,ast.FunctionDef)}
assert len(oldfunctions)==15 and all(newfunctions[n]==d for n,d in oldfunctions.items())
manifestfile=here/packet['evidence']['path']; assert sha(manifestfile)==packet['evidence']['sha256']
manifest=load(manifestfile); assert len(manifest)==packet['evidence']['entries']==410
for n,row in manifest.items():assert sha(here/n)==row['sha256'] and (here/n).stat().st_size==row['bytes']
for n,d in packet['external_closed_evidence_pins'].items():assert sha(here.parent/n)==d
receiptfile=here/packet['final_statics']['path']; receipt=load(receiptfile)
assert sha(receiptfile)==packet['final_statics']['sha256']=='1d515f3733b21961329728afe84ba0221d3bda8aead11549a27bb8919a1e1469'
assert receipt['source21_pins']==packet['source21_pins'] and receipt['exit']==0 and receipt['source_before_after_exact']
assert not receipt['root_repo_accounts_or_network_mount'] and not receipt['product_imports_tests_collection_or_runtime']
proof=receipt['proof']; assert proof['original_HYG_scope_findings']==[] and proof['functional_tests_or_collection']==0 and not proof['product_runtime_imports']
assert proof['uid']==1000 and proof['HOME']=='/home/tester' and proof['machine']=='x86_64' and '3.14.8' in proof['python']
assert receipt['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
assert '--network' in receipt['command'] and receipt['command'][receipt['command'].index('--network')+1]=='none'
assert len(proof['tools'])==3 and all(row['exit']==0 for row in proof['tools'])
assert '--strict' in proof['tools'][2]['command']
for row in proof['tools']:
    for stream in ['stdout','stderr']:assert hashlib.sha256(row[stream].encode()).hexdigest()==row[stream+'_sha256']
for stream in ['stdout','stderr']:assert sha(receiptfile.parent/(stream+'.txt'))==receipt[stream+'_sha256']
raw=(receiptfile.parent/'stdout.txt').read_text(encoding='utf-8'); marker='ATOMIC_STATIC_RESULT '
payload=[json.loads(line[len(marker):]) for line in raw.splitlines() if line.startswith(marker)]
assert payload==[proof]
for n,d in receipt['original_scanner_pins'].items():assert sha(root/n)==d and sha(receiptfile.parent/'scanners'/n)==d
peer=here/'final-source-static-independent-peer-r11-v1.json'; assert sha(peer)=='54a56a69b079b2d7bc3e9c325ded85b46edeb510ae7e60117612e4832671a260'
testtree=ast.parse((current/tests).read_bytes()); families=[n.name for n in testtree.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
assert len(families)==22 and packet['static_forecast']['cases']==53
assert 'test_control_from_errno_handler_survives_a_distinct_cleanup_control' in families
out=here/'source-static-completed-root-review.json'; assert not out.exists()
out.write_text(json.dumps({'status':'ROOT_SOURCE_STATIC_PREPARATION_CLEAR_NO_RUNTIME_ACCEPTANCE','packet_sha256':sha(packetfile),'source_sha256':sha(current/source),'test_sha256':sha(current/tests),'source21_frozen_exact':True,'base20_other19_raw_exact':True,'old15functions_and_all_nonimport_old_prefix_AST_exact':True,'evidence410_exact':True,'final_statics3_original_HYG_scope_zero':True,'raw_metadata_only_driver_read':True,'independent_review_sha256':sha(peer),'root_full_new_source_and_test_read':True,'static_forecast_families':22,'static_forecast_cases':53,'actual_collected_or_executed':0,'source_semantics':'Borrowed trusted owner lock/auth/lifetime premise; actual complete-file syscalls and independent phase facts only. Owned names require positive creation+identity; active control survives ordinary handlers and secondary cleanup. No public writer/lostupdate/time/nonce/backup/service/durability/antirollback authority.','tests_reviewed':'Full NEWtest read: real authenticated empty-index frames+heldrealflock; exact syscall order/byte/inode/shortwrite; original precreation spies; stages and completedthenraised; foreign collisions/orphans/substitution; borrowedFD/registrationclose/activecontrols/closedoutcome. 53 remains forecast until fresh authorized execution.','next':'Separate exact-source/test runtime grant. No oldreader70/composition133 rerun; no actual/source/HF/SAME2/git/sync/router/account/model changes.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'source_static_clear':True}))
