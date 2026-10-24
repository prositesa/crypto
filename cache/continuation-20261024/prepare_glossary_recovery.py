from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
out = root / '.cache/continuation-20261024/gate-closure-180/glossary'
out.mkdir(exist_ok=True)
def original(ref):
    return subprocess.check_output(['git', 'show', ref + ':docs/GLOSSARY.md'], cwd=tree)
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
base_raw = original('0525a5d58')
kr1_raw = original('68bdaa5a7')
damaged = (tree / 'docs/GLOSSARY.md').read_bytes()
assert len(base_raw) == 250139 and len(kr1_raw) == 252008
assert sha(damaged) == sha(original('180f343dbf50cae8c6415616fb59f71cc9b9ab42'))
base = base_raw.decode('utf-8')
kr1 = kr1_raw.decode('utf-8')
candidate = base
ntc_rows = [line for line in kr1.splitlines() if line.startswith('| `NTC.SETTLEMENT_')]
assert len(ntc_rows) == 2
anchor = next(line for line in base.splitlines() if line.startswith('| `NTC.GUARD_BLOCKED`'))
assert base.count(anchor) == 1 and not any(line in base for line in ntc_rows)
candidate = candidate.replace(anchor + '\n', anchor + '\n' + '\n'.join(ntc_rows) + '\n', 1)
start = kr1.index('Kraken plan KR1 (P4 amendment 10) appends five codes')
end = kr1.index('`tool_status`', start)
code_block = kr1[start:end]
assert code_block.count('| `RISK.') == 3
guard_heading = 'Ceiling-guard race codes (Phase 4 plan amendment 8;'
assert candidate.count(guard_heading) == 1
candidate = candidate.replace(guard_heading, code_block + guard_heading, 1)
method_rows = [line for line in kr1.splitlines() if line.startswith('| `risk.inv.settlement.*`') or line.startswith('| `venue.kraken.') and any(token in line for token in ('funding_reserve_h', 'funding_risk_h', 'collar_margin', 'trailing_max'))]
assert len(method_rows) == 5
namespace_anchor = next(line for line in base.splitlines() if line.startswith('| `venue.kraken.ws_ping_s`'))
assert candidate.count(namespace_anchor) == 1
calibration = next(line for line in kr1.splitlines() if line.startswith("KR1's proposed defaults"))
candidate = candidate.replace(namespace_anchor + '\n', namespace_anchor + '\n' + '\n'.join(method_rows) + '\n\n' + calibration + '\n', 1)
# Every original line remains verbatim in its original order: recovery cannot drop
# guard-race definitions, R14 exits, data keys, namespaces or later sections.
cursor = iter(candidate.splitlines())
assert all(any(current == wanted for current in cursor) for wanted in base.splitlines())
assert all(line in candidate.splitlines() for line in ntc_rows + method_rows + [calibration])
assert code_block in candidate
assert candidate.count('### 2.13 Id formats') == 1 and candidate.count('### 2.14 ') == 1
assert candidate.count('### ') >= base.count('### ')
raw = candidate.encode('utf-8')
(out / 'base-0525.md').write_bytes(base_raw)
(out / 'kr1-68bdaa.md').write_bytes(kr1_raw)
(out / 'damaged-180.md').write_bytes(damaged)
(out / 'candidate.md').write_bytes(raw)
record = {'status': 'CACHE_CANDIDATE_COMPLETE_BASE_PLUS_ALL_KR1_ADDITIONS_REVIEW_PENDING',
          'base': {'bytes': len(base_raw), 'sha256': sha(base_raw)},
          'kr1': {'bytes': len(kr1_raw), 'sha256': sha(kr1_raw)},
          'damaged': {'bytes': len(damaged), 'sha256': sha(damaged)},
          'candidate': {'bytes': len(raw), 'sha256': sha(raw), 'lines': len(candidate.splitlines())},
          'proof': {'entire_complete_base_is_verbatim_ordered_line_subsequence': True,
                    'all_new_2NTC_3RISK_5namespace_rows_and_KR1_description_calibration_retained': True,
                    'original_guard_race_and_state_sections_kept': True,
                    'R14_exit_and_all_later_sections_retained': True},
          'tracked_edits': 0, 'tests_run': 0}
(out / 'recovery-proposal.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record), flush=True)
