import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
frozen = json.loads((root / '.cache/continuation-20261024/r12-check/final-source-manifest.json').read_text(encoding='utf-8'))
assert frozen['source_frozen']
for row in frozen['files']:
    assert hashlib.sha256((root / row['path']).read_bytes()).hexdigest() == row['sha256'], row['path']
path = root / 'docs/HANDOFF.md'
before = path.read_bytes()
start = before.index(b'## Now (')
point = before.index(b'\n\n', start) + 2
entry = '''- 2026-10-24, Codex 01a16a93 / win-naji: R12-2/3 implementation FROZEN for focused
  Linux validation, not full phase acceptance. The native public graph computes PAPER and
  SIMULATION approvals; actual4-position book/collector and production missing-data refusal
  were exercised. Native fixtures now use real feed sequencing,100levels/side, original min
  levels/tick/quality gates, complete closed-bar coverage and explicitly measured offline last
  trade/funding/volume. No donor verdict, invented production value or gate/default relaxation.
  Windows20 distinct offline-preview cases plus native command cases PASS; Ruff/format/mypy
 8owned Python files PASS. Root's new architecture file static checks PASS, positive cold probe
  uses the same calibrated10s scenario readiness window. Exact12file pins in
  continuation-20261024/r12-check/final-source-manifest.json. Canonical source commit + immutable
  archive + focused Linux (native CLI, preview seam, architecture/coldload) are NEXT.
  Production rolling24h volume, last trade and independent funding pair remain UNKNOWN;
  explicit public input gaps are reported, not accepted as production availability. Initial
  failed calibration and weight154 retained; successful SIMULATION observed weight178 (not
  claimed <40). R11 historical RED still open pending coherent integrated full gate.
  KR1 fixes336f8432f independently reviewed, full gate NOW RUNNING PID46756/exec69186,
  1180file archive gate-336f8432f,3slots; independent20-mutant second campaign separate.
  MV8 gate PID24844/exec30726 also running3slots; don't launch duplicate broad checks.

'''
assert 'R12-2/3 implementation FROZEN for focused' not in before.decode('utf-8')
assert path.read_bytes() == before
path.write_bytes(before[:point] + entry.encode('utf-8') + before[point:])
print('Verified all12 frozen R12 files; current HANDOFF updated.')
