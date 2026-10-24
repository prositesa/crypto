from pathlib import Path
import hashlib
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
test = root / 'tests/unit/ctl/test_market_scope.py'
assert hashlib.sha256(test.read_bytes()).hexdigest() == '41a24e99d70019b0985ef88087e8469d7238ac913e5f172e870cdb119236889e'
path = root / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: first shared native Linux onffdfe8a44 finished
  48PASS/1FAIL/0skip, all1185pinsunchanged; original rawRED under SHARED-GATE-REPAIRS.
  Only NEW negative /private fixture expectedone rule while native scanner correctly produced
  BOTH SCOPE-STREAM and SCOPE-URL. Corrected only its expectedpair; both must remain ungranted,
  all caseIDs/otherexpectations/scanner/grants unchanged. Scoped1filetoolsPASS; NEXT onlyfailed
  Linuxnode on newpin, reuse48validpasses. R14ARM on0525finishedGREEN925PASS/sourceunchanged,
  not current integrated phaseapproval. All3oldwholegates KR1/MV8/KR5 endedRED with exactly
  sixcausalclusters/13distinctnodeIDs/54legfindings, detailedmatrixcached. Missingconfigrows
  reused byteexact onMV8/KR5 withzero newtest execution. New taskheads KR1bf0451556,
  MV8335dfc5bc, KR5ec8d8b5f7, H1/H2856dc85d0; main remainsUSERmerge. Sourceintegration preflight
  found only one jointlychanged financialfunction (cost_to_open), requiring explicit semantic
  resolution preserving nativeKraken contract and exact whole-order rounding before onefullgate.
'''
assert 'Only NEW negative /private fixture expectedone rule' not in text
path.write_text(text.replace(marker, marker + block, 1), encoding='utf-8', newline='\n')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root, text=True).strip()
assert git('branch', '--show-current') == 'claude/project-status-remaining-dd262f'
assert not git('diff', '--cached', '--name-only')
files = ['docs/HANDOFF.md', 'tests/unit/ctl/test_market_scope.py']
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *files], cwd=root, check=True)
assert set(git('diff', '--cached', '--name-only').splitlines()) == set(files)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--cached', '--check'], cwd=root, check=True)
message = cache / 'private-host-case-message.txt'
message.write_text('test: require both native refusals for a private stream URL\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=root, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'claude/project-status-remaining-dd262f'], cwd=root, check=True)
print('Published', git('rev-parse', 'HEAD'))
