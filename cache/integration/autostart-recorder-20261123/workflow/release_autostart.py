"""Record reused exact-input qualification and prepare the reviewed production kit."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

root=Path(__file__).resolve().parents[2]
repo=root/'.cache/autostart-recorder-20261123'
canonical=Path('C:/Users/NSDAA/CRYPTO')
area=canonical/'.cache/integration/autostart-recorder-20261123'
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],check=True,capture_output=True,env=env).stdout
baseline='d5152cc8e253a1315009710d2ed313d1ffc1cb5a'
assert git('rev-parse','HEAD').decode().strip()=='5e156b5b21f6b98fc39950d4a942df180385386b'
assert git('rev-parse','origin/main').decode().strip()=='c96269a3d59cfe13b6db088edf0a5ea86941e176'
proof=json.loads((area/'current-main-source-proof.json').read_bytes())
for name,expected in proof['identical_files_sha256'].items():
    assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==expected,name
receipts={}
for suffix in ['X86-A','X86-B','NATIVE-A','NATIVE-B']:
    path=canonical/'.cache/integration/qualifications'/('QUAL-AUTOSTART-d515-'+suffix)/'result.json'
    data=json.loads(path.read_bytes())
    assert data['head']==baseline and data['status']=='GREEN' and data['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and data['worktree_removed'] is True
    receipts[suffix]={'result':str(path),'archive_sha256':data['archive_sha256'],'required':data['required']}
preservation=json.loads((area/'production-preservation-paths-20261124.json').read_bytes())
assert all(value in {'PRESERVED_MOUNT','IDENTICAL_IN_IMAGE'} for value in preservation['comparison'].values())
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
lines=before.decode().splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('- **AUTOSTART:**'):
        lines[i]='- **AUTOSTART:** release source runtime/image tests byte-identical to d515 qualification (x86/native B1443/A35 GREEN, four clean receipts); final5e156 full pre-gate GREEN with no affected runtime legs, new native boot/restart1PASS each. PR214 ready for verified source merge. Production image4b6e2420f1 uploaded by user; actual vps mountlist/settings and executable preservation measured. User-only production prepare/swap kit deploy/router/AUTOSTART-PRODUCTION.md; production remains unchanged until actual user outcome and read-only startup verification.\n'
    elif line.startswith('| AUTOSTART recorder/history |'):
        lines[i]='| AUTOSTART recorder/history | Root Codex01a20925 | Exact unchanged runtime qualification reused, final delta pre-gate GREEN, actual test3 boot/restart PASS. PR214 source merge next; user uploaded153006080-byte production image. Prepare new stopped definition with actual settings/shared mounts, user swap, then read-only production startup observation. Retain old root/definition for rollback. |\n'
assert path.read_bytes()==before
path.write_text(''.join(lines),encoding='utf-8',newline='')
ledger=repo/'docs/spec/mistakes-ledger.md'
with ledger.open('a',encoding='utf-8',newline='') as saved:
    saved.write('\n\n### AUTOSTART production configuration observation (Root,2026-11-24)\n\nA broad RouterOS container detail request also emitted env-current; existing lesson432 already forbids that observation shape. The production kit now uses only named getters, no-detail state census and explicit user-observed S transitions, with no unsupported status getter. User-only env/mount lists are copied by reference without printing values. Actual independent mountinfo and named executable hashes proved the six CLIs remain on the shared home and required system executables match the image. Preserve old root/layers rather than claiming a complete writable-root equality from that bounded measurement. No credentials are read or stored in evidence.\n')
git('add','docs/HANDOFF.md','docs/spec/mistakes-ledger.md','deploy/router/AUTOSTART-PRODUCTION.md')
git('diff','--cached','--check')
git('commit','-m','docs(router): release qualified production AUTOSTART replacement kit')
head=git('rev-parse','HEAD').decode().strip()
changed=git('diff','--name-only',baseline,head).decode().splitlines()
runtime=[p for p in changed if p.endswith(('.py','.sh','.toml','.lock')) and p!='tests/support/autostart_boot_trial.py']
assert not runtime,runtime
delta=json.loads((canonical/'.cache/integration/pregate-reports/mypy-5e156b5b21-482s8sse/source.json').read_bytes())
assert delta['exit']==0 and delta['head']=='5e156b5b21f6b98fc39950d4a942df180385386b' and delta['base']==baseline
evidence={'head':head,'baseline':baseline,'runtime_and_existing_tests_delta':runtime,'qualification':receipts,'independent_source_review':proof['review'],'source_reviewed':proof['reviewed_source'],'full_pregate_observed':{'head':delta['head'],'base':baseline,'exit':0,'affected_B':[],'required_A':[],'marker':'PREGATE GREEN static; observed completed official call before this documentation-only commit','mypy_report':str(canonical/'.cache/integration/pregate-reports/mypy-5e156b5b21-482s8sse')},'trial_outcome':json.loads((area/'trial-outcome.json').read_bytes()),'production':'UPLOADED_USER; PREPARE/SWAP/OBSERVATION_PENDING','production_configuration':{'name':'trader-vps','envlists':'vps','mountlists':'vps','interface':'veth-vps','dns':'8.8.8.8','memory_high_GiB':12,'memory_max_GiB':14,'restart_policy':'always','restart_interval':'30s','start_on_boot':False,'startup':'existing RouterOS startup script by retained trader-vps name','mount_sources':['/nvme1/vps/home','/nvme1/vps/data','/nvme1/vps/sshkeys']}}
with (area/'release-source-proof.json').open('x',encoding='utf-8') as saved:
    json.dump(evidence,saved,indent=2)
body='''The deployed0.1.2 starts SSH but does not restart recorder/history services after container boot. This adds a single reviewed hook to its pinned entrypoint: drop UID/GID before opening trader-owned paths and start both existing services independently. All8 base layers and runtime configuration are preserved.

Validation: runtime source and existing image tests are byte-identical to qualified d5152cc8e2; x86 B1443/A35 and native B1443/A35 passed with four clean unchanged receipts. Final current-main delta pre-gate5e156 passed with empty affected legs. The only new support assertion passed on actual test3 first boot and user stop/start, verifying the exact production-candidate entrypoint and private uid1000 boot log. Independent source review is closed with0 findings.

Production archive is built and byte-verified; user uploaded it. Actual settings/mounts and named executable preservation were measured. The concrete prepare/swap/rollback procedure is deploy/router/AUTOSTART-PRODUCTION.md. Production replacement remains the user-only RouterOS action, followed by read-only startup observations; retain the old definition/root until verified. This source merge does not close Phase5 or assert production adoption.
'''
(area/'pr-body.txt').write_text(body,encoding='utf-8')
git('push','origin','codex/autostart-recorder-20261123')
print(head)
