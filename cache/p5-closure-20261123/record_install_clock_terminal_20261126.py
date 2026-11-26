from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = CANON / '.cache/integration/p5-continuity-20261124'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('terminal_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('terminal_commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
head = g.git(ROOT, 'rev-parse', 'HEAD')
assert head == '72643a53df75c43d431d9a76a023881a1e3c5bd6'
assert not g.git(ROOT, 'status', '--porcelain')
label = 'DIAG-P5-INSTALL-CLOCK-24C1BA-NB'
receipt = json.loads((CANON / '.cache/integration/receipts' / (label + '.json')).read_text(encoding='utf-8'))
assert receipt['state'] == 'TERMINAL' and receipt['exit'] == 1
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['before']['head'] == '24c1ba5d51fea71349842114383f8ec024ea2d5c'
archive = CANON / '.cache/integration/run-logs' / (label + '.zip')
archive_sha = hashlib.sha256(archive.read_bytes()).hexdigest()
assert archive_sha == '26dba4161992c29763959c9eee9f4be3f30428a8284b394c75c6ac36e6fd01f5'
assert not Path(receipt['worktree']).exists()
canaries = json.loads((AREA / 'install-once-clock-recovery-20261126/actual/canary-failures.json').read_text(encoding='utf-8'))
fact, = canaries
assert all(row['advanced'] and row['phase'] == 'LIVE' for row in fact['links'])
assert all(row['state'] == 'FRESH' and row['status'] == 'PASS' for row in fact['symbol']['inputs'])
assert not fact['symbol']['gate_open'] and fact['symbol']['own_state'] == 'FRESH'
summary = ('Root Codex01a20925/win-naji continues ONLY Phase5 / PR216 / claude/p5-path-merge. '
    'Current code24c1ba: original native2 TERMINAL FAILED2 / CLEAN / archive26dba416 / owned frozen removed. '
    'Real clock recovery now yields all six symbol inputs PASS/FRESH and both canaries LIVE/advanced; '
    'symbol own/state FRESH but gate closed with NTC.STALE_MARKET_DATA; global operand unobserved because original predicate short-circuited. '
    'Protection still owes verified cover-or-flat; first Guard exception UNKNOWN in this plain run, so venue reuse has no proved cure. '
    'Same author resumes source-proven global/hysteresis fixture repair and minimal original Guard fault retention; no guessed deadline increase or new profiler. '
    'No Root runtime job active. PG31f629 GREEN12B/A0 is static only. '
    'Retain H2 actual200 A1 PASSaa043, affected B7 84PASSab180, service8 PASS7e261; no unchanged replay. '
    'P6 independently adopted H3 caller source; bounded delivery/current producer binding still due, Root shared scripts byteheld. '
    'All18 exits, whole native/x86 train, remaining mutations, final integrated review, verified merge, release and official deployment OPEN. '
    'No LIVE or RouterOS act authorized by this result.')
path = ROOT / 'docs/HANDOFF.md'
before = path.read_bytes()
lines = before.decode('utf-8').splitlines(keepends=True)
prefix = '- **Current P5 source:**'
index, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
lines[index] = prefix + ' ' + summary + '\n'
prefix = '| P5-FILL-PROTECTION-20261124 |'
index, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
lines[index] = prefix + ' Root Codex01a20925 / win-naji | Current24c1ba original native2 FAILED2/CLEAN/26dba416, ownedcleanup. Clock recovered/all6inputsFRESH but global gateclosed; protection firstGuardfaultUNKNOWN. Sameauthor boundedrepair active; no Root runtime. H2A200/B84/service8 GREEN retained. Fullphase OPEN. |\n'
assert path.read_bytes() == before
path.write_bytes(''.join(lines).encode('utf-8'))
path = ROOT / 'docs/evidence/phase-5/report.md'
before = path.read_bytes()
lines = before.decode('utf-8').splitlines(keepends=True)
index, = [i for i, line in enumerate(lines) if line.startswith('Current checkpoint (')]
lines[index] = 'Current checkpoint (2026-11-26): ' + summary + '\n'
assert path.read_bytes() == before
path.write_bytes(''.join(lines).encode('utf-8'))
c.pipeline(ROOT, 'docs: record actual remaining native failures after clock recovery',
    ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=head)
new_head = g.git(ROOT, 'rev-parse', 'HEAD')
path = AREA / 'current-v7.json'
before = path.read_bytes()
state = json.loads(before)
state['p5_install_clock_checks']['native'].update(state='TERMINAL_FAILED2_CLEAN_OWNED_CLEANUP', exit=1,
    failed=2, runner_seconds=167.6, archive_sha256=archive_sha, owned_frozen_removed=True,
    first_guard_fault='UNKNOWN', symbol_inputs='ALL_SIX_PASS_FRESH', symbol_gate_open=False,
    **{'global':'UNKNOWN_SHORT_CIRCUITED_OR_UNREACHED'})
state['p5_install_clock_recovery_union']['runtime'] = 'TERMINAL_FAILED2_NOT_CURED'
state.update(p5_root_head=new_head, p5_live_runtime_jobs=0, phase_acceptance=False,
    updated_utc=datetime.now(timezone.utc).isoformat(),
    p5_current_block='Original protection cover/flat debt and closed global gate after real clock recovery; full18 exits remain OPEN',
    next='Same author bounded source-proven fixture repair and original Guard fault retention; receive adopted H3 source, then changed failed cases before one final train')
state['p5_current_diagnostics']['all_terminal'] = True
state['p5_latest_quota'] = {'used_percent':68, 'ordinary_usage_allowed':True}
assert path.read_bytes() == before
path.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md')
before = memory.read_bytes()
lines = before.decode('utf-8').splitlines(keepends=True)
prefix = '- P5-PAPER-LOCAL-OPERATING-VERIFIED-20261125:'
index, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
lines[index] = prefix + ' ' + summary + ' Latest result docs ' + new_head + '.\n'
assert memory.read_bytes() == before
memory.write_bytes(''.join(lines).encode('utf-8'))
print(json.dumps({'head':new_head,'native_failed':2,'runtime_jobs':0,'archive':archive_sha,'phase_acceptance':False}))
