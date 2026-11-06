from pathlib import Path
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import time

ROOT = Path('C:/Users/NSDAA/CRYPTO')
target = Path(sys.argv[1]).resolve()
label, case = sys.argv[2:4]
assert target.is_relative_to(ROOT/'.cache/p6-full-closure')
assert re.fullmatch('[A-Za-z0-9-]+', label)
CASES = {
    'release-recovery': ('tests.unit.deploy.test_brain_release', '--root-recovery'),
    'helper-core': ('tests.unit.deploy.test_brain_spawn_helper', '--root-native'),
    'helper-protocol': ('tests.unit.deploy.test_brain_spawn_helper', '--root-native-protocol'),
    'helper-pty': ('tests.unit.deploy.test_brain_spawn_helper', '--root-native-pty'),
    'helper-cleanup': ('tests.unit.deploy.test_brain_spawn_helper', '--root-native-cleanup'),
    'helper-lifecycle': ('tests.unit.deploy.test_brain_spawn_helper', '--root-native-lifecycle'),
    'root-policy': ('tests.unit.deploy.test_brain_root_policy', '--root-native-policy'),
    'root-policy-ir06': ('tests.unit.deploy.test_brain_root_policy', '--root-native-policy'),
    'attestd-listener': ('tests.safebox.attestd.test_runtime', '--root-listener'),
    'runner-release-access': ('tests.unit.deploy.test_brain_runner_release_access', '--root-native-release-access'),
    'policy-projection': ('tests.unit.deploy.test_account_operation_policy_projection', '--root-native-policy-projection'),
    'helper-no-start': ('tests.safebox.attestd.test_helper_client', '--root-no-start'),
    'account-root-storage': ('tests.unit.deploy.test_brain_account_operation_lifecycle', '--root-storage'),
    'retained-lookup-rootfs': ('tests.unit.deploy.test_brain_account_operation_lifecycle', '--root-lookup29'),
}
CASES['root-ssh-maintenance'] = ('tests.unit.deploy.test_supervisor', '--root-maintenance')
module_name, flag = CASES[case]
NEW_MANUAL_CASES = {'helper-no-start': ['authenticated-local-refusal', 'authenticated-local-refusal-caller-cancel'], 'account-root-storage': ['one-shot-storage', 'retained-claim-orphan-history-refusal']}
NEW_MANUAL_PINS = {'tests/safebox/attestd/test_helper_client.py': 'd3ad9426545c6fa2a37fe870a096ce8d8e189f9d3308c8723b6acfcb38a3ea33', 'tests/unit/deploy/test_brain_account_operation_lifecycle.py': 'e8c3fcd143733965405bb42b231ba045819589ac6cbead61f5fdbb8fa27e5554'}
source=target/'source'
manifest=json.loads((target/'manifest.json').read_text(encoding='utf-8'))
if case == 'root-ssh-maintenance':
    raise RuntimeError('R2_SOURCE_PIN_PENDING_ROOT_POSTFIX_COMMIT')
    assert target == ROOT/'.cache/p6-full-closure/ssh-maintenance-43e1'
    assert label == 'P6-ROOT-SSH-MAINTENANCE-43E1'
    assert manifest['head'] == '43e1ee00c8f160f0d5c4acf42d4418446a77b063'
    assert manifest.get('all_git_blobs_match') is True
    assert manifest.get('worktree_status_at_freeze') == ''
    assert not manifest.get('overlays')
    assert manifest['file_count'] == len(manifest['files']) == 2309
    assert hashlib.sha256((target/'manifest.json').read_bytes()).hexdigest() == '46adfb2795802e71ed899afd4fa51373fbc441c2a4bf9fcb14b980630f71859b'
    assert manifest['archive_sha256'] == 'f27117cf0c6317b6e07777ad914d8f99a08c9faf5ea9444f84af2f2ee2f0147f'
    for ssh_path, ssh_pin in {'deploy/router/supervisor.py': 'c799874b734d84b96604ac82fa98d6e9b66acc3aba2d7ef13571edea938818f7', 'deploy/router/supervisor_image.py': '4108765e08b0270ee1630243024710b1cf03c45dc9ad11e2626b2eeec109daa9', 'tests/unit/deploy/test_supervisor.py': '40a72015e4ab4180b94b0f28da8d0f62bddba4f2497e5edc40093561d0691431'}.items():
        assert manifest['files'][ssh_path] == ssh_pin
    assert {p.relative_to(source).as_posix() for p in source.rglob('*') if p.is_file()} == set(manifest['files'])
    assert all(not (source/n).is_symlink() and (source/n).stat().st_nlink == 1 for n in manifest['files'])

