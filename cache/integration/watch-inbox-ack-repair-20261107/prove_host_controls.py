"""Real local Git and Windows state locking; no Docker/product/native authority."""
from pathlib import Path
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import hashlib
import importlib.util
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/integration/watch-inbox-ack-repair-20261107'
source = R / '_wf/codex-01a187fc/watch_inbox.py'
source_sha = hashlib.sha256(source.read_bytes()).hexdigest()
work = Q / 'host-control'
work.mkdir(exist_ok=False)
origin, repo, state = work / 'origin.git', work / 'client', work / 'state'

def run(args, cwd=None):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True, encoding='utf-8')

run(['git', 'init', '--bare', '--initial-branch=main', str(origin)])
run(['git', 'clone', str(origin), str(repo)])
run(['git', 'config', 'user.name', 'Inbox host control'], repo)
run(['git', 'config', 'user.email', 'inbox-control@example.invalid'], repo)
handoff = repo / 'docs/HANDOFF.md'
handoff.parent.mkdir()
counter = 0

def publish(lines):
    global counter
    counter += 1
    handoff.write_text('# Synthetic HANDOFF\n' + '\n'.join(lines) + '\n', encoding='utf-8')
    run(['git', 'add', '--', 'docs/HANDOFF.md'], repo)
    run(['git', 'commit', '-m', f'control {counter}'], repo)
    run(['git', 'push', '-u', 'origin', 'main'], repo)

spec = importlib.util.spec_from_file_location('actual_inbox_control', source)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.REPO, module.STATE = str(repo), state
observations = []

def call(args, expected):
    out, err = StringIO(), StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        result = module.main(args)
    observations.append({'args': args, 'exit': result, 'stdout': out.getvalue(), 'stderr': err.getvalue()})
    assert result == expected, observations[-1]

alpha, beta, gamma = 'TO CODEX: alpha', 'TO ROOT: beta', 'FOR CODEX: gamma'
publish([alpha])
call(['--once'], 0)
assert (state / 'inbox_new.txt').read_text(encoding='utf-8').splitlines() == [alpha]
publish([alpha, beta])  # Arrival AFTER the exact read and before its ACK.
call(['--ack'], 0)
assert module.h(alpha) in module._seen()
assert module.h(beta) not in module._seen()
call(['--once'], 0)
assert module._pending() == [beta]
pending = (state / 'inbox_new.txt').read_bytes()
publish([alpha, beta, gamma])
call(['--once'], 0)  # A second poll cannot enlarge the pending ACK set.
assert (state / 'inbox_new.txt').read_bytes() == pending
assert module.h(gamma) not in module._seen()

# Two actual processes exercise the original Windows OS byte-range state lock.
driver = (
    'import importlib.util,sys;from pathlib import Path;'
    's=importlib.util.spec_from_file_location("w",sys.argv[1]);'
    'm=importlib.util.module_from_spec(s);s.loader.exec_module(m);'
    'm.REPO=sys.argv[2];m.STATE=Path(sys.argv[3]);'
    'raise SystemExit(m.main([sys.argv[4]]))'
)
children = [subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', '-c', driver,
            str(source), str(repo), str(state), mode], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            for mode in ('--once', '--ack')]
for child in children:
    out, err = child.communicate(timeout=60)
    assert child.returncode == 0, (child.returncode, out, err)
assert module.h(beta) in module._seen()
assert module.h(gamma) not in module._seen()
call(['--once'], 0)
assert module._pending() == [gamma]
call(['--ack'], 0)
call(['--once'], 1)
call(['--ack'], 0)  # Idempotent; no pending snapshot is not an unread source scan.

changed = alpha + ' changed while already read'
publish([changed, beta, gamma])
call(['--once'], 0)
assert module._pending() == [changed]
seen_before = (state / 'seen.txt').read_bytes()
pending_before = (state / 'inbox_new.txt').read_bytes()
run(['git', 'remote', 'set-url', 'origin', str(work / 'missing-origin.git')], repo)
call(['--once'], 2)  # A real fetch error cannot look like an empty inbox.
assert (state / 'seen.txt').read_bytes() == seen_before
assert (state / 'inbox_new.txt').read_bytes() == pending_before
call(['--ack'], 0)  # ACK does not fetch; the already-read snapshot works offline.
run(['git', 'remote', 'set-url', 'origin', str(origin)], repo)
call(['--once'], 1)
assert module.h(changed) in module._seen()

# A successful fetch followed by an actual missing HANDOFF must also refuse.
handoff.rename(repo / 'docs/OTHER.md')
run(['git', 'add', '-A', '--', 'docs'], repo)
run(['git', 'commit', '-m', 'control missing HANDOFF'], repo)
run(['git', 'push', 'origin', 'main'], repo)
seen_before = (state / 'seen.txt').read_bytes()
call(['--once'], 2)
assert (state / 'seen.txt').read_bytes() == seen_before
assert not (state / 'inbox_new.txt').exists()
assert hashlib.sha256(source.read_bytes()).hexdigest() == source_sha
report = {
    'status': 'HOST_WORKFLOW_CONTROLS_GREEN', 'source_sha256_before_after': source_sha,
    'actual_local_git': True, 'actual_windows_state_lock_two_processes': True,
    'controls': ['post-read arrival not ACKed', 'pending snapshot immutable across newer poll',
                 'concurrent once/ACK never ACKs later message', 'changed existing line remains unread',
                 'fetch failure exit2 preserves seen/pending', 'show failure exit2 preserves state',
                 'ACK works offline on exact read only', 'empty ACK idempotent'],
    'observations': observations,
    'limits': 'Workflow host controls only; no Docker, target native, product or whole-phase acceptance.',
    'preparation': 'An attempted multi-operation apply_patch was refused atomically before source change; preserved old source hash stayed a7cab27a. Parsed separate candidate installed by exact-old-hash checked copy.'
}
(Q / 'HOST_CONTROLS.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: v for k, v in report.items() if k not in ('observations', 'preparation')}, indent=2))
