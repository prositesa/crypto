"""Repair only measured duplicate tests, literal contracts and one actual builder pin."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-broad-static-repair-01a20b61'
H='a2b327e528595f8cfad1256a4982018f4c36350d'
O=C/'.cache/integration/p6-phase-join-01a20b61/broad-static-repair-v1'
FILES=['tests/unit/scaffold/test_linux_gate.py','tests/unit/deploy/test_entrypoint_static.py','tests/unit/brain/test_adminwire.py','tests/unit/dash/test_core_market.py','scripts/deploy/build_si9b_no_healthcheck.py','tests/unit/deploy/test_si9b_no_healthcheck.py','tests/unit/dash/test_http_trade.py','tests/unit/service/test_trade_wire.py','tests/unit/service/test_trade_wire_page_capacity.py']
def git(*args):return subprocess.check_output(['git','-C',str(R),*args])
assert git('rev-parse','HEAD').decode().strip()==H and not git('status','--porcelain') and not O.exists()
before={n:(R/n).read_bytes() for n in FILES}
after=dict(before)
tree=ast.parse(before[FILES[0]])
names=['test_local_snapshot_refuses_names_before_file_join_stat_or_read','test_local_snapshot_prunes_secret_directories_before_scandir','test_local_and_router_snapshots_agree_on_public_bytes_modes_and_modification_times']
lines=before[FILES[0]].splitlines(keepends=True)
remove=[]
for name in names:
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name]
    assert len(nodes)==2 and ast.dump(nodes[0],include_attributes=False)==ast.dump(nodes[1],include_attributes=False)
    n=nodes[1];start=min([n.lineno,*[d.lineno for d in n.decorator_list]])-1
    remove.extend(range(start,n.end_lineno))
after[FILES[0]]=b''.join(line for n,line in enumerate(lines) if n not in set(remove))
actual=ast.parse(after[FILES[0]])
seen=set();expected=[]
for node in tree.body:
    if isinstance(node,ast.FunctionDef) and node.name in names:
        if node.name in seen:continue
        seen.add(node.name)
    expected.append(node)
assert ast.dump(actual,include_attributes=False)==ast.dump(ast.Module(body=expected,type_ignores=tree.type_ignores),include_attributes=False)
def replace(name,old,new):
    assert after[name].count(old)==1,(name,old)
    after[name]=after[name].replace(old,new,1)
replace(FILES[1],b'        "health.sh",\n        "profile.sh",',b'        "health.sh",\n        "portal_tls.py",\n        "profile.sh",')
replace(FILES[1],b'        "sbox_release.py",\n        "sbox_tls_control.py",\n        "sbox_health.py",',b'        "sbox_health.py",\n        "sbox_release.py",\n        "sbox_tls_control.py",')
replace(FILES[2],b'    assert READ_ONLY_VERBS == ("health", "market.snapshot", "market.subscribe")',b'    assert READ_ONLY_VERBS == (\n        "health", "market.snapshot", "market.subscribe", "trade.universe", "trade.detail"\n    )')
replace(FILES[3],b'        assert core._CORE_UID == core._PORTAL_UID == os.geteuid()',b'        current_uid = os.geteuid()\n        assert int(core._CORE_UID) == current_uid\n        assert int(core._PORTAL_UID) == current_uid')
old=b'6a838de13dae4e6bed71401b27d514639afe8c498bc5d33d9c233a5b86cc25bc'
new=b'15a4e2e0b994434c31a40fd6c1c18df6a747ae106f9b530b88ad9cbafe98ee00'
assert hashlib.sha256((R/'scripts/deploy/build_image_context.py').read_bytes()).hexdigest()==new.decode()
replace(FILES[4],old,new);replace(FILES[5],old,new)
replace(FILES[6],b'                assert len(result.body) <= wire.MAX_FRAME_BYTES',b'                assert wire.MAX_FRAME_BYTES == 262144\n                assert len(result.body) <= wire.MAX_FRAME_BYTES')
replace(FILES[7],b'def test_complete_native_display_with_maximum_book_candles_and_prints_fits_real_frame() -> None:\n    detail',b'def test_complete_native_display_with_maximum_book_candles_and_prints_fits_real_frame() -> None:\n    assert wire.MAX_FRAME_BYTES == 262144\n    detail')
replace(FILES[8],b'def _healthy_page(profile: Literal["realistic", "bounded"]) -> td.TradeUniversePage:\n    global_verdict',b'def _healthy_page(profile: Literal["realistic", "bounded"]) -> td.TradeUniversePage:\n    assert InputKind.PRICE.value == "PRICE"\n    global_verdict')
for name,raw in after.items():ast.parse(raw)
O.mkdir(parents=True)
pins={}
for name in FILES:
    (O/(name.replace('/','__')+'.before')).write_bytes(before[name])
    (R/name).write_bytes(after[name])
    pins[name]={'before_sha256':hashlib.sha256(before[name]).hexdigest(),'after_sha256':hashlib.sha256(after[name]).hexdigest()}
proof={'status':'MEASURED_BROAD_STATIC_REPAIR_APPLIED_RUNTIME_UNRUN','base':H,'actual_failure_archive':'1e19fc67a1ab492d30107a40f13460ead572961d8c098f5aa3f739cdb36cadc9','files':pins,'only_product_delta':'Exact current build_image_context15a consumer pin; no function or protocol change','duplicate_controls':'Only second AST-identical decorated definitions removed; all unique module AST nodes/controls held','UID_fixture':'Observe both runtime-patched role values as ordinary ints against the same actual tester UID; no native-role credit','known_other_owner_findings':'Source17 bounded helper; Graph external codec wording; P5 two Enum rows/H3; strict projection tool hook separate','static_runtime_native_phase_accepted':False}
(O/'APPLIED.json').write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'status':proof['status'],'files':len(FILES),'proof_sha256':hashlib.sha256((O/'APPLIED.json').read_bytes()).hexdigest()}))
