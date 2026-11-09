from pathlib import Path
import datetime
import hashlib
import json
import re
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/p5-execution-timing'
O = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1'
A = O / 'ordinary-funding-5567-integration'
supplier = '5567bb1274cf55ed434bd1b06a8a67f0718917ea'

def git(*args: str) -> str:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=F).decode('utf-8')

assert git('rev-parse', 'MERGE_HEAD').strip() == supplier
frozen = json.loads((O / 'ROOT_FROZEN_SOURCE.json').read_text(encoding='utf-8'))
for name, digest in frozen['physical_source_sha256'].items():
    assert hashlib.sha256((F / name).read_bytes()).hexdigest() == digest
unmerged = git('ls-files', '-u')
assert set(line.split('\t')[1] for line in unmerged.splitlines()) == {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/dev-error-protection.md', 'docs/spec/mistakes-ledger.md'}
for name in ('AGENTS.md', 'docs/spec/dev-error-protection.md'):
    files = [A / (name.replace('/', '__') + '.stage' + str(stage)) for stage in (2, 1, 3)]
    run = subprocess.run(['git', 'merge-file', '-p', '--union', *map(str, files)], cwd=F, capture_output=True)
    assert run.returncode == 0
    (F / name).write_bytes(run.stdout)
assert 'Before a native execution composition run' in (F / 'AGENTS.md').read_text(encoding='utf-8')
assert 'Transport boundary prevention' in (F / 'docs/spec/dev-error-protection.md').read_text(encoding='utf-8')
ledger = F / 'docs/spec/mistakes-ledger.md'
text = ledger.read_text(encoding='utf-8')
pattern = re.compile(r'^<<<<<<<[^\n]*\n(.*?)^=======\n(.*?)^>>>>>>>[^\n]*(?:\n|$)', re.M | re.S)

def both(match: re.Match[str]) -> str:
    left, right = match.group(1), match.group(2)
    if left.startswith('- Codex/Root: 107 entries') and right.startswith('- Codex/Root: 108 entries'):
        return right.replace('108 entries (10 shared).', '108 entries (10 shared), prior tabulated subtotal; later narrative entries below are additional.', 1)
    return left + right

text, count = pattern.subn(both, text)
assert count == 4 and '<<<<<<<' not in text
for word in ('planned execution timing keys', 'wrong cadence', 'PRIMARY PAPER source findings', 'PAPER funding named concrete'):
    assert word in text
ledger.write_text(text, encoding='utf-8', newline='\n')
canonical = R / 'docs/HANDOFF.md'
current = canonical.read_bytes()
hf = current.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Root actualtiming+5567 ordinarydependencyunion composed in SAMEcodex/p5-execution-timing. Four DOC conflicts ALL11stages preserved ordinary-funding-5567-integration; originalworkingrerere nottrusted, bothsourcepreventionrules andallledgerentries retained; HF refreshed from currentcanonicalbytes+thisbranchpointer, no stale incomingstatus promoted. Actualincoming8 source/test files (4product/4tests), NOT2file-only: source-owned H3transportprovenance +fcb raw1m/historyreuse/handlerfence/currentprice/caller7-origin +d312new5copybaseline +pairedinitial-state automatic3way. Currentconfig5physicalfiles exactf6, financialSource/Store/Risk/Venue/runtime/scalar/guard35/61cadence remainunchanged. SourcecombinedSTATIC/defaultPG/H3/price affectedinputqualification+actualPRIMARY stillUNRUN. Earlier97/7/1329+1 receipts retained separately; confignew16+wholeconfig actualonOWNf6c stillrunning. No READY/fullgate/MAINmerge or phaseacceptance.\n'
hf = hf.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
hf = hf.replace('codex/p5-execution-timing f6c90f3ce | Sourcef6c', 'codex/p5-execution-timing currentordinary5567union | Baseconfigf6c', 1)
assert canonical.read_bytes() == current
(F / 'docs/HANDOFF.md').write_bytes(hf.encode('utf-8'))
all_changed = git('diff', '--name-only', 'HEAD').splitlines()
assert not any(re.search(r'^(<<<<<<<|=======|>>>>>>>)', (F / p).read_text(encoding='utf-8'), re.M) for p in ('AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/dev-error-protection.md', 'docs/spec/mistakes-ledger.md'))
for p in ('src/trader/sys/service/paper_financial_source.py', 'src/trader/store/repos/paper.py', 'src/trader/risk/native_paper.py', 'src/trader/adapters/paper/venue.py', 'src/trader/sys/service/paper_runtime.py'):
    original = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'show', 'f6c90f3ce:' + p], cwd=F)
    actual = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'hash-object', '--path', p, str(F / p)], cwd=F).decode().strip()
    assert actual == hashlib.sha1(b'blob ' + str(len(original)).encode() + b'\0' + original).hexdigest(), p
for args in (['add', '--', 'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/dev-error-protection.md', 'docs/spec/mistakes-ledger.md'], ['commit', '-m', 'Compose verified funding and price prerequisites with planned execution timing'], ['push', 'origin', 'codex/p5-execution-timing']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, check=True)
assert git('status', '--porcelain') == ''
proof = {'head': git('rev-parse', 'HEAD').strip(), 'tree': git('rev-parse', 'HEAD^{tree}').strip(), 'parents': git('show', '-s', '--format=%P', 'HEAD').strip(), 'supplier': supplier, 'frozen_config_physical_exact': True, 'actual_delta': all_changed, 'source_other_principal_owners_exact_f6c': True, 'conflict_stages': str(A), 'qualified_static': False, 'new_native_or_acceptance': False}
(O / 'ROOT_CURRENT_TIMING_FUNDING_UNION.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof, indent=2))
