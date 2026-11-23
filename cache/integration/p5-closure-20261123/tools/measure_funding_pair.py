"""Measure every existing forecast rejection predicate; do not relax any bound."""
import ast
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

repo = Path('C:/Users/NSDAA/CRYPTO')
workspace = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
working = workspace / '.cache/p5-diag-setting-age'
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args, cwd=repo):
    return subprocess.run(['git', '-C', str(cwd), *args], check=True, env=env,
                          capture_output=True, text=True, encoding='utf-8').stdout.strip()
assert not git('status', '--porcelain', cwd=working)
path = working / 'src/trader/sys/service/paper_funding.py'
text = path.read_text(encoding='utf-8')
old = '        raise PaperFundingUnavailableError("PAPER_FUNDING_CURRENT_PAIR_UNAVAILABLE")\n'
assert text.count(old) == 1
new = '''        diagnostic_two_rows = len(rows) == _HISTORY_ROWS
        print("DIAG_SETTING_FUNDING_PAIR", {
            "max_age_ms": max_age_ns / NS_PER_MS,
            "received_age_ms": (point.mono_ns - received) / NS_PER_MS,
            "event_age_ms": (point.utc_ns - mark.event_ms * NS_PER_MS) / NS_PER_MS,
            "two_rows": diagnostic_two_rows,
            "increasing": diagnostic_two_rows and rows[0].funding_time_ms < rows[1].funding_time_ms,
            "regular": all(row.rate_type in (None, "Regular") for row in rows),
            "same_next": history.next_funding_ms == mark.next_funding_ms,
            "period_matches": diagnostic_two_rows and mark.next_funding_ms - rows[1].funding_time_ms
                              == rows[1].funding_time_ms - rows[0].funding_time_ms,
            "event_in_period": diagnostic_two_rows and rows[1].funding_time_ms <= mark.event_ms < mark.next_funding_ms,
            "next_after_now": mark.next_funding_ms * NS_PER_MS > point.utc_ns,
            "received_fresh": 0 <= point.mono_ns - received <= max_age_ns,
            "event_fresh": 0 <= point.utc_ns - mark.event_ms * NS_PER_MS <= max_age_ns,
            "history_order": observation.body_available_mono_ns <= observation.page_accepted_mono_ns <= point.mono_ns,
            "symbol_matches": observation.page.request.symbol == key.symbol,
            "venue_matches": observation.page.request.venue is key.segment,
        }, flush=True)
''' + old
text = text.replace(old, new, 1)
ast.parse(text)
with path.open('w', encoding='utf-8', newline='') as output:
    output.write(text)
git('add', '--', 'src/trader/sys/service/paper_funding.py', cwd=working)
git('commit', '-m', 'DIAGNOSTIC NEVER MERGE: measure actual native funding-pair refusal predicates', cwd=working)
head = git('rev-parse', 'HEAD', cwd=working)
git('push', 'origin', 'codex/p5-diag-setting-age-20261123', cwd=working)
frozen = workspace / f'.cache/p5-diag-setting-frozen-{head[:8]}'
git('worktree', 'add', '--detach', str(frozen), head)
label = 'DIAG-P5-FUNDINGPAIR-20261123-B'
selector = ('tests/unit/service/test_native_paper_system_journal.py::'
            'test_genuine_leverage_outcome_closes_sqlite_and_restores_same_paired_history[none]')
metadata = {'utc': datetime.now(timezone.utc).isoformat(), 'head': head, 'label': label,
            'frozen': str(frozen), 'selector': selector, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING'}
(repo / '.cache/integration/p5-closure-20261123/funding-pair-diagnostic.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
print(json.dumps(metadata, indent=2), flush=True)
command = [sys.executable, '-I', str(repo / '_wf/claude-85437152/run_with_receipt.py'), str(frozen), label,
           '--diagnostic', 'pytest', '--leg', 'B', '--label', label, '--', '--capture=tee-sys', selector]
raise SystemExit(subprocess.run(command, cwd=repo, env=env).returncode)