if case in NEW_MANUAL_CASES:
    manual_path = module_name.replace('.', '/') + '.py'
    assert manifest['files'][manual_path] == NEW_MANUAL_PINS[manual_path]

if case == 'retained-lookup-rootfs':
    assert manifest.get('all_git_blobs_match') is True
    assert not manifest.get('overlays'), 'actual committed source only'
    for lookup_path, lookup_pin in {'deploy/router/brain_account_operations.py': 'd9fb3477d332ab0ae7b0ade87ac3119d11c9e6b853d7ee9833492d2753267771', 'deploy/router/brain_spawn_helper.py': '5b73edeac54c39e81d887bdaf482088a9c28ceb31f57070aa8a95f6ca2da21d8', 'tests/unit/deploy/test_brain_account_operation_lifecycle.py': '18277a814ceecf279acbc24d93c77c9167dd1c1338a667bc6f3dbca3ffae9159'}.items():
        assert manifest['files'][lookup_path] == lookup_pin

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def identities():
    return ([n for n,d in manifest['files'].items() if not (source/n).is_file() or sha(source/n)!=d]
            + ([] if sha(target/'frozen.zip')==manifest['archive_sha256'] else ['ZIP']))

before=identities(); assert not before,before
out=target/label;out.mkdir();evidence=out/'retained';evidence.mkdir()
image='trader-linux-test:c4c2f8cdce5c'
image_before=subprocess.check_output(['docker','image','inspect',image,'--format','{{.Id}}'],encoding='utf-8').strip()
assert image_before=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
sys.dont_write_bytecode=True
spec=importlib.util.spec_from_file_location('p6_root_gate',source/'scripts/linux_gate.py')
assert spec and spec.loader
gate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gate;spec.loader.exec_module(gate)
if case == 'root-ssh-maintenance':
    owned_before = subprocess.check_output(
        ['docker','ps','-aq','--filter','label='+gate.LABEL_KEY+'.label='+label],
        encoding='utf-8').strip()
    assert owned_before == '', 'owned Docker label must be empty before creating its run'

