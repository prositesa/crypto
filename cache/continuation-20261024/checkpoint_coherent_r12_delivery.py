from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True, encoding='utf-8').strip()

assert git('rev-parse', 'HEAD') == '7afc7a91c50e1ea627daf45d49299a7524544617'
pins = {
    'src/trader/admin/ctl/risk_wiring.py': '8cd551c7ea01444f8a28a413f37f68ca384dc64b56ad6cef7df06aeedcf2c80b',
    'tests/unit/ctl/test_risk_command.py': '43662bd04a4923277e8932feca6dcfc75e3191059fc30df42ce31d0b7b137fb6',
    'tests/unit/ctl/risk_support.py': '7e9edbee1a446f95c12c9713229dbf2473ed5e9ca61133ea627d44853a4afd8f',
}
assert not git('diff', '--cached', '--name-only')
assert set(git('diff', '--name-only').splitlines()) == set(pins)
for name, digest in pins.items():
    assert hashlib.sha256((tree/name).read_bytes()).hexdigest() == digest
handoff = tree / 'docs/HANDOFF.md'
before = handoff.read_text(encoding='utf-8')
marker = next(line for line in before.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 ROOT + kr4_review / win-naji: coherent R12 clock/lifetime delivery candidate.
  R12 successful result now samples native lifetime_charged_weight AFTER both hub.stop and the
  resource async-with have completed; preview retains its real verdict, no injected/fake metric.
  Failed required clock/other errors still propagate to nativeCLI4. Native meter sourcefa677
  stays exact, quota/admission policy unchanged. Source8cd551c7, test43662bd0/support7e9edbee.
  New clock fixture uses native owned repository.invalidate() and the exact supported SystemClock;
  real service.refresh_once must recover before a real computed preview, or unavailable endpoint
  stays4. It does not prove literal elapsed expiry or explain the original A70 clockNone cause.
  Historical unsupported custom-clock trial0f0c3de9 remains3PASS/1RED, no false product failure.
  Scoped Ruff/format/mypy3 GREEN. NEXT ONLY corrected clock2 native cases on this committed tree.
  Separate meter16 running from immutable7afc snapshot/P4-R12-LIFETIME; do not restart it.
  Current40-property thorough and A70fullV1 still running; ARM1102 GREEN retained source-bound.
  Root cache-only lifetime public runner preserves original runner/results and requires sealed
  real native meter/clock receipts before one actual public command. No new network run yet.
  Final same-tree gate pair, source rebind, final batch, report and formal phase close remain OPEN.
'''
assert 'coherent R12 clock/lifetime delivery candidate.' not in before
assert handoff.read_text(encoding='utf-8') == before
handoff.write_text(before.replace(marker, marker + block, 1), encoding='utf-8', newline='\n')
names = [*pins, 'docs/HANDOFF.md']
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *names], cwd=tree, check=True)
assert set(git('diff', '--cached', '--name-only').splitlines()) == set(names)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'fix: report complete native check weight after resource teardown'], cwd=tree, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/phase4-integration'], cwd=tree, check=True)
print(json.dumps({'head': git('rev-parse', 'HEAD'), 'clock_native2': 'PENDING', 'meter_native16': 'RUNNING_7afc', 'phase_acceptance': False}), flush=True)
