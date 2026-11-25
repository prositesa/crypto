import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO')
area=root/'.cache/p7-claude-provider/continuation-20261124'
label='QUAL-P7-ACCOUNT-545A8-NATIVE-B-20261125'
head='545a809099f421c4051b9385b1c6bdb32b3a41ab'
base='18f92bba19c5e41ef5e85a999b8754b4837258db'
out=area/'b6-followup-parent-inspection-20261125/R11_NATIVE_B12_PARENT_INSPECTION.json'
assert not out.exists()
sha=lambda data:hashlib.sha256(data).hexdigest()
archive=root/f'.cache/integration/run-logs/{label}.zip'
assert sha(archive.read_bytes())=='c26c84bde5cbea1c1bff9ac075f07cd782664c38a8eb9a7be3c562a67e2f9622'
with zipfile.ZipFile(archive) as z:
    assert len(z.namelist())==len(set(z.namelist()))==15 and z.testzip() is None
    source=json.loads(z.read('workflow/source.json'))
    receipt=json.loads(z.read('linux-gate/receipt.json'))
    summary=json.loads(z.read('linux-gate/run-0001/summary.json'))
    raw_receipt=z.read('linux-gate/receipt.json')
    assert raw_receipt==z.read(f'receipts/{label}.json')
    for name in z.namelist():
        if name.startswith('receipts/'):
            assert z.read(name)==(root/'.cache/integration'/name).read_bytes()
    for item in (source,receipt):
        assert item['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
        for moment in ('before','after'):
            assert item[moment]['head']==head and item[moment]['detached']
            assert item[moment]['status_porcelain']==[]
        assert item['before']['tracked_index_sha256']==item['after']['tracked_index_sha256']
    assert source['head']==head and source['base']==base and source['status']=='GREEN'
    assert source['target']=='test2' and source['scope_platform']=='native'
    assert source['pregate_exit']==source['gate_exit']==0
    assert receipt['state']=='TERMINAL' and receipt['exit']==0
    assert len(source['required'])==12 and source['required']==receipt['scope']['required']
    assert not set(source['required']) & set(source['x86_only_mutation_policy'])
    assert summary['verdict']=='GREEN' and summary['findings']==[] and summary['complete']
    assert summary['head']==head and summary['machine']=='aarch64' and summary['python']=='3.14.8'
    assert summary['target']['name']=='test2' and summary['target']['hostname']=='trader-test2'
    assert summary['router']['host']=='root@172.31.0.4' and summary['router']['removed']
    report=summary['steps']['pytest-B']['report']
    assert report=={'exit_status':0,'outcomes':{'passed':263},'deselected':0,'failures':[],'skips':{},'skip_ids':{}}
    assert b'263 passed in 503.91s' in z.read('linux-gate/run-0001/router-pytest-B.log')
    pg=z.read('workflow/pregate.stdout.txt').decode()
    a=[line for line in pg.splitlines() if line.startswith('PREGATE-LEG-A ')]
    assert len(a)==1 and json.loads(a[0].split(' ',1)[1])==[]
    frozen=Path(source['frozen'])
    assert not frozen.exists()
    registered=subprocess.check_output(['git','worktree','list','--porcelain'],cwd=root,text=True)
    assert frozen.as_posix().lower() not in registered.replace('\\','/').lower()

wt=root/'.claude/worktrees/p7-account-properties-01a20b62'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=wt,text=True).strip()==head
assert subprocess.check_output(['git','status','--porcelain'],cwd=wt,text=True)==''
assert sorted(subprocess.check_output(['git','diff','--name-only','23d09bfdf777745afaf7e385b1282441641af979',head],cwd=root,text=True).splitlines())==['docs/HANDOFF.md','docs/spec/lessons.md','docs/spec/mistakes-ledger.md']
tool=wt/'scripts/linux_gate.py'
assert sha(tool.read_bytes())=='0b4e6e3cf1d7bada4f80ab2c1e6b256580a2eb7ec18e1d0eef8910802ddff35e'
spec=importlib.util.spec_from_file_location('p7_native_cleanup_transport',tool)
gate=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=gate
spec.loader.exec_module(gate)
run=Path(summary['router']['run']).name
assert gate._ROUTER_RUN_RE.fullmatch(run) and run.startswith(label+'-')
expected='/data/test-runs/'+run
assert summary['router']['run']==expected
remote="import json,os,time; print(json.dumps({'run_absent':not os.path.lexists("+repr(expected)+"),'scratch_B_absent':not os.path.lexists('/data/s/B'),'utc_ns':time.time_ns(),'monotonic_ns':time.monotonic_ns()}))"
link=gate.RouterLink.default('test2')
gate.check_target(link,root)
host_before={'utc_ns':time.time_ns(),'monotonic_ns':time.monotonic_ns()}
code,body=link.remote(shlex.join([gate.ROUTER_PYTHON,'-I','-c',remote]),cwd=root)
host_after={'utc_ns':time.time_ns(),'monotonic_ns':time.monotonic_ns()}
assert code==0
cleanup=json.loads(body)
assert cleanup['run_absent'] and cleanup['scratch_B_absent']

