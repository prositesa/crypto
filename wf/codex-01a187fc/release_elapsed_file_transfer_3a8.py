from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess
from types import ModuleType

R = Path('C:/Users/NSDAA/CRYPTO')
U = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1'
D = U / 'sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1/elapsed-source3a8-v1'
Q = U / 'sync-deploy-mutex-lifecycle-v1/elapsed-wait-proposal-v1'
def io(p):
    assert p.is_absolute() and p.is_relative_to(R)
    return Path('\\\\?\\' + str(p))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain=v1', '-uno').strip()
for name, digest, outcomes in [
    ('PRE-P6-LOCK3A8-A/ROOT_ACTUAL_RESULT.json', '3864d43d1cf188af6c175508b42cc388451958ed13c5c2ffd2f280f0f5cae085', {'passed': 1914}),
    ('DIAG-P6-LOCK3A8-ARM-A/ROOT_ACTUAL_RESULT.json', 'f2beed5ba4a133d23e6029728ea61636a0aa5a8a061e2ff46a192e4433303488', {'passed': 20}),
]:
    raw = io(Q / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    result = json.loads(raw)
    assert result['exit'] == 0 and result['outcomes'] == outcomes
src = io(D / 'same_hold_elapsed_original_api_DRAFT.py')
raw = src.read_bytes()
sha = hashlib.sha256(raw).hexdigest()
assert sha == '9db271ab1308e796853a03c16f3a9c627ab7b021a455ef41eaf38babd5c4ef92'
module = ModuleType('_root_elapsed_data_rebind_preflight')
module.__file__ = str(D / src.name)
# Adapter import is definition/DATA only: no original CLI import or operation.
exec(compile(ast.parse(raw), module.__file__, 'exec'), module.__dict__)
module._pinned_inputs()
wait_s = 7200.0
ack = {
    'format': module.ACK_FORMAT, 'scope': module.SCOPE,
    'adapter_sha256': sha, 'cli_head': module.CLI_HEAD, 'cli_sha256': module.PINS[module.CLI],
    'candidate_sha256': module.PINS[R / module.SELECTED],
    'default_manifest_sha256': module.PINS[R / '.cache/sync-router/manifest.json'],
    'noop_sha256': module.PINS[U / 'pre_transfer_readonly_DRAFT.py'],
    'bootstrap_receipt_sha256': module.PINS[U / 'ROOT_ACTUAL_DIRECTORY_BOOTSTRAP.json'],
    'original_directory_ids': module.ORIGINAL_IDS, 'target': 'trader@172.31.0.3:22',
    'single_attempt': True, 'lock_wait_s': wait_s,
}
module._validate_ack(ack, sha, wait_s)
out = io(D / 'ROOT_ELAPSED_FILE_TRANSFER_ACK.json')
assert not out.exists()
out.write_text(json.dumps(ack, indent=2) + '\n', encoding='utf-8')
ack_sha = hashlib.sha256(out.read_bytes()).hexdigest()
release = {
    'status': 'ONE_ROOT_RELEASED_ORIGINAL_API_TWO_FILE_ATTEMPT',
    'created_utc': datetime.now(timezone.utc).isoformat(), 'adapter_sha256': sha,
    'ack_sha256': ack_sha, 'source_head': module.CLI_HEAD,
    'scope': 'Only two previously declared public fixtures to test container',
    'elapsed_poll_budget_s': wait_s, 'bound': 'Polling budget plus one final5s liveness probe and localIO/scheduling; not a hard deadline or FIFO',
    'prior_three_attempts': 'Consumed LockBusyError before acquisition/copy; no retries of unchanged source/ACK',
    'changed_input': '3a8 actual elapsed budget repair, qualified full affected1914 and native20; source reviewf198 and adapter DATAinverse70a6',
    'quiet_window': 'Root reserves ordinary.3 through operation terminal, no parallel native tests/SSH/copy/roles',
    'after_success': 'Mandatory original3-directory-ID and two-file/sidecar post join; metadata-only tar, boundedRSC hash',
    'no_roles_rsc_start': True,
}
io(D / 'ROOT_ELAPSED_FILE_TRANSFER_RELEASE.json').write_text(json.dumps(release, indent=2) + '\n', encoding='utf-8')
p = R / 'docs/HANDOFF.md'
before = p.read_text(encoding='utf-8')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} ROOT CURRENT P6 QUALIFIED FILE RELEASE: Actual3a8 full4affectedformalA1914PASS/394.6s/CLEAN/3864d43d plusfirstnew20nativePASS/3.5s/CLEAN/removed/f2beed5b; actualsource2487publicbeforeafterheld. RootIRf198 CLOSED0_SOURCE, originaladapterreview302/a5 reused afterWHOLEtext+AST inverse DATArebind9db271ab/70a6987e. NEWsingleACK{ack_sha} atU/sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1/elapsed-source3a8-v1/ROOT_ELAPSED_FILE_TRANSFER_ACK.json: elapsedpollbudget7200s +onefinal5sprobe/localIO, noharddeadline/FIFO/override. Root reservesordinary.3NOW untilthisONEoperationterminal; no othernative/SSH/roles. Originalsamehold→ninepins→freshoriginal3IDs+6absence→ONEoriginalselected2-filedeploy, defaultmanifest/tests/after/rollbackheld. No copy claimedbeforeactualresult, and postoriginal-IDjoin mandatorybeforeacceptance. Previousthreeattemptsconsumed/zeroeffects; thisisnewqualifiedsource/newACK, no automaticretry. No RouterOS/RSC/RootRole/start/phaseacceptance. P5amendedsource/review/statics continue; currenthumanAnyIOmaintenanceanswerpending.'
text = before.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + entry + '\n\n', 1)
rows = [line for line in text.splitlines() if line.startswith('| P6 sync/deploy mutex lifecycle |')]
assert len(rows) == 1
text = text.replace(rows[0], f'| P6 sync/deploy mutex lifecycle | Root one actual operation / win-naji | Current3a8/sourceIRf198/defaultPG0/fullaffected1914PASS3864/native20PASSf2be/CLEAN. Adapter9db inverse70a6 held; NEWsingleACK{ack_sha[:12]} released with7200s elapsedpollbudget+final5sprobe/localIO. .3exclusive; originalheldlock thenfreshoriginalIDs andONEoriginal2-filedeploy, postjoinmandatory. No operation success claimed untilterminal; no override/FIFO/RootRole/RSC/start/full6. |', 1)
assert p.read_text(encoding='utf-8') == before
p.write_text(text, encoding='utf-8')
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: release one qualified elapsed-wait phase6 fixture transfer')
git('push', 'origin', 'main')
print(json.dumps({'head': git('rev-parse', 'HEAD').strip(), 'ack_sha256': ack_sha, 'adapter_sha256': sha}))
