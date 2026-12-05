from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import time

CANON = Path('C:/Users/NSDAA/CRYPTO')
PACKET = CANON / '.cache/integration/p7-components-20261201/default-export-scope-816a'
OUTPUT = Path(__file__).resolve().parent
MANIFEST = 'b45ec89646b022182a87ef3db10242f023b20e31cc5518dfe7c38eda0ec83fff'
EXPECTED_CANDIDATE = 'dfac643998c4e1b711fa6e2da94ace44dd37849d106460686e1531d2c9b82673'
IMAGE = 'sha256:8115a2d27ad5d3fed6c9a045a9c211ca300af0f0626e59289692a39449a03cce'
NAME = 'p7-default-export-scope-816a-01a23028-20261203'
SCOPE = 'default-export-pregate-scope'
TOOL = CANON / '_wf/claude-85437152/pregate.py'
EXPECTED_TOOL = '5ff22e4583645fa46205dce7f29df481fd903937d7838fb265cc1c1ef225f634'
EXPECTED_CASES = (
    'unchanged',
    'actual-export-change-adds-original-test',
    'unrelated-same-basename',
    'dedup-existing-direct-io-consumer',
    'retains-independent-existing-b',
    'changed-export-refuses-deleted-consumer',
    'deletion-with-no-export-change',
)
EXPECTED_EXTERNAL = (
    'browser_scope_controls.py',
    'p5_venue_controls.py',
    'self_oracle_guard.py',
    'strict_projection_guard.py',
    'fence_guard.py',
)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def inspect_container(reference):
    fmt = '{"id":{{json .Id}},"running":{{json .State.Running}},"exit":{{json .State.ExitCode}},"owner":{{json (index .Config.Labels "p7.owner")}},"scope":{{json (index .Config.Labels "p7.scope")}},"image":{{json .Image}}}'
    done = subprocess.run(['docker','container','inspect','--format',fmt,reference],capture_output=True,check=False,timeout=30)
    if done.returncode:
        if b'No such container' in done.stderr or b'No such object' in done.stderr:
            return None
        raise RuntimeError('owned controller container inspection failed')
    return json.loads(done.stdout)

assert sha(PACKET/'manifest.json') == MANIFEST
manifest = json.loads((PACKET/'manifest.json').read_bytes())
for name, record in manifest['files'].items():
    path = PACKET/name
    assert path.is_file() and not path.is_symlink() and not path.is_junction()
    body = path.read_bytes()
    assert {'sha256':hashlib.sha256(body).hexdigest(),'bytes':len(body)} == record
    if path.suffix == '.py':
        compile(body, str(path), 'exec')
assert manifest['candidate']['sha256'] == EXPECTED_CANDIDATE
assert manifest['files']['pregate.candidate.py']['sha256'] == EXPECTED_CANDIDATE
assert type(manifest['controller']['cases']) is int
assert manifest['controller']['cases'] == len(EXPECTED_CASES)
assert tuple(manifest['external_inputs']) == EXPECTED_EXTERNAL
for name in EXPECTED_EXTERNAL:
    record = manifest['external_inputs'][name]
    assert record['runtime_path'] == 'existing/' + name
    path = PACKET/record['runtime_path']
    assert path.is_file() and not path.is_symlink() and not path.is_junction()
    body = path.read_bytes()
    assert {'sha256':hashlib.sha256(body).hexdigest(),'bytes':len(body)} == {
        'sha256':record['sha256'], 'bytes':record['bytes'],
    }
    compile(body, str(path), 'exec')
