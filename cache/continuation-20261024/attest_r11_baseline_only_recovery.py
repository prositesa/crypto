from pathlib import Path
import hashlib
import json
root=Path('C:/Users/NSDAA/CRYPTO')
h4=root/'.cache/continuation-20261024/h4-execution'
run=h4/'runs/R11-165-CEF'
sha=lambda b:hashlib.sha256(b).hexdigest()
bundle_raw=(h4/'bundles/R11-165-CEF/bundle.json').read_bytes()
assert sha(bundle_raw)=='b4cad915343f595a0582b89aabef41f2de24c18f753d2f500b3dfaa745575e56'
bundle=json.loads(bundle_raw)
native_raw=(run/'results.json').read_bytes()
native=json.loads(native_raw)
assert native['status']=='INFRASTRUCTURE_FAILURE' and not native['results'] and native['summary']=={}
assert native['private_fully_restored'] and native['source_unchanged'] and not native['completed_selected_rows']
assert native['bundle_sha256']==sha(bundle_raw) and len(native['baselines'])==108
assert sum(b['status']=='BASELINE_PASS' for b in native['baselines'].values())==107
assert native['error']=="ValueError('Baseline failed/changed inventory; no mutation execution permitted')"
assert not (run/'active-mutation.json').exists() and not (run/'backups').exists()
assert not list(run.glob('row-*'))
manifest_raw=(h4/'bundles/R11-165-CEF/source-manifest.json').read_bytes()
manifest=json.loads(manifest_raw)
assert sha(manifest_raw)==bundle['source_manifest_sha256']
assert native['private_postinstall_inventory']==manifest['files'] and len(manifest['files'])==1257
source=Path(bundle['source'])
for name,pin in manifest['files'].items():assert sha((source/name).read_bytes())==pin
peer=h4/'packs/r11-165-cef/interruption-audit/receipt.json'
assert sha(peer.read_bytes())=='65ea69ebbb23b63a4617e3af21302c86de29468d69435d4928d5ddb3399dcdd9'
process=h4/'phase4-native-process-snapshot.json'
snapshot=json.loads(process.read_bytes())
record=next(p for p in snapshot['processes'] if p['label']=='R11-165-CEF')
assert record['exit']==0 and 'No tasks are running' in record['tasklist']
assert snapshot['docker_exit']==0 and not snapshot['containers'].strip()
assert not (run/'host-result.json').exists()
files={str(p):sha(p.read_bytes()) for p in [run/'results.json',run/'host-request.json',run/'launch-spec.json',peer,process,h4/'bundles/R11-165-CEF/bundle.json',h4/'bundles/R11-165-CEF/source-manifest.json']}
out=h4/'packs/r11-165-cef/interruption-audit/root-baseline-only-attestation.json'
assert not out.exists()
d={'type':'ROOT_BASELINE_ONLY_RECOVERY_ATTESTATION','pack_id':'R11-165-CEF','bundle_sha256':sha(bundle_raw),'source_head':bundle['source_head'],'source_manifest_sha256':sha(manifest_raw),'source_files_currently_rehashed':manifest['files'],'native_results_sha256':sha(native_raw),'files_sha256':files,'baselines_reusable':107,'failed_group_reusable':False,'not_started_groups_reusable':False,'native_selected_mutations':165,'native_completed_mutations':0,'private_inventory_equals_full_frozen_source':True,'source_currently_rehashed_exact':True,'native_private_fully_restored':True,'native_source_unchanged':True,'native_terminal_status':'INFRASTRUCTURE_FAILURE','native_host_exit':'UNKNOWN_NO_HOST_RESULT_OR_LAUNCHER_RESULT','native_process_absent_and_no_container':True,'purpose':'Supply only baseline-only terminal/source assurances for exact original R11-165 bundle. Per-group raw proof/hash/profile/image/lock/runtime/environment/source/target validation remains mandatory in reuse driver. Do not synthesize a host result, accept a whole run, donate old mutation credit, or relax pending/failed baseline refusal.','H4_credit':0,'phase_acceptance':False}
out.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':sha(out.read_bytes()),'reusable_green_baselines':107,'H4_credit':0}),flush=True)
