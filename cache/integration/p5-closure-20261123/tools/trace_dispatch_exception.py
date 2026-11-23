"""Add bounded first-exception tracing without changing dispatch outcome semantics."""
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
path = working / 'src/trader/execution/dispatch.py'
text = path.read_text(encoding='utf-8')
old = '    except Exception:  # noqa: BLE001 - unknown write failure cannot prove zero bytes\n'
assert text.count(old) == 1
new = '''    except Exception as diagnostic_error:  # noqa: BLE001 - unchanged unknown-write classification
        import traceback as diagnostic_traceback
        diagnostic_chain = diagnostic_error
        for diagnostic_index in range(4):
            if diagnostic_chain is None:
                break
            diagnostic_args = diagnostic_chain.args
            print("DIAG_SETTING_DISPATCH_EXCEPTION", {
                "chain": diagnostic_index, "type": type(diagnostic_chain).__name__,
                "message": (diagnostic_args[0][:240] if diagnostic_args
                            and type(diagnostic_args[0]) is str else "non-string args omitted"),
                "frames": tuple((frame.filename, frame.lineno, frame.name)
                                for frame in diagnostic_traceback.extract_tb(diagnostic_chain.__traceback__, limit=18)),
            }, flush=True)
            diagnostic_chain = (diagnostic_chain.__cause__ if diagnostic_chain.__cause__ is not None
                                else diagnostic_chain.__context__)
'''
text = text.replace(old, new, 1)
ast.parse(text)
with path.open('w', encoding='utf-8', newline='') as output:
    output.write(text)
git('add', '--', 'src/trader/execution/dispatch.py', cwd=working)
git('commit', '-m', 'DIAGNOSTIC NEVER MERGE: expose first uncategorized SYSTEM write exception', cwd=working)
head = git('rev-parse', 'HEAD', cwd=working)
git('push', 'origin', 'codex/p5-diag-setting-age-20261123', cwd=working)
frozen = workspace / f'.cache/p5-diag-setting-frozen-{head[:8]}'
git('worktree', 'add', '--detach', str(frozen), head)
label = 'DIAG-P5-SETTING-EXC-20261123-B'
selector = ('tests/unit/service/test_native_paper_system_journal.py::'
            'test_genuine_leverage_outcome_closes_sqlite_and_restores_same_paired_history[none]')
record = {'utc': datetime.now(timezone.utc).isoformat(), 'head': head, 'label': label,
          'frozen': str(frozen), 'selector': selector, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING',
          'prior': 'af8f9acc16fc9018030bf411f1a42e2a0d50740a: SYSTEM RECORDED + INDETERMINATE'}
(repo / '.cache/integration/p5-closure-20261123/setting-exception-diagnostic.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
print(json.dumps(record, indent=2), flush=True)
command = [sys.executable, '-I', str(repo / '_wf/claude-85437152/run_with_receipt.py'),
           str(frozen), label, '--diagnostic', 'pytest', '--leg', 'B', '--label', label,
           '--', '--capture=tee-sys', selector]
raise SystemExit(subprocess.run(command, cwd=repo, env=env).returncode)