points={}
for phase in ('before','during','after'):
    p=root/f'.cache/integration/p7-account-545a8-native-load-20261125/{phase}.json'
    d=json.loads(p.read_bytes())
    assert d['source_head']==head and d['state']=='OBSERVED_PUBLIC_POINT_SAMPLE'
    assert d['sample']['hostname']=='trader-test2' and d['sample']['euid']==0
    assert d['sample']['loadavg']['state']=='OBSERVED'
    points[phase]={'sha256':sha(p.read_bytes()),'loadavg':d['sample']['loadavg']['value'],'cgroup_memory_current':d['sample']['cgroup_memory_current']['value'],'cgroup_memory_max':d['sample']['cgroup_memory_max']['value'],'host_before':d['host_before'],'host_after':d['host_after']}

plan=area/'r11-native-acceptance-plan-20261125'
manifest=(plan/'MANIFEST.json').read_bytes()
assert sha(manifest)=='33857ea59b310f36f355b5441e2e2f4ea0dcb164534e56b3100284477c3bec56'
packet=[p for p in plan.glob('*.zip') if sha(p.read_bytes())=='fe2994adad8eb35c1d3c87e5a7359d4e3c402ac75316e1bf78522832bd56829d']
assert len(packet)==1
with zipfile.ZipFile(packet[0]) as z:
    assert len(z.namelist())==len(set(z.namelist()))==14 and z.testzip() is None
    assert z.read('MANIFEST.json')==manifest
    for name,row in json.loads(manifest)['files'].items():
        data=(plan/name).read_bytes()
        assert sha(data)==row['sha256'] and len(data)==row['bytes'] and z.read(name)==data

disposition_path=area/'b6-r8-owned-wt-disposition-20261125/DISPOSITION.json'
disposition_raw=disposition_path.read_bytes()
assert sha(disposition_raw)=='ea9ccc8ca5a4f63970b58c2c7ef314de66cbc80c66bc6df955203b166a2e5926'
disposition=json.loads(disposition_raw)
assert disposition['exit_code']==0 and disposition['attempts']==1
assert not disposition['force_or_recursive_shell_or_alternate']
assert not Path(disposition['target']).exists()
assert Path(disposition['target']).as_posix().lower() not in registered.replace('\\','/').lower()
for key in ('before','process_before','owned_archive'):
    row=disposition[key]
    assert sha(Path(row['path']).read_bytes())==row['sha256']
with zipfile.ZipFile(disposition['owned_archive']['path']) as z:
    assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==11
for ref in ('refs/heads/codex/p7-b6-r8-01a20b62','refs/remotes/origin/codex/p7-b6-r8-01a20b62'):
    assert subprocess.check_output(['git','rev-parse',ref],cwd=root,text=True).strip()=='250a170b7a0cc6070fc25602a61ce3d07f78de47'

proof={'format':'p7.r11.native-parent-inspection.v1','label':label,'head':head,'base':base,'status':'GREEN_CURRENT_AFFECTED_NATIVE_B12','A':'NOT_REQUIRED_LITERAL_EMPTY','outcomes':report['outcomes'],'skips':{},'archive_sha256':sha(archive.read_bytes()),'CRC_unique_byte_verified_members':15,'source_index_clean_unchanged':True,'machine':summary['machine'],'python':summary['python'],'pytest_seconds':503.91,'gate_step_seconds':summary['steps']['pytest-B']['seconds'],'max_rss_kib':summary['max_rss_kib'],'target':'test2','official_remote_run_removed':True,'fresh_readonly_cleanup':cleanup,'cleanup_host_before':host_before,'cleanup_host_after':host_after,'owned_frozen_worktree_absent':True,'source_23d09_equivalent_except_docs3':True,'x86263_source':'23d09bfdf777745afaf7e385b1282441641af979','load_points':points,'load_limits':'Three public point samples, no peak or controlled timing comparison. Host and target clock domains retained separately. Sampler test_started=false denotes that sampler starts no test; official receipt proves actual native job.','frozen_plan_manifest_sha256':sha(manifest),'plan_ZIP14_verified':True,'R8_owned_WT_disposition_sha256':sha(disposition_raw),'R8_branch_refs_and_archives_preserved':True,'whole_phase_or_vendor_or_PAPER_or_deploy_acceptance':False}
out.write_bytes((json.dumps(proof,indent=2)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out.read_bytes()),'native_passed':263,'owned_cleanup_verified':True}))
