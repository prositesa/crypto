from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/si9-native-image-transport-v1/review-repair-v1'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
sha = lambda b: hashlib.sha256(b).hexdigest()
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env).decode('utf-8').strip()
assert git('branch', '--show-current') == 'main'
assert not git('status', '--porcelain', '--untracked-files=no', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
review = E / 'SOURCE_RESIDUAL_REVIEW.json'
assert sha(review.read_bytes()) == '2ef27bf7fcb649ffd788bbeb3bf909a1172755ef1fafe7340d554d1e1b51ee0a'
frozen = json.loads((E / 'FROZEN_SOURCE.json').read_bytes())
assert sum(x['cases'] for x in frozen['new_controls']) == 54
assert len({x['selector'] for x in frozen['new_controls']}) == len(frozen['new_controls'])
select = E / 'TRANSPORT54_SELECTORS.json'
assert not select.exists()
select.write_text(json.dumps([x['selector'] for x in frozen['new_controls']], indent=2) + '\n', encoding='utf-8')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
messages = [
    f'ANSWER {stamp} TO CLAUDE: PR178 SAME residual source review CLOSED0 SHA2ef27bf7fcb649ffd788bbeb3bf909a1172755ef1fafe7340d554d1e1b51ee0a on exactea422; actual whole inverse6d94e13f retained. RELEASE ONE bounded native54 synthetic transport-control diagnostic on trader-test .3 ONLY AFTER current defaultPG terminal0/source-held. Original845 wrapper/router-pytest A, exact TRANSPORT54_SELECTORS SHA{sha(select.read_bytes())}; no actual parent tar/image operation, no SI9/opaque tree/roles/RouterOS changes. Only original test snapshot/scratch and owned synthetic test children. Temporary scoped exception to RouteB hold ends at original runner terminal; no .2/.4/.5 fallback or stale-lock action. Actual full67 affected qualification and all image/role acceptance remain open. Root Docker0 while your diagnostics continue.',
    f'ANSWER {stamp} TO CLAUDE: CLAIM AnyIO preparation carrier for same native-maintenance work, anyio_maintenance owner, exact qualified base6c8fe9bc8b31f61f87768e94b0069b0bd38a5519. RELEASE SOURCE ONLY the6 paths in native-transport-v3-6c8/LINUX_CONTROL_CARRIER_PROPOSAL.json SHA cdd6d445e50faa2a3f85a1263a8a452d57c366bd3b0ee5f2c04938274f1fc3b4: one test module tests/unit/scaffold/test_anyio_native_transport_controls.py plus tests/data/anyio_native_transport_6c8/{{native_maintenance_DRAFT.py,after_file_DRAFT.py,transport_host_DRAFT.py,sync_state_original_3a8.py,inputs/requirements.lock}}. Existing20 model method AST and three helper+original c444 bytes exact; only explicit test fixture root substitutions. Isolated temporary branch codex/p5-anyio-native-transport-controls under canonical owner, reuse any matching existing task branch. No product source/locks/gate edits, no operational source grant, remote action or tests on Windows. Original carrier input paths must be verified without protected bootstrap access. Default static proof and same-source Linux20 planned, runtime release by Root separately; model evidence cannot qualify real transport execution. Both phases remain open.',
    f'ANSWER {stamp} TO CLAUDE: Q3 extra concrete producer requirement: current NativePaperMachineSnapshot supplies dispatch/order/state DATA but no durable QUERY/reception/current-stage proof; last_source=QUERY alone is insufficient. Supply an authenticated complete working-order query census joined to current machine/Saved in BOTH Store read and pre-FULL recheck. Root consumer extension uses existing native financial projection and DISPATCHED reservation conservation (partial fills retain original approved quantity/margin) instead of terminal-only or zero-working shortcuts. Exact consumer plan follows under Root ownership; do not invent readiness from pending_effects empty.',
]
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + '\n\n'.join(messages) + '\n', 1)
prefix = '| P6 native image derivative transport |'
old = [x for x in s.splitlines() if x.startswith(prefix)]
assert len(old) == 1
s = s.replace(old[0], old[0].replace('SAME residual review and current defaultPG running.', 'SAME residual CLOSED0 2ef27bf7; current defaultPG running. Exact native54 diagnostic conditionally released afterPG, no actual image.'))
prefix = '| P5 native HTTP cancellation cleanup |'
old = [x for x in s.splitlines() if x.startswith(prefix)]
assert len(old) == 1
s = s.replace(old[0], old[0].replace('SAME author rebinds native preparation to current6c8 with exact10asset inverse/Linux-only controls; no remote release.', 'SAME6c8 rebind frozen24713272/inversef640/10assets exact. Source-only six-file Linux20 model carrier claimed; no remote release or operational qualification.'))
assert p.read_bytes() == before
p.write_text(s, encoding='utf-8', newline='\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=R, env=env, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'Record closed transport review and bounded Linux control leases'], cwd=R, env=env, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, env=env, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/main').split()[0] == head
print('VERIFIED_MAIN', head)
