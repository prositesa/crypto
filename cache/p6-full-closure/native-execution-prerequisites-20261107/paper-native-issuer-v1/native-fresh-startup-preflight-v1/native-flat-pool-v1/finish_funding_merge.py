import datetime
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
work = root / '.claude/worktrees/p5-native-paper-issuer'
proof_dir = root / '.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/native-flat-pool-v1/funding-dep-273'
before = json.loads((proof_dir / 'BEFORE.json').read_text(encoding='utf-8'))
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip() == before['ours']
path = work / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
assert text.count('<<<<<<< HEAD') == text.count('=======') == text.count('>>>>>>> ' + before['theirs']) == 1
prefix, rest = text.split('<<<<<<< HEAD\n', 1)
ours, rest = rest.split('=======\n', 1)
theirs, suffix = rest.split('>>>>>>> ' + before['theirs'] + '\n', 1)
theirs_lines = theirs.splitlines(keepends=True)
superseded = [line for line in theirs_lines if line.startswith('E11 SAME149 full Rule59 source remedy prepared:')]
assert len(superseded) == 1
(proof_dir / 'SUPERSEDED_E11_NOW.txt').write_text(superseded[0], encoding='utf-8')
theirs = ''.join(line for line in theirs_lines if line not in superseded)
current = 'E11 SAME149 development funding dependency273a420a9 ordinary-merged after savedfinancial WIP2e0d40cec9. Only HANDOFF current-Now conflict; allthree stages retained funding-dep-273/, Root funding messages+allotherowners and both rule additions preserved; superseded old E11pending30 Now retained as historical evidence. Allsupplier source/test bytes exact273 and own source retained. Funding37newUNRUN/healthycurrentness38 successor authoring remains a development debt, no fact/permission credit. ActualProfile codec isolated8b50759 ARM31PASS/0skip/0deselect234.54s/CLEAN source3files exact78 now boundedqualified; original490c1FAIL29UNRUN retainedhistorical, no104/fullphase upgrade and no financialWIP credit. Financial DATA/Core13newUNRUN/static9 and sameWriter readwitness/static1 remain WIP; next genuine Runtime-owned Venue/closedSource/actual retained GR1, originalguardbuilder and virtualUSDT seed accounting convention only; ENTRY/currentconversion adapter Rootowned/HELD. Changeddependency inputs require newqualification/currentPG/architecture before expensive gates. Claude7exclusiveDocker, no native byE11; wholefactory/5/6 gates/review/merge/deploy OPEN.\n'
assert ours.startswith('E11 SAME149 financial WIP2:')
text = prefix + theirs.rstrip() + '\n\n' + current + suffix
lines = text.splitlines(keepends=True)
rows = [index for index, line in enumerate(lines) if line.startswith('| P5 MV20 native PAPER profile DATA |')]
assert len(rows) == 1
lines[rows[0]] = '| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 | Development273 fundingmerge/sourcebytes qualified, no source-positive authority (37+38UNRUN). BoundedProfileARM31PASS clean8b50759/source3 exact78 accepted, historicalRED retained; nofinancialWIP credit. OwnWIP13+sameWriterread source/static retained; next closed financialSource/actualVenue/GR1, ENTRYRootadapterHELD. CurrentpostdependencyPG/architecture/fullphase OPEN. |\n'
path.write_text(''.join(lines), encoding='utf-8')
agents = (work / 'AGENTS.md').read_text(encoding='utf-8')
for token in ['Configuration identity must use the original registry', 'New optional native state must traverse', 'tombstone']:
    assert token in agents, token
source_bytes = {}
for name, expected in before['supplier_bytes'].items():
    if name in {'docs/HANDOFF.md', 'AGENTS.md'}:
        continue
    data = (work / name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == expected, name
    source_bytes[name] = expected
for name in ['src/trader/sys/service/paper_profiles.py', 'src/trader/sys/service/paper_configuration.py', 'tests/unit/service/test_paper_profiles.py']:
    expected = subprocess.check_output(['git', 'show', '78ca314b7dd132216f29824f29e3ff320c4a9e54:' + name], cwd=work)
    assert (work / name).read_bytes() == expected, name
for name in subprocess.check_output(['git', 'diff', '--name-only', '490c8a7862cd609fb37ba5284936cb1bcebd016b', before['ours'], '--', 'src', 'tests'], cwd=work, text=True).splitlines():
    expected = subprocess.check_output(['git', 'show', before['ours'] + ':' + name], cwd=work)
    assert (work / name).read_bytes() == expected, name
for args in [
    ['git', 'add', 'docs/HANDOFF.md'],
    ['git', 'diff', '--cached', '--check'],
    ['git', 'commit', '-m', 'Merge actual owned funding development supplier into native PAPER'],
    ['git', 'push', 'origin', 'HEAD'],
]:
    subprocess.run(args, cwd=work, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip()
proof = {
    'utc': datetime.datetime.now(datetime.UTC).isoformat(),
    'head': head, 'parents': [before['ours'], before['theirs']],
    'supplier_source_test_bytes_exact': source_bytes,
    'own_source_test_bytes': 'All retained exact ours; codec3 exact78',
    'metadata': 'Only one HANDOFF conflict, stages saved; current Root+E11 records and rule58/59 clarifications preserved',
    'input_cofactors': 'New HTTPX/read/marketclient/funding quota/parser/Clock/source original references and domainmodel+3testmodules. All prior original prefixes declared in Root proof, actual caller closure qualification/currentPG/architecture and genuine paired native controls still required.',
    'qualification': 'Development merge only. Supplier37UNRUN+currentness/healthy38 successor pending; no Ready/fact/phase/mergeACK.',
    'native': 0,
}
(proof_dir / 'MERGE_PROOF.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print('MERGE', head)
print('PROOF', hashlib.sha256((proof_dir / 'MERGE_PROOF.json').read_bytes()).hexdigest())
