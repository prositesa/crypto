"""Reconcile current main and record the observed boot/restart outcome without changing image code."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

root=Path(__file__).resolve().parents[2]
repo=root/'.cache/autostart-recorder-20261123'
canonical=Path('C:/Users/NSDAA/CRYPTO')
evidence=canonical/'.cache/integration/autostart-recorder-20261123'
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],check=True,env=env,
        capture_output=True,text=True,encoding='utf-8').stdout.strip()
assert git('rev-parse','MERGE_HEAD')=='c96269a3d59cfe13b6db088edf0a5ea86941e176'
text=git('show','c96269a3d59cfe13b6db088edf0a5ea86941e176:docs/HANDOFF.md')+'\n'
lines=[]
for line in text.splitlines(keepends=True):
    if line.startswith('- **AUTOSTART:**'):
        line='- **AUTOSTART:** actual native TEST3 first boot and user-performed stop/start both PASS on5e5ba79902, production-candidate entrypoint6a3bc564e2 verified and boot.log uid/gid1000 mode0600. Exact observed source archives retained canonically. User enabled current test3 start-on-boot and removed stopped old container definition; shared home/data/sshkeys mounts preserved. Production trader-vps remains unchanged. PR214 draft; source release/current-main static delta and production preservation/swap remain.\n'
    elif line.startswith('| AUTOSTART recorder/history |'):
        line='| AUTOSTART recorder/history | Root Codex01a20925 | PR214; native actual image boot1PASS/restart1PASS, unchanged-source d515 x86/native A/B evidence retained. User adopted current test3, enabledboot, removed old definition while preserving sharedmounts. Release/current-main static delta and separate user-only trader-vps production swap OPEN. |\n'
    elif line.startswith('| DATA-QUICK-SOURCE-20261124 |'):
        line='| DATA-QUICK-SOURCE-20261124 | Root Codex01a20925 | Collector source4ff integrated review CLOSED0; coherentLinux44PASS/1fixtureRED, documented2/3-field HTTPpeer repaired089a and two shared-peer controls running. Actualold-source live65s14618msgs/all50 measured; closed-day compaction preserves~1s durability. No qualification/deploy yet. |\n'
    elif line.startswith('| DATA-HISTORY-SOURCE-20261124 |'):
        line='| DATA-HISTORY-SOURCE-20261124 | Root Codex01a20925 | Finalrepair971cd6904e pushed/staticGREEN/runtime57cases UNRUN. Original39PASS retained. ActualDVOL rounded/revised/late data repaired; real417496454-byte Spark ZIP preserved withnormalSHA/CRC asunpartitioned source, neverdatedcoverage. Actualfull50listing/currentreview/nativegates/deploy remain. |\n'
    elif line.startswith('| Shared rules/tools/cache sync |'):
        line=line.replace('live watch self-lock refusal under diagnosis, no bypass.', 'intermittentLOCK_HELD and massdeletionpropagationrefusal preserved; one normal sync succeeded. No bypass or allow-deletions.')
    lines.append(line)
(repo/'docs/HANDOFF.md').write_text(''.join(lines),encoding='utf-8',newline='')
kit=repo/'deploy/router/AUTOSTART-TRIAL.md'
contents=kit.read_text(encoding='utf-8')
header='''Executed2026-11-24: actual native firstboot and user stop/start both passed
through the official test3 runner (5e5ba79902). Boot log is regular uid/gid1000,
mode0600, and the actual entrypoint SHA matches6a3bc564e2. User subsequently
enabled currenttest3 start-on-boot and removed the stopped old definition;
the shared /nvme1/test3/{home,data,sshkeys} mounts were preserved. The commands
below are the executed trial recipe, not a pending request. trader-vps production
replacement is still a separate step. Canonical archives contain the two exact
native observations; this is not whole Phase5 acceptance.

'''
assert not contents.startswith('Executed2026-11-24')
kit.write_text(contents.split('\n',1)[0]+'\n\n'+header+contents.split('\n',1)[1].lstrip(),encoding='utf-8',newline='')
git('add','docs/HANDOFF.md','deploy/router/AUTOSTART-TRIAL.md')
git('diff','--cached','--check')
git('commit','-m','docs(router): record actual AUTOSTART boot and restart passes on current main')
git('push','origin','codex/autostart-recorder-20261123')
head=git('rev-parse','HEAD')
changed=git('diff','--name-only','d5152cc8e253a1315009710d2ed313d1ffc1cb5a',head).splitlines()
runtime_changes=[p for p in changed if p.endswith(('.py','.sh','.toml','.lock')) and p!='tests/support/autostart_boot_trial.py']
assert not runtime_changes,runtime_changes
proof={'head':head,'baseline_qualification':'d5152cc8e253a1315009710d2ed313d1ffc1cb5a',
    'runtime_and_existing_tests_changed_since_qualification':runtime_changes,
    'all_changes':changed,'new_support_test':{'source':'5e5ba79902424b9885f4bdfae2571a20b89731ca',
        'sha256':hashlib.sha256((repo/'tests/support/autostart_boot_trial.py').read_bytes()).hexdigest(),
        'native_first_boot':1,'native_restart':1},
    'production':'UNCHANGED; source release and user-only swap remain',
    'user_test3_actions':{'current_start_on_boot':'yes','old_definition':'REMOVED','shared_mounts':'PRESERVED'}}
(evidence/'trial-outcome.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(head)
