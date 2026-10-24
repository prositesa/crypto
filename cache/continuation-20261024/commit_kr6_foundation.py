from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-kr6-public-foundation'
cache = root / '.cache/continuation-20261024'
receipt = json.loads((cache / 'kr6-foundation/final-verification.json').read_text(encoding='utf-8'))
assert receipt['functional']['distinct_pass'] == 117 and receipt['functional']['fail'] == 0
assert receipt['mutation']['source_restored_byte_exact']
assert all(hashlib.sha256((tree / path).read_bytes()).hexdigest() == sha for path, sha in receipt['files_sha256'].items())
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
assert git('branch', '--show-current') == 'codex/kr6-public-foundation'
assert not git('diff', '--name-only') and not git('diff', '--cached', '--name-only')
assert set(git('ls-files', '--others', '--exclude-standard').splitlines()) == set(receipt['files_sha256'])
path = tree / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: KR6 offline foundation source FROZEN for review.
  Added only outcomes.py/budget.py and new nativefixture tests:117distinct WindowsPASS by
  causalunion (initial117, affected82 replacesaffectedresults,35unaffectedbudget reused).
  ScopedRuff/format/strictmypy5PASS. K6-5 removes429stop: baselineGREEN->actual1FAIL(DIDNOTRAISE)
  ->byteexactrestored1PASS; rechecks not newcases.5fixtures12309bytes exactcopies, originaltrim
  labels retained. No URLgrant, network, signing/write/privatecall, runtime/configadoption.
  Productionmodulepins outcomes23493b38f18cab035d0812fdb8c855c8ccc325515acb26582b8f6b4b43bf9e1e,
  budgetc8842fb8fa9e1a85dbfcd49ea1c08a472d2b9262096ca1fad6cb4926da3642ce.
  Sourceandunitbehavior reviewed, independentfinalreceipt completing XML/fixtureaudit; Windows
  runner usesfreshprocess+explicitWT paths/causalmutant proof, not fabricated module.__file__logs.
  NEXT ordinarymerge published correctedintegration180/61 (avoids inheritedstaledeterminism),
  preservebothHANDOFFupdates; require finalreview then nativeLinuxONLYnew117, draftPR into main.
  FullKR6clients/parsers/prerequisitegates/ARM/runtimeandpublic_rpsregistry remainPENDING;
  this is an offlinepreparatoryslice, no task/phaseacceptanceclaim or mainmerge.
'''
assert 'KR6 offline foundation source FROZEN for review' not in text
path.write_text(text.replace(marker, marker + block, 1), encoding='utf-8', newline='\n')
message = cache / 'kr6-foundation-message.txt'
message.write_text('feat: add offline Kraken public error and request budget foundation\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *receipt['files_sha256'], 'docs/HANDOFF.md'], cwd=tree, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--cached'], cwd=tree, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
head = git('rev-parse', 'HEAD')
for name, expected in receipt['files_sha256'].items():
    data = subprocess.check_output(['git', 'show', head + ':' + name], cwd=tree)
    assert hashlib.sha256(data).hexdigest() == expected, name
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/kr6-public-foundation'], cwd=tree, check=True)
(cache / 'kr6-foundation/source-commit.json').write_text(json.dumps({'head': head, 'git_blobs_byte_exact': True, 'files_sha256': receipt['files_sha256']}, indent=2) + '\n', encoding='utf-8')
print('SOURCE', head)
