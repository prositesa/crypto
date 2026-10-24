from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True, encoding='utf-8').strip()

assert git('rev-parse', 'HEAD') == '38336b070a79f6cd73c46846ede63247ce781ac9'
pins = {
    'src/trader/adapters/binance/budget.py': 'fa6773b0d5305a6834f6ec080871bcb4fffac68e4983ccd4fc8f9c369478c864',
    'tests/unit/binance_read/test_budget.py': 'b68bf5d8c6e0de4cdbb39552f8d8f6aca15c80ccb2050e2d8c77847c6d330a6b',
}
assert not git('diff', '--cached', '--name-only')
for name, digest in pins.items():
    assert hashlib.sha256((tree/name).read_bytes()).hexdigest() == digest
handoff = tree / 'docs/HANDOFF.md'
before = handoff.read_text(encoding='utf-8')
marker = next(line for line in before.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 ROOT + handoff_audit / win-naji: native lifetime-weight source checkpoint.
  Claimed two files after successful sync51677 at canonical7bd17d76 (state1255up/0conflicts).
  WeightBudget adds readonly lifetime_charged_weight: native admitted weights minus once-only
  proved-never-sent refunds, including expired tickets; foreign/rebuilt/altered receipts do not
  adjust this telemetry. Window/IP headers do not erase it. No quota/expiry/response changes;
  frozen _Charge/BudgetSnapshot and original32 test functions exact by reversible AST proof.
  Ticket keeps four positional arguments, __match_args__, repr/equality/hash; private receipt
  is keyword-only. Scoped Ruff/format2 GREEN; strictmypy2 GREEN with exact AST-only style reuse.
  NEXT native16 cases in final/native-selection.json (new8+directly affected8), no oldH4 replay.
  R12 metric consumer remains kr4_review's ownership: capture after hub AND resources stop,
  because async teardown can admit requests. Do not call a pre-stop rolling snapshot cumulative.
  Clock focused383 checkpoint yielded3PASS/1assertionFAIL; new offset clock fixture was unsupported
  by native runtime identity checks. Keep raw0f0c3de9; correcting only that fixture to real owned
  repository invalidation with unchanged supported SystemClock, no age/clock identity relaxation.
  Source-only H4 old991 applicability sealed241e17e1; final-source root rebind still pending.
  A70 ARM1102 GREEN reused; V1/thorough still running. Phase4/public/gates/finalreview OPEN.
'''
assert 'native lifetime-weight source checkpoint.' not in before
assert handoff.read_text(encoding='utf-8') == before
handoff.write_text(before.replace(marker, marker + block, 1), encoding='utf-8', newline='\n')
names = [*pins, 'docs/HANDOFF.md']
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *names], cwd=tree, check=True)
assert set(git('diff', '--cached', '--name-only').splitlines()) == set(names)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'feat: expose native cumulative request weight without changing quota policy'], cwd=tree, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/phase4-integration'], cwd=tree, check=True)
print(json.dumps({'head': git('rev-parse', 'HEAD'), 'native16': 'PENDING', 'phase_acceptance': False}), flush=True)
