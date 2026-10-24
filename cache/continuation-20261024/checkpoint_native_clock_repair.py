from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True, encoding='utf-8').strip()

assert git('rev-parse', 'HEAD') == 'cf69848b85034c89425b0bbff17e5f7dc613f98d'
name = 'src/trader/admin/ctl/risk_wiring.py'
assert hashlib.sha256((tree/name).read_bytes()).hexdigest() == 'a4891dd0e55029bf90e6a87742f46c6e1aea03a85ac047d52daad845c672eb6b'
assert not git('diff', '--cached', '--name-only')
assert git('diff', '--name-only').splitlines() == [name]
handoff = tree / 'docs/HANDOFF.md'
before = handoff.read_text(encoding='utf-8')
marker = next(line for line in before.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: corrected-clock refresh repair source checkpoint.
  PR9 cf698 test-only baseline actual1 assertionFAIL/1PASS (no INFRA), raw a251e900;
  fresh unavailable-clock refresh case exposed CLI4 while unavailable-endpoint control stayed4.
  Minimal risk_wiring helper now asks the existing owned native clock service refresh_once
  exactly once only when its view is unavailable; history/depth/account consumers use it.
  No host UTC fallback, clock-age/quota/limits changes or exit normalization. Static scoped
  Ruff/format/strictmypy3 GREEN; four focused native cases NEXT, not yet accepted here.
  Original A70 arm64 gate terminal GREEN:1102 passes/0fails, full1278 source unchanged,
  log e4b5bbd6b026f42ade369247dd8cb114319457e3a787b6ddb78e26047d49d2c8.
  A70 full V1 and thorough three original files remain RUNNING; never restart them blindly.
  Separate lifetime-weight telemetry owner handoff_audit waits the committed shared claim's
  successful sync; only budget.py/test_budget.py, consumer remains kr4_review's existing file.
  Public actual completion/weight, final coherent gates and one final batch review remain OPEN.
'''
assert 'corrected-clock refresh repair source checkpoint.' not in before
summary = '- 2026-10-24: ربطKR12 انتهى واختباراته84 نجحت، والحارس174 وARM1102 نجحت. المتبقي: إغلاق عطل الساعة فيrisk check وقياس وزن طلباته كاملًا، ثم بوابات المصدر النهائي والمراجعة الواحدة والدمج؛ المرحلة4 مفتوحة.\n\n'
summary_marker = '## ملخص للمستخدم (Arabic summary for the user)\n\n'
assert before.count(summary_marker) == 1
after = before.replace(marker, marker + block, 1).replace(summary_marker, summary_marker + summary, 1)
assert handoff.read_text(encoding='utf-8') == before
handoff.write_text(after, encoding='utf-8', newline='\n')
names = [name, 'docs/HANDOFF.md']
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *names], cwd=tree, check=True)
assert set(git('diff', '--cached', '--name-only').splitlines()) == set(names)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'fix: refresh the owned corrected clock at public risk consumers'], cwd=tree, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/phase4-integration'], cwd=tree, check=True)
print(json.dumps({'head': git('rev-parse', 'HEAD'), 'focused_native': 'PENDING', 'phase_acceptance': False}), flush=True)
