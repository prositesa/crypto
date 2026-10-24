from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
cache = root / '.cache/continuation-20261024'
out = cache / 'h4-execution/packs/r9-reviewed'
peer_raw = (out / '041-test-source-review.json').read_bytes()
assert hashlib.sha256(peer_raw).hexdigest() == 'd7d6f6ceddc87b18b9c6606f3a62bbf23a7b0d7d08d74012dc7da3895cbb2a05'
name = 'tests/unit/risk/test_engine_boundaries.py'
original = (cache / 'linux-archives/P4-RESIDUAL-CLOSURE/source' / name).read_bytes()
raw = (tree / name).read_bytes()
assert raw.startswith(original)
assert hashlib.sha256(raw).hexdigest() in peer_raw.decode('utf-8')
before, after = ast.parse(original), ast.parse(raw)
assert len(after.body) == len(before.body) + 1
assert all(ast.dump(old) == ast.dump(new) for old, new in zip(before.body, after.body[:-1], strict=True))
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
assert git('branch', '--show-current') == 'codex/phase4-integration'
assert git('rev-parse', 'HEAD') == '51371ac46d5d4b18b328cc36afe7347d6528399e'
assert set(git('diff', '--name-only').splitlines()) == {name}
assert not git('diff', '--cached', '--name-only')
results = []
for command in [[str(root / '.venv/Scripts/ruff.exe'), 'check', name],
                [str(root / '.venv/Scripts/ruff.exe'), 'format', '--check', name],
                [str(root / '.venv/Scripts/mypy.exe'), '--strict', name]]:
    result = subprocess.run(command, cwd=tree, capture_output=True, text=True, encoding='utf-8')
    results.append({'command': command, 'exit': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr})
    assert result.returncode == 0, results[-1]
(out / '041-final-static.json').write_text(json.dumps({'source_sha256': hashlib.sha256(raw).hexdigest(),
    'checks': results, 'original_bytes_prefix': True, 'original_ASTs_unchanged': len(before.body),
    'initial_format_check': 'would reflow only new maximum=min expression; fixed, then all three final scoped checks PASS',
    'native_pending': True}, indent=2) + '\n', encoding='utf-8')
handoff = tree / 'docs/HANDOFF.md'
text = handoff.read_text(encoding='utf-8')
marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 ROOT / win-naji:041 test-only source checkpoint ready for native.
  Added exactly one3case economic-depth equality test. Entire18664-byte old file is retained
  as an exact prefix,39 original ASTs/imports/helpers/15-case test unchanged. Fixture tightens
  BookTerms age down to existing gate5s; production/defaults/financial limits unchanged.
  Independent source reviewd7d6f6ce CLOSED; final scoped Ruff/format/strictmypy allPASS.
  Original format-only first failure retained in cache final-static receipt; no test run yet.
  NEXT freeze committed source and native3 pristine baseline, exact041 assertion trial and
  byte-exact restoration/native restored3 proof.129 prior actual primary kills remain valid
  within source0431127 scope and unchanged named bodies; do not rerun whole130/76 campaigns.
  R9 raw review1ce0004c accepted129, survivor041 retains0 until fresh proof.071/076 native-domain
  equivalence proof4480e0f5 ready for root review, not arbitrary inconsistent constructor domain.
'''
assert '041 test-only source checkpoint ready for native' not in text
handoff.write_text(text.replace(marker, marker + block, 1), encoding='utf-8', newline='\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', name, 'docs/HANDOFF.md'], cwd=tree, check=True)
assert set(git('diff', '--cached', '--name-only').splitlines()) == {name, 'docs/HANDOFF.md'}
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--cached'], cwd=tree, check=True)
message = out / '041-source-message.txt'
message.write_text('test(risk): expose economic depth freshness at the exact shared boundary\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
head = git('rev-parse', 'HEAD')
assert hashlib.sha256(subprocess.check_output(['git', 'show', head + ':' + name], cwd=tree)).hexdigest() == hashlib.sha256(raw).hexdigest()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/phase4-integration'], cwd=tree, check=True)
record = {'head': head, 'test_sha256': hashlib.sha256(raw).hexdigest(), 'source_review_closed': True,
          'all_original_bytes_ASTs_retained': True, 'native_pending': True}
(out / '041-source-commit.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record), flush=True)
