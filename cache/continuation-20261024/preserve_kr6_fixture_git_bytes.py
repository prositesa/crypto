from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-kr6-public-foundation'
cache = root / '.cache/continuation-20261024/kr6-foundation'
receipt = json.loads((cache / 'final-verification.json').read_text(encoding='utf-8'))
paths = [name for name in receipt['files_sha256'] if name.endswith('.json')]
assert len(paths) == 5
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree)
assert git('branch', '--show-current').decode().strip() == 'codex/kr6-public-foundation'
assert git('rev-parse', '--short=9', 'HEAD').decode().strip() == '82d08ec3e'
assert not git('diff', '--cached', '--name-only').strip()
assert all(hashlib.sha256((tree / path).read_bytes()).hexdigest() == receipt['files_sha256'][path] for path in paths)
attrs = 'tests/unit/adapters/kraken/data/.gitattributes'
git('add', '--', attrs)
git('add', '--renormalize', '--', *paths)
proof = {}
for path in paths:
    actual = hashlib.sha256(git('show', ':' + path)).hexdigest()
    assert actual == receipt['files_sha256'][path], path
    proof[path] = {'git_index_sha256': actual, 'working_sha256': hashlib.sha256((tree / path).read_bytes()).hexdigest()}
handoff = tree / 'docs/HANDOFF.md'
text = handoff.read_text(encoding='utf-8')
marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: KR6 Git-byte preservation guard caught5fixture CRLF->LF
  normalization in firstLOCAL sourcecommit82d08 BEFORE push/native. Originalcache and working
  bytes remained intact; no data loss or behavioralfailure. Added ONLY five named -text rules
  in tests/unit/adapters/kraken/data/.gitattributes and restaged originalbytes; GitindexSHA now
  matches everyoriginalfixture. New ordinaryfixcommit preserves history, noamend/reset/forcepush.
  Newsource/testcode unchanged:117Windows proof/mutationreview reused, no repeatedpytest.
  Independentsemanticsreview CLOSED; finalcommittedbytepreservationreview/native117 areNEXT.
'''
assert 'KR6 Git-byte preservation guard caught5fixture' not in text
handoff.write_text(text.replace(marker, marker + block, 1), encoding='utf-8', newline='\n')
git('add', '--', 'docs/HANDOFF.md')
message = cache / 'fixture-byte-message.txt'
message.write_text('test: preserve original Kraken captured fixture bytes through Git\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
for path in paths:
    assert hashlib.sha256(git('show', head + ':' + path)).hexdigest() == receipt['files_sha256'][path]
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/kr6-public-foundation'], cwd=tree, check=True)
(cache / 'git-byte-preservation.json').write_text(json.dumps({'head': head, 'status': 'COMMITTED_GIT_BLOBS_MATCH_ORIGINAL_BYTES', 'fixtures': proof, 'attributes_file': attrs, 'production_and_test_code_changed': False, 'test_reexecuted': False}, indent=2) + '\n', encoding='utf-8')
print('FIXTURES_PRESERVED', head)
