from pathlib import Path
import hashlib
import json
import re
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-kr6-public-foundation'
cache = root / '.cache/continuation-20261024'
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
assert git('branch', '--show-current') == 'codex/kr6-public-foundation'
assert git('rev-parse', 'MERGE_HEAD') == '61e0779420724c05fb7285732558bba768c7e846'
assert git('diff', '--name-only', '--diff-filter=U') == 'docs/HANDOFF.md'
receipt = json.loads((cache / 'kr6-foundation/final-verification.json').read_text(encoding='utf-8'))
assert all(hashlib.sha256((tree / name).read_bytes()).hexdigest() == sha for name, sha in receipt['files_sha256'].items())
path = tree / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
pattern = r'^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n'
blocks = re.findall(pattern, text, re.M | re.S)
assert len(blocks) == 2
assert 'KR6 Git-byte preservation' in blocks[0][0] and 'count pin repair180' in blocks[0][1]
assert blocks[1][0].startswith('| KR6 public-read foundation,')
assert blocks[1][1].startswith('| Coherent phase4/venue integration review |')
def resolve(match):
    left, right = match[1], match[2]
    if left.startswith('| KR6 public-read foundation,'):
        keep = next(line for line in left.splitlines() if line.startswith('| KR6 public-read foundation,'))
        return keep + '\n' + right
    return left.rstrip() + '\n\n' + right
text = re.sub(pattern, resolve, text, flags=re.M | re.S)
assert not any(marker in text for marker in ('<<<<<<< ', '\n=======\n', '>>>>>>> '))
marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: KR6 ordinarymerge61e077942 completed in its ownbranch,
  importing reviewed determinism180pinfix instead of inheriting stale1fhashes. BothHANDOFF
  histories/claims retained; all11KR6source/test/fixturepins unchanged.5nativefixtureGitblobs
  now byteexact to originalCRLF, five local-text exceptions only, code/tests not rerun formetadata.
  IndependentKR6semantic117union review CLOSED; preservationchecks pass with metadatareceipt
  completing. NEXT nativeLinuxONLYnew117 then draftPR; allfullKR6/runtime/configdeps stillopen.
  Integrated180ARM nowGREEN926PASS/0fail/skip,1255pinsunchanged; correctedsourcefullgate76400
  nowRUNNING underP4-INTEGRATED-COUNT (neverduplicate). OldR14native64PASS, statisticsaudited
  offline before any10000eachclaim; originalparserresult retained, no repeated36campaign.
'''
text = text.replace(marker, marker + block, 1)
path.write_text(text, encoding='utf-8', newline='\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=tree, check=True)
assert not git('diff', '--name-only', '--diff-filter=U')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--cached'], cwd=tree, check=True)
message = cache / 'kr6-integration-merge-message.txt'
message.write_text('merge: carry reviewed count pins into Kraken foundation\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
head = git('rev-parse', 'HEAD')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/kr6-public-foundation'], cwd=tree, check=True)
(cache / 'kr6-foundation/merge-checkpoint.json').write_text(json.dumps({'head': head, 'merged': '61e0779420724c05fb7285732558bba768c7e846', 'kr6_source_pins_unchanged': True, 'main_merged': False}, indent=2) + '\n', encoding='utf-8')
print('MERGED', head)