code="""import runpy,sys,tarfile,pathlib
sys.dont_write_bytecode=True
sys.path.insert(0,'/work')
module,flag=sys.argv[1:3]
sys.argv=[module,flag]
try:
    runpy.run_module(module,run_name='__main__')
    expected_manual = {
        'tests.safebox.attestd.test_helper_client': ('--root-no-start', ['authenticated-local-refusal','authenticated-local-refusal-caller-cancel']),
        'tests.unit.deploy.test_brain_account_operation_lifecycle': ('--root-storage', ['one-shot-storage','retained-claim-orphan-history-refusal']),
    }
    if module in expected_manual:
        import json
        expected_flag, controls = expected_manual[module]
        assert flag == expected_flag
        print(json.dumps({'status':'ROOT_BOUNDED_MANUAL_ONLY_PASS','controls':controls,
                          'account_or_release_accepted':False,
                          'uid1120_or_arm_accepted':False}),flush=True)
finally:
    roots=[]
    for prefix in ('trader-brain-release-recovery-','brain-image-fixture-','brain-root-policy-','trader-runner-release-access-','trader-policy-projection-','helper-no-start-','brain-operation-storage-','brain-operation-replay-'):
        roots.extend(pathlib.Path('/run').glob(prefix+'*'))
    with tarfile.open('/evidence/retained-fixtures.tar','w',format=tarfile.PAX_FORMAT) as archive:
        for root in sorted(roots):
            archive.add(root,arcname=root.name,recursive=True)
"""
if case == 'retained-lookup-rootfs':
    code="import runpy,sys,tarfile,pathlib,json\nsys.dont_write_bytecode=True\nsys.path.insert(0,'/work')\nmodule,flag=sys.argv[1:3]\nassert module == 'tests.unit.deploy.test_brain_account_operation_lifecycle' and flag == '--root-lookup29'\ncontrols=[]\ntry:\n    for selected, names in [('--root-lookup', ['absent', 'absent-race', 'none', 'partial', 'orphan', 'gap', 'hardlink', 'mode', 'terminal', 'trailing', 'swap', 'directory-swap']), ('--root-lookup-relation', ['start-one', 'start-two', 'started-one', 'finished-empty', 'finished-two', 'finished-verdict', 'verify-empty', 'finished-one', 'verify-one', 'verify-two', 'capture-clean', 'capture-repeat', 'capture-sticky', 'claim-bool-version', 'claim-bool-issued']), ('--root-lookup-before-start', ['COMPLETE', 'UNCONFIRMED'])]:\n        sys.argv=[module,selected]\n        try:\n            runpy.run_module(module,run_name='__main__')\n        except SystemExit as outcome:\n            if type(outcome.code) is not int or outcome.code != 0:\n                raise\n        controls.extend(selected+':'+name for name in names)\n    assert controls == ['--root-lookup:absent', '--root-lookup:absent-race', '--root-lookup:none', '--root-lookup:partial', '--root-lookup:orphan', '--root-lookup:gap', '--root-lookup:hardlink', '--root-lookup:mode', '--root-lookup:terminal', '--root-lookup:trailing', '--root-lookup:swap', '--root-lookup:directory-swap', '--root-lookup-relation:start-one', '--root-lookup-relation:start-two', '--root-lookup-relation:started-one', '--root-lookup-relation:finished-empty', '--root-lookup-relation:finished-two', '--root-lookup-relation:finished-verdict', '--root-lookup-relation:verify-empty', '--root-lookup-relation:finished-one', '--root-lookup-relation:verify-one', '--root-lookup-relation:verify-two', '--root-lookup-relation:capture-clean', '--root-lookup-relation:capture-repeat', '--root-lookup-relation:capture-sticky', '--root-lookup-relation:claim-bool-version', '--root-lookup-relation:claim-bool-issued', '--root-lookup-before-start:COMPLETE', '--root-lookup-before-start:UNCONFIRMED'] and len(controls) == len(set(controls)) == 29\n    print(json.dumps({'status':'ROOT_RETAINED_LOOKUP_FS_ONLY_PASS','controls':controls,\n                      'account_or_release_accepted':False,'clock_or_factory_accepted':False,\n                      'uid1120_or_arm_accepted':False}),flush=True)\nfinally:\n    roots=[]\n    for prefix in ('trader-brain-release-recovery-','brain-image-fixture-','brain-root-policy-','trader-runner-release-access-','trader-policy-projection-','helper-no-start-','brain-operation-storage-','brain-operation-replay-','brain-operation-lookup-'):\n        roots.extend(pathlib.Path('/run').glob(prefix+'*'))\n    with tarfile.open('/evidence/retained-fixtures.tar','w',format=tarfile.PAX_FORMAT) as archive:\n        for fixture in sorted(roots):\n            archive.add(fixture,arcname=fixture.name,recursive=True)\n"
command=(gate.VENV_PYTHON,'-I','-B','-c',code,module_name,flag)
container=gate.ContainerSpec(image=image,command=gate.inner_command('run',rest=command),user='0:0',
    mounts=(gate.source_mount(source),gate.Mount(target=gate.SCRATCH),
            gate.Mount(target='/evidence',source=str(evidence),kind='bind')),
    labels=((gate.LABEL_KEY,'1'),(gate.LABEL_KEY+'.label',label),(gate.LABEL_KEY+'.step','root-supplement')))
result={k:v for k,v in manifest.items() if k!='files'}
result.update(label=label,case=case,state='RUNNING',before=before,image_before=image_before,
              scope='SUPPLEMENTAL_NATIVE_X86_ROOT_ONLY; no Router or phase/full-loader acceptance',
              command=command,runner_script_sha256=sha(Path(__file__)))
receipt=out/'result.json';receipt.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'label':label,'state':'RUNNING','case':case,'head':manifest['head']}),flush=True)
start=time.perf_counter()
completed=gate.run_container(container,out/'raw.log',180)
after=identities()
image_after=subprocess.check_output(['docker','image','inspect',image,'--format','{{.Id}}'],encoding='utf-8').strip()
text=(out/'raw.log').read_text(encoding='utf-8')
reports=[]
for line in text.splitlines():
    if line.startswith('{'):
        try:
            value=json.loads(line)
        except ValueError:
            continue
        if isinstance(value,dict) and ('controls' in value or value.get('status')=='PASS'):
            reports.append(value)