assert sha(TOOL) == EXPECTED_TOOL
assert inspect_container(NAME) is None, 'refuse existing container name; no takeover'
image = subprocess.run(['docker','image','inspect','--format','{{.Id}}',IMAGE],capture_output=True,check=False,timeout=30)
assert image.returncode == 0 and image.stdout.decode().strip() == IMAGE
prior = json.loads((CANON/'.cache/integration/p7-browser-20261202/common-builder-proposal/p5-row1612-enum-linux-controls/result.json').read_bytes())
wait_ms = prior['timeout_ms_from_FUNCTIONAL_JOURNAL_WAIT_MS']
assert type(wait_ms) is int and wait_ms == 90000
command = ['docker','run','--name',NAME,'--label','p7.owner=01a23028','--label','p7.scope='+SCOPE,'--pull=never','--platform','linux/amd64','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--user','1000:1000','--memory','1g','--cpus','1','--tmpfs','/tmp:rw,nosuid,nodev,mode=1777','--env','HOME=/tmp','--env','PYTHONUTF8=1','--env','LANG=C.UTF-8','--workdir','/tmp','--mount','type=bind,src='+str(PACKET)+',dst=/packet,readonly',IMAGE,'/opt/venv/bin/python','-I','-B','/packet/default_export_scope_controls.py','--packet','/packet','--manifest-sha256',MANIFEST]
start = time.monotonic()
timed_out = False
try:
    done = subprocess.run(command,stdin=subprocess.DEVNULL,capture_output=True,check=False,timeout=wait_ms/1000)
    stdout,stderr,exit_code=done.stdout,done.stderr,done.returncode
except subprocess.TimeoutExpired as error:
    timed_out=True
    stdout,stderr,exit_code=error.stdout or b'',error.stderr or b'',None
(OUTPUT/'stdout.txt').write_bytes(stdout)
(OUTPUT/'stderr.txt').write_bytes(stderr)
container=inspect_container(NAME)
removed=False
if container is not None:
    assert container['owner']=='01a23028' and container['scope']==SCOPE and container['image']==IMAGE
    assert not container['running'] or timed_out
    cleanup=['docker','container','rm',*(['--force'] if timed_out else []),container['id']]
    cleanup_result=subprocess.run(cleanup,capture_output=True,check=False,timeout=30)
    assert cleanup_result.returncode==0
    removed=inspect_container(NAME) is None
canonical_after=sha(TOOL)
lines=stdout.decode('utf-8',errors='replace').splitlines()
pass_lines=[line for line in lines if line.startswith('PASS ')]
expected_cases=list(EXPECTED_CASES)
actual_cases=[line.split(' ',2)[1] for line in pass_lines]
passed=(not timed_out and exit_code==0 and actual_cases==expected_cases and 'DEFAULT-EXPORT-PREGATE-SCOPE-CONTROLS PASS 7 OWNED_CLEANUP' in lines and removed and container is not None and container['exit']==0 and not container['running'] and stderr==b'' and canonical_after==EXPECTED_TOOL)
result={'classification':'PRIVATE_WORKFLOW_SCOPE_CONTROLLER_NOT_PRODUCT_OR_PHASE','input_manifest_sha256':MANIFEST,'candidate_sha256':manifest['candidate']['sha256'],'driver_sha256':sha(Path(__file__)),'command':command,'seconds':round(time.monotonic()-start,3),'timeout_ms_from_FUNCTIONAL_JOURNAL_WAIT_MS':wait_ms,'timed_out':timed_out,'exit':exit_code,'actual_pass_lines':pass_lines,'expected_cases':expected_cases,'container':container,'container_removed':removed,'canonical_before_after_sha256':[EXPECTED_TOOL,canonical_after],'canonical_workflow_unchanged':canonical_after==EXPECTED_TOOL,'phase_accepted':False,'status':'PASS7' if passed else 'FAIL','utc':datetime.datetime.now(datetime.UTC).isoformat()}
(OUTPUT/'result.json').write_bytes((json.dumps(result,indent=2)+'\n').encode('utf-8'))
print(json.dumps({'status':result['status'],'exit':exit_code,'seconds':result['seconds'],'cases':len(pass_lines),'container_removed':removed,'result_sha256':sha(OUTPUT/'result.json')}))
raise SystemExit(0 if passed else 1)
