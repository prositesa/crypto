import hashlib,json,subprocess,zipfile
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
area=root/'.cache/p7-claude-provider/continuation-20261124'
folder=area/'b6-account4-remaining-attribution-r12-01a20b62'
out=Path(__file__).resolve().parent/'R12_PARENT_INSPECTION.json'
assert not out.exists()
sha=lambda data:hashlib.sha256(data).hexdigest()
raw=(folder/'DELIVERY.json').read_bytes()
assert sha(raw)=='385f75eb297e15159c2efe4583fd977b4fa650243deeef3545eccdd132480ba9'
delivery=json.loads(raw)
archives=[p for p in folder.glob('*.zip') if sha(p.read_bytes())=='3768302c3a11bf9683410b60e821472f259d7defafbcad2bead3d366d0f95938']
assert len(archives)==1
with zipfile.ZipFile(archives[0]) as z:
    assert len(z.namelist())==len(set(z.namelist()))==24 and z.testzip() is None
    assert z.read('DELIVERY.json')==raw
    for row in delivery['files']:
        data=(folder/row['path']).read_bytes()
        assert sha(data)==row['sha256'] and len(data)==row['bytes']
        assert z.read(row['path'])==data
official=folder/'OFFICIAL_RUNTIME_ARCHIVE.zip'
assert sha(official.read_bytes())==delivery['official_archive_sha256']=='f44e2c84c65bfebb85c6035bbb753a8cc6c5488cc17aea5b78db06161141c811'
with zipfile.ZipFile(official) as z:
    assert len(z.namelist())==len(set(z.namelist()))==11 and z.testzip() is None
    summaries=[name for name in z.namelist() if name.endswith('/summary.json')]
    assert len(summaries)==1
    summary=json.loads(z.read(summaries[0]))
    assert summary['head']==delivery['measured_head'] and summary['verdict']=='GREEN'
    assert summary['findings']==[] and summary['machine']=='x86_64' and summary['python']=='3.14.8'
    assert summary['steps']['pytest-B']['report']=={'exit_status':0,'outcomes':{'passed':2},'deselected':0,'failures':[],'skips':{},'skip_ids':{}}
receipt=json.loads((folder/'OFFICIAL_RECEIPT.json').read_bytes())
assert receipt['state']=='TERMINAL' and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit']==0
for moment in ('before','after'):
    assert receipt[moment]['head']==delivery['measured_head'] and receipt[moment]['status_porcelain']==[]
assert receipt['before']['tracked_index_sha256']==receipt['after']['tracked_index_sha256']
assert not Path(receipt['worktree']).exists()
cost=json.loads((folder/'MEASURED_REMAINING_COST.json').read_bytes())
assert cost['safe_redundant_call']=='NO_SAFE_PATCH_PROVED'
assert cost['profile_overhead']=='UNKNOWN/NOT_ISOLATED'
row=cost['native_fsync_top_row'];edges=cost['complete_native_fsync_direct_edges']
assert row['total_calls']==sum(edge['total_calls'] for edge in edges)==1159
assert abs(row['self_seconds']-sum(edge['self_seconds'] for edge in edges))<1e-8
assert row['self_seconds']==18.407424093
assert len(edges)==4
for anchor in cost['source_contract_anchors']:
    data=subprocess.check_output(['git','show',f"{delivery['measured_head']}:{anchor['path']}"],cwd=root)
    assert sha(data)==anchor['file_sha256']
changed=subprocess.check_output(['git','diff','--name-only',delivery['base'],delivery['measured_head']],cwd=root,text=True).splitlines()
assert sorted(changed)==['docs/HANDOFF.md','tests/unit/brain/account_property_cost_probe.py']
for path,expected in {
    'tests/unit/brain/test_account_properties.py':'4a4e8d2045f99d9c3329cccb6544f8ce1f89da9cdcdfa4dab546ca26e983c86a',
    'tests/unit/brain/test_admin.py':'d7215a759f68583d887d41929e856047a6d4ffea64a9d51b2ad48b0c26c11390',
    'tests/unit/brain/account_property_cost_probe.py':delivery['observer_sha256'],
}.items():
    assert sha(subprocess.check_output(['git','show',f"{delivery['nevermerge_return_head']}:{path}"],cwd=root))==expected
lifecycle_raw=(folder/'LIFECYCLE.json').read_bytes()
assert sha(lifecycle_raw)=='eb2ac976a5296470ad85a800c1cc959b7879c06a3ee9e6dbc5b01c3138c6ffae'
lifecycle=json.loads(lifecycle_raw)
for row in lifecycle['files']:
    data=(folder/row['path']).read_bytes()
    assert sha(data)==row['sha256'] and len(data)==row['bytes']
cleanup=json.loads((folder/'OWNED_SOURCE_CLEANUP_TERMINAL.json').read_bytes())
assert cleanup['attempts']==1 and cleanup['exit']==0 and cleanup['absent']
target=Path(cleanup['source_worktree'])
assert target.resolve().is_relative_to((root/'.claude/worktrees').resolve()) and not target.exists()
registered=subprocess.check_output(['git','worktree','list','--porcelain'],cwd=root,text=True)
assert target.as_posix().lower() not in registered.replace('\\','/').lower()
assert (root/'.claude/worktrees/p7-account-properties-01a20b62').exists()
result={'format':'p7.r12.actual-attribution-parent-inspection.v1','delivery_sha256':sha(raw),'delivery_ZIP24_CRC_bytes_verified':True,'official_archive_sha256':sha(official.read_bytes()),'official_archive11_CRC_verified':True,'measured_head':delivery['measured_head'],'nevermerge_head':delivery['nevermerge_return_head'],'source_delta':changed,'x86_profiled_outcomes':{'passed':2},'pytest_profiled_seconds':39.82,'C_level_fsync_calls_x86_not_a_router_timing':1159,'C_level_fsync_profiled_self_seconds':cost['native_fsync_top_row']['self_seconds'],'four_direct_edges_sum_exactly':True,'profile_overhead':'UNKNOWN/NOT_ISOLATED','no_unprofiled_timing_floor_or_impossibility_claim':True,'inclusive_parent_times_not_added':True,'safe_patch_from_this_measurement_alone':'NO_SAFE_PATCH_PROVED','source_anchors_committed_blob_verified':True,'original_property_fixture_held':True,'official_frozen_and_new_owned_WT_absent':True,'nevermerge_branch_retained':True,'normal_finish_sync':'LOCK_HELD preserved','qualification_or_phase_credit':False}
out.write_bytes((json.dumps(result,indent=2)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out.read_bytes()),'verified':True}))