if case == 'root-ssh-maintenance':
    after += ([] if {p.relative_to(source).as_posix() for p in source.rglob('*') if p.is_file()} == set(manifest['files']) else ['SOURCE_CENSUS'])
    after += ([] if all(not (source/n).is_symlink() and (source/n).stat().st_nlink == 1 for n in manifest['files']) else ['SOURCE_LINKS'])
    # Genuine module receipt only; the wrapper synthesizes no PASS or pytest count.
    for ssh_line in text.splitlines():
        if not ssh_line.startswith('{'):
            continue
        try:
            ssh_value = json.loads(ssh_line)
        except ValueError:
            continue
        if isinstance(ssh_value, dict) and ssh_value.get('status') == 'ROOT_MAINTENANCE_FS_ONLY_PASS':
            reports.append(ssh_value)

native=completed.result or {}
report=reports[-1] if reports else {}
qualified=(completed.exit_code==0 and not completed.timed_out and not after and image_before==image_after
           and native.get('machine')=='x86_64' and native.get('python')=='3.14.8'
           and native.get('steps',{}).get('snapshot',{}).get('files')==manifest['file_count']
           and native.get('steps',{}).get('snapshot',{}).get('skipped')==0
           and native.get('steps',{}).get('run',{}).get('exit')==0 and bool(report))
if case=='attestd-listener':
    qualified = (qualified and len(reports)==2
                 and reports[0].get('control')=='UID1120_LISTENER_ONLY'
                 and reports[0].get('status')=='PASS'
                 and reports[0].get('uid')==1120 and reports[0].get('gid')==1120
                 and reports[0].get('groups')==[1110]
                 and type(reports[0].get('listener_inode')) is int
                 and reports[0]['listener_inode']>0
                 and reports[1].get('control')=='ROOT_PREBIND_DROP_RELISTEN'
                 and reports[1].get('status')=='PASS'
                 and reports[1].get('scope')=='native_listener_kernel_only_no_release_or_producer_acceptance')
elif case=='runner-release-access':
    qualified = (qualified and report.get('status')=='PASS'
                 and report.get('controls')==['native-deploy-build','native-runner-import','metadata-denied','version-and-packages-list-denied','restart-selection','unavailable-code-held']
                 and report.get('scope')=='X86_ROOT_SUPPLEMENT_ONLY; fixture facts/broker not release authority; ARM Root/P0 open'
                 and isinstance(report.get('dependency_inventory_sha256'),str)
                 and re.fullmatch('[0-9a-f]{64}',report['dependency_inventory_sha256']) is not None
                 and report.get('retained_fixture','').startswith('/run/trader-runner-release-access-'))
elif case=='policy-projection':
    qualified = (qualified and report.get('status')=='ROOT_POLICY_PROJECTION_FS_ONLY_PASS'
                 and report.get('controls')==['publish-root444','shared-directory-flock','postcommit-failure-retired','accept-final-fence-retired','empty-installation-retired','different-publication-preserved','foreign-leaf-refused']
                 and report.get('approval_or_installation_accepted') is False
                 and report.get('clock_or_mount_topology_accepted') is False
                 and report.get('retained_fixture','').startswith('/run/trader-policy-projection-'))
elif case in NEW_MANUAL_CASES:
    qualified = (qualified and set(native)=={'started_utc','machine','python','max_rss_kib','steps'} and set(native.get('steps',{}))=={'snapshot','install','run'} and all(type(step.get('exit')) is int and step['exit']==0 for step in native['steps'].values()) and len(reports)==1
                 and set(report)=={'status','controls','account_or_release_accepted','uid1120_or_arm_accepted'}
                 and report.get('status')=='ROOT_BOUNDED_MANUAL_ONLY_PASS'
                 and report.get('controls')==NEW_MANUAL_CASES[case]
                 and report.get('account_or_release_accepted') is False
                 and report.get('uid1120_or_arm_accepted') is False)
