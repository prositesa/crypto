"""Measure the real SYSTEM result and market cut; diagnostic source is never for merge."""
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
branch = 'codex/p5-diag-setting-age-20261123'
base = '6c383c937c7d219758e26dc366b321e98d1fe1ef'
label = 'DIAG-P5-SETTING-20261123-B'
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args, cwd=repo):
    return subprocess.run(['git', '-C', str(cwd), *args], check=True, env=env,
                          capture_output=True, text=True, encoding='utf-8').stdout.strip()
assert not working.exists()
git('worktree', 'add', '-b', branch, str(working), base)

def replace(filename, old, new):
    path = working / filename
    text = path.read_text(encoding='utf-8')
    assert text.count(old) == 1, filename
    text = text.replace(old, new, 1)
    ast.parse(text)
    with path.open('w', encoding='utf-8', newline='') as target:
        target.write(text)

replace('src/trader/adapters/paper/market.py',
        '        now = clock.monotonic_ns()\n',
        '''        now = clock.monotonic_ns()
        print("DIAG_SETTING_MARKET_CUT", {
            "symbol": key.symbol, "cut_mono_ns": now,
            "live_mono_ns": self.clock.monotonic_ns(),
            "mark_received_ns": snapshot.mark_received_mono_ns,
            "top_received_ns": snapshot.top_received_mono_ns,
            "contract_received_ns": contract.received_mono_ns,
            "max_age_ns": max_age_ns,
        }, flush=True)
''')
replace('src/trader/adapters/paper/market.py',
        '        verdict = self.view.verdict(key.symbol)\n',
        '''        verdict = self.view.verdict(key.symbol)
        print("DIAG_SETTING_MARKET_GATE", {
            "symbol": key.symbol, "state": verdict.state.value,
            "status": verdict.status.value, "provisional": verdict.provisional,
            "excluded": verdict.excluded, "gate_open": verdict.gate_open,
            "book_judged": verdict.book_judged,
            "as_of_mono_ns": verdict.as_of_mono_ns,
            "reasons": tuple(reason.value for reason in verdict.reasons),
            "inputs": tuple((item.kind.value, item.state.value,
                             tuple(reason.value for reason in item.reasons))
                            for item in verdict.inputs),
        }, flush=True)
''')
replace('src/trader/adapters/paper/venue.py',
        '            except (ValueError, KeyError) as refusal:\n',
        '''            except (ValueError, KeyError) as refusal:
                print("DIAG_SETTING_VENUE_REFUSAL", {
                    "operation": operation, "exception": type(refusal).__name__,
                    "message": str(refusal)[:240],
                }, flush=True)
''')
replace('src/trader/execution/settings_writes.py',
        '        code = _exchange_code(report)\n',
        '''        code = _exchange_code(report)
        print("DIAG_SETTING_SYSTEM_REPORT", {
            "operation": operation.value, "system_status": report.status.value,
            "risk_code": None if report.code is None else report.code.value,
            "native_code": code,
            "outcome": None if report.result is None else report.result.outcome.outcome_class.value,
        }, flush=True)
''')
selector = ('tests/unit/service/test_native_paper_system_journal.py::'
            'test_genuine_leverage_outcome_closes_sqlite_and_restores_same_paired_history[none]')
test_path = working / selector.split('::')[0]
name = selector.split('::')[1].split('[')[0]
nodes = [node for node in ast.parse(test_path.read_text(encoding='utf-8')).body
         if isinstance(node, ast.FunctionDef) and node.name == name]
assert len(nodes) == 1
assert any(isinstance(node, ast.Constant) and node.value == 'none'
           for decorator in nodes[0].decorator_list for node in ast.walk(decorator))
git('add', '--', 'src/trader/adapters/paper/market.py', 'src/trader/adapters/paper/venue.py',
    'src/trader/execution/settings_writes.py', cwd=working)
git('commit', '-m', 'DIAGNOSTIC NEVER MERGE: measure actual setting report and market chronology', cwd=working)
head = git('rev-parse', 'HEAD', cwd=working)
git('push', '-u', 'origin', branch, cwd=working)
frozen = workspace / f'.cache/p5-diag-setting-frozen-{head[:8]}'
git('worktree', 'add', '--detach', str(frozen), head)
evidence = repo / '.cache/integration/p5-closure-20261123'
metadata = {'utc': datetime.now(timezone.utc).isoformat(), 'label': label, 'head': head,
            'parent': base, 'branch': branch, 'working': str(working), 'frozen': str(frozen),
            'selector': selector, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING; no main integration or acceptance',
            'question': 'Distinguish consumer SettingsVerdict from SYSTEM handoff and actual PaperMarket cut/gate failure'}
(evidence / 'setting-diagnostic.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
print(json.dumps(metadata, indent=2), flush=True)
command = [sys.executable, '-I', str(repo / '_wf/claude-85437152/run_with_receipt.py'), str(frozen),
           label, '--diagnostic', 'pytest', '--leg', 'B', '--label', label, '--', selector]
raise SystemExit(subprocess.run(command, cwd=repo, env=env).returncode)
