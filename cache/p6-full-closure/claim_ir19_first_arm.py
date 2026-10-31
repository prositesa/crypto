from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
BASE = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/IR19-shape-repair'
TARGET = BASE / 'native-first-ARM9'
TARGET.mkdir()
ready = json.loads((BASE / 'READY.json').read_text(encoding='utf-8'))
prior = json.loads((BASE / 'independent-bounded-closure-f613.json').read_text(encoding='utf-8'))
for name, pin in ready['source'].items():
    assert hashlib.sha256((WORK / name).read_bytes()).hexdigest() == pin['sha256']
selectors = prior['actual_native']['selectors']
for selector in selectors:
    name, function = selector.split('::')
    tree = ast.parse((WORK / name).read_text(encoding='utf-8'))
    assert sum(isinstance(n, ast.FunctionDef) and n.name == function for n in tree.body) == 1
target = TARGET / 'CLAIM.json'
target.write_text(json.dumps({
    'state': 'ROOT_FIRST_NATIVE_ARM_IR19_FOCUSED9_CLAIM_BEFORE_DISPATCH',
    'owner': 'ROOT01a187fc / win-naji', 'selectors': selectors, 'expected_cases': 9,
    'source_pins': ready['source'],
    'reason': 'Existing explicit unqualified first target ARM9 debt from bounded x86 IR19 repair; never replayed or inherited from new83/affected38/3.',
    'scope': 'Actual own fork/socket/UID1101 announced DATA ACK framing, six malformed metadata shapes and exactmetadata withoutowner refusal. No claim of actual UID1101 credentials/CLI/nativeRoot/daemon/P0. Native little-endian byte prefix fix only; current helper884f/test6dbc unchanged.',
    'execution': 'ROOT only official linux_gate.router-pytest legB on throwaway root@172.31.0.3 broker/testUID1000 via existing run_router_frozen_component.py binding. Immutable committed Git snapshot/source/ZIP beforeafter/clean detached validation WT; preflight AST and reservedrequest. Never emulatedARM or .2. Snapshot excludes separatelyowned currentteststagev2 WIP.',
    'limits': 'No source or assertion edits/runnerchanges/nativeRootwrapper/RouterOS changes/secrets/paid/LIVE. If lock/unreachable/stop/noqualifiedsummary, preserve failure and no impliedGREEN. Prior9x86 remains original boundedreceipt; actualtarget9 only. Fullgates/phase/merge/release/deploy OPEN.'
}, indent=2) + '\n', encoding='utf-8')
pin = hashlib.sha256(target.read_bytes()).hexdigest()
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=WORK, encoding='utf-8').strip()
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 integrated startup CURRENT CLAIM'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
needle = 'No oldobserver/Root2/12 replay.'
assert lines[at[0]].count(needle) == 1
lines[at[0]] = lines[at[0]].replace(needle, needle + ' ROOTfirsttargetIR19ARM9 nowclaimed' + pin[:12] + ' BEFOREdispatch/officialrouterB only; helper884f/test6dbc held, x86prior9 notinherited. AnnouncedUID1101 isDATA/noactualUIDcredential proof, no replaynew83/38/3. SourceGitfreeze/cleanvalidation/strictreport9+cleanup required, unrununtilactualreceipt.')
prefix = '| P6 CLOCK ephemeral observer lifetime |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
lines[at[0]] = lines[at[0]][:-2] + ' FirsttargetIR19ARM9 framingdebt claimed' + pin[:12] + '/ROOTofficialrunner pending; no Root/CLIUID claim. |'
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): claim first target qualification of private frame repair'], ['push', 'origin', 'claude/p6-attestd-runkinds']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=WORK, encoding='utf-8').strip()
print(json.dumps({'claim_sha256': pin, 'source_head': head}))