elif case=='retained-lookup-rootfs':
    qualified = (qualified and set(native)=={'started_utc','machine','python','max_rss_kib','steps'}
                 and set(native.get('steps',{}))=={'snapshot','install','run'}
                 and all(type(step.get('exit')) is int and step['exit']==0 for step in native['steps'].values())
                 and len(reports)==1
                 and set(report)=={'status','controls','account_or_release_accepted','clock_or_factory_accepted','uid1120_or_arm_accepted'}
                 and report.get('status')=='ROOT_RETAINED_LOOKUP_FS_ONLY_PASS'
                 and report.get('controls')==['--root-lookup:absent', '--root-lookup:absent-race', '--root-lookup:none', '--root-lookup:partial', '--root-lookup:orphan', '--root-lookup:gap', '--root-lookup:hardlink', '--root-lookup:mode', '--root-lookup:terminal', '--root-lookup:trailing', '--root-lookup:swap', '--root-lookup:directory-swap', '--root-lookup-relation:start-one', '--root-lookup-relation:start-two', '--root-lookup-relation:started-one', '--root-lookup-relation:finished-empty', '--root-lookup-relation:finished-two', '--root-lookup-relation:finished-verdict', '--root-lookup-relation:verify-empty', '--root-lookup-relation:finished-one', '--root-lookup-relation:verify-one', '--root-lookup-relation:verify-two', '--root-lookup-relation:capture-clean', '--root-lookup-relation:capture-repeat', '--root-lookup-relation:capture-sticky', '--root-lookup-relation:claim-bool-version', '--root-lookup-relation:claim-bool-issued', '--root-lookup-before-start:COMPLETE', '--root-lookup-before-start:UNCONFIRMED']
                 and report.get('account_or_release_accepted') is False
                 and report.get('clock_or_factory_accepted') is False
                 and report.get('uid1120_or_arm_accepted') is False)
elif case=='root-ssh-maintenance':
    qualified = (qualified and set(native)=={'started_utc','machine','python','max_rss_kib','steps'}
                 and set(native.get('steps',{}))=={'snapshot','install','run'}
                 and all(type(step.get('exit')) is int and step['exit']==0 for step in native['steps'].values())
                 and len(reports)==1
                 and set(report)=={'status','ssh_or_release_accepted'}
                 and report.get('status')=='ROOT_MAINTENANCE_FS_ONLY_PASS'
                 and report.get('ssh_or_release_accepted') is False)
elif case=='release-recovery':
    qualified=qualified and report.get('status')=='PASS' and report.get('count')==26 and report.get('runtime_build')=='UNRUN'
else:
    expected = {
        'helper-cleanup': ('ROOT_CLEANUP_FIXTURE_PASS', 2, 'production_release_accepted'),
        'helper-lifecycle': ('ROOT_LIFECYCLE_FIXTURE_PASS', 3, 'production_release_accepted'),
        'helper-protocol': ('ROOT_PROTOCOL_FIXTURE_PASS', 5, 'production_release_accepted'),
        'helper-pty': ('ROOT_PTY_FIXTURE_PASS', 4, 'production_backend_accepted'),
        'root-policy': ('ROOT_POLICY_FIXTURE_PASS', 6, 'production_release_accepted'),
        'root-policy-ir06': ('ROOT_POLICY_FIXTURE_PASS', 10, 'production_release_accepted'),
        'helper-core': ('ROOT_KERNEL_FIXTURE_PASS', None, 'production_SF1_or_IMAGE_backend_accepted'),
    }
    status, count, denial = expected[case]
    controls = report.get('controls', [])
    qualified = (qualified and report.get('status')==status and report.get(denial) is False
                 and isinstance(controls,list) and len(controls)>0 and len(set(controls))==len(controls)
                 and (count is None or len(controls)==count))
if case == 'root-ssh-maintenance':
    owned_after = subprocess.check_output(
        ['docker','ps','-aq','--filter','label='+gate.LABEL_KEY+'.label='+label],
        encoding='utf-8').strip()
    qualified = qualified and owned_after == ''
    result.update(owned_docker_label=label, owned_before=owned_before, owned_after=owned_after,
                  owned_label_removed=owned_after == '')

result.update(exit=completed.exit_code,timed_out=completed.timed_out,seconds=time.perf_counter()-start,
              after=after,image_after=image_after,native=native,report=report,qualified=qualified,
              state='QUALIFIED_SUPPLEMENTAL_ROOT_ONLY' if qualified else 'RED_OR_UNQUALIFIED',
              log_sha256=sha(out/'raw.log'),retained={p.name:sha(p) for p in evidence.iterdir() if p.is_file()})
receipt.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
sys.stdout.reconfigure(encoding='utf-8')
print(json.dumps({k:result[k] for k in ('label','state','exit','qualified','log_sha256','report','retained')}),flush=True)
if not qualified:
    print(text[-6000:],flush=True)
raise SystemExit(0 if qualified else 1)
