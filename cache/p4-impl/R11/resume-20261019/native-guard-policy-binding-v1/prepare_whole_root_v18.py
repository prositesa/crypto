"""Prepare one normal gate barrier and root auditor; never run them here."""
from pathlib import Path
import ast
import hashlib

here=Path(__file__).resolve().parent
prior=here.parent/'native-configured-binding-v1'

def replaced(text, old, new, count=1):
    assert text.count(old)==count,(old,text.count(old),count)
    return text.replace(old,new)

driver=(prior/'run_whole_gate_01a16039.py').read_text()
for a,b in [
 ('actual6 epoch','actual7 epoch'),
 ('candidate-bundle-sourcev3-testv8-six.json','candidate-bundle-v18-pinned.json'),
 ("len(bundle['paths']) == 6","len(bundle['paths']) == 7"),
 ('R11-STAGEA-MINIMUM','R11-CONFIGURED-BINDING'),
 ("== 24071","== 24109"),
 ("assert bundle['new_test_total_cases'] == 38","assert len(bundle['paths']) == 7\nassert sha(here/'candidate-bundle-v18-pinned.json') == '4542605c6c5399f638c8f5d4dc8f15a47f9344a6dd24f45c8da039cee2299328'\nfocus = __import__('json').loads((here/'actual211-root-completed-audit-v18.json').read_text())\nassert focus['actual211_pass'] and not focus['whole_gate_or_full_R11_acceptance']"),
 ('len(paths) == 968','len(paths) == 969'),
 ("label = 'R11-CONFIGURED-BINDING'","label = 'R11-GUARD-BINDING'"),
 ("'expected_snapshot_regular_files':969","'expected_snapshot_regular_files':970"),
 ("'expected_passes_per_leg':24109","'expected_passes_per_leg':24165"),
 ('24071 + new38; existing fee28/native35/StageA47 case counts and ledger unchanged','24109 + newguard56; existing risk38/fee28/native35/StageA47 cases, original ledger/baseline unchanged'),
 ('Configured policy custody component only','Guard policy custody component only'),
 ('all968_tracked_bytes_unchanged','all969_tracked_bytes_unchanged'),
 ]:
    driver=replaced(driver,a,b,2 if a == 'R11-STAGEA-MINIMUM' else 1)
driver=replaced(driver,"before.write_text(json.dumps(freeze,indent=2)+'\\n')","freeze['actual211_root_audit_sha256'] = sha(here/'actual211-root-completed-audit-v18.json')\nfreeze['actual211_independent_audit_sha256'] = sha(here/'actual211-independent-completed-audit-v18.json')\nassert json.loads((here/'actual211-independent-completed-audit-v18.json').read_text())['actual211_pass']\nfreeze['guard_bundle_sha256'] = sha(here/'candidate-bundle-v18-pinned.json')\nbefore.write_text(json.dumps(freeze,indent=2)+'\\n')")
auditor=(prior/'audit_whole_root_01a16039.py').read_text()
for a,b,n in [
 ("len(freeze['pins']) == 968","len(freeze['pins']) == 969",1),
 ('R11-CONFIGURED-BINDING','R11-GUARD-BINDING',1),
 ("['files'] == 969","['files'] == 970",1),
 ("'passed': 24109","'passed': 24165",1),
 ('all968_tracked_paths_and_bytes_exact','all969_tracked_paths_and_bytes_exact',1),
 ('Configured risk policy custody component source epoch','Guard risk policy custody component source epoch',1),
 ]:
    auditor=replaced(auditor,a,b,n)
auditor=replaced(auditor,'import subprocess','import subprocess\nimport runpy')
auditor=replaced(auditor,"    assert git('status', '--porcelain') == ''","    assert git('status', '--porcelain') == ''\n    inventory = runpy.run_path(str(here.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']\n    assert inventory() == set(freeze['pins'])|set(freeze['ignored_extra_file_pins_hash_only_no_config_content'])\n    assert len(inventory()) == 970")
auditor=replaced(auditor,"assert host['freeze_sha256'] == sha(freeze_path)","assert host['freeze_sha256'] == sha(freeze_path)\nassert host['all969_tracked_bytes_unchanged'] and host['same_existing_memory2_unchanged'] and host['head_origin_status_unchanged']\nassert host['known_ignored_app_setting_hash_only_and_complete_snapshot_inventory_stable']\nassert host['command'] == ['C:/Python314/python.exe','-I','scripts/linux_gate.py','gate','--label','R11-GUARD-BINDING']")
for name,text in [('run_whole_gate_01a16039.py',driver),('audit_whole_root_01a16039.py',auditor)]:
    ast.parse(text)
    out=here/name
    assert not out.exists()
    out.write_text(text,newline='\n')
    print(name,hashlib.sha256(out.read_bytes()).hexdigest())
