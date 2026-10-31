from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
BASE = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/actual-clock-relay-native-v1/root-wrapper-v1'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(BASE / 'READY.json') == '893ff5ebb5e68ef0bc43bc154e3b0b189a2259725f0004cc8f86e6c13cb1f556'
ready = json.loads((BASE / 'READY.json').read_text(encoding='utf-8'))
for name, pin in ready['artifacts_sha256'].items():
    assert sha(BASE / name) == pin, name
jobs = []
for package in ready['packages']:
    path = Path(package['PREPARED'])
    assert sha(path) == package['PREPARED_sha256']
    for name, pin in package['artifact_pins'].items():
        assert sha(path.parent / name) == pin, name
    kind = package['kind']
    assert kind in {'positive', 'negative'}
    expected = [str(ROOT).replace('\\', '/') + '/.cache/clock-relay18c-' + ('p' if kind == 'positive' else 'n')]
    assert Path(expected[0]).resolve() == path.parent.parent.resolve()
    label = 'P6-CLOCK-ROOT-RELAY-18c-' + kind
    assert package['execute_argv'] == ['C:/Python314/python.exe', '-I', '-B', str(path.parent / 'runner.py'), '--label', label]
    assert not (path.parent / label).exists()
    assert sha(path.parent.parent / 'frozen.zip') == '6def5a03bf1284d7cce60e45ca2926bc882e16dc48067663a17bac8ccbca80b5'
    jobs.append({'kind': kind, 'PREPARED_sha256': sha(path), 'argv': package['execute_argv'], 'native_executed': False})
target = BASE / 'ROOT-first-two-control-claim.json'
assert not target.exists()
target.write_text(json.dumps({
    'state': 'ROOT_CLAIMS_FIRST_SEPARATE_NATIVE_CONTROLS_BEFORE_DISPATCH',
    'owner': 'ROOT01a187fc / win-naji', 'PR': 48, 'READY_sha256': sha(BASE / 'READY.json'),
    'all_template_tool_bound_artifact_pins_held': True, 'jobs': jobs,
    'source': ready['source'], 'constraints': ready['resource_contract'],
    'preconditions': 'Same integrated review is running on frozen positive and negative packages. ROOT inspects actual review/pins before each dispatch. Only positive first; inspect result before separate negative. No blind dependent fallthrough, source or acceptance relaxation.',
    'actual_positive': 'Untraced actual UID1120 HelperClient -> Root daemon/worker/privateMetadataRelay -> actual CLOCKengine DATA/AccountHomes/Probe/observer -> genuine public13reply, observerraw0/EOF/reap, actualoriginalpeer alive, all6files7dirs nativecustody/FD/removal; installed factory authority OPEN.',
    'actual_negative': 'Source-pinned trace/scheduling at actual Root worker birth gap only; no nativeidentity/prctl replacement. Real stopped/adopted/liveworker +actual released generation is RED, outercleanup cannot make itPASS. No production repair/finding until actualcausalresult and allnecessaryproof.',
    'preserved': 'Sourcee091/0c94 gaps and initial exact-origin/longpath partialexport host stops remainUNQUALIFIED. Currentbda source-only9412 and pureDATA4/89 checks notnativeevidence. PriorIR22/observer/group1 not repeated.',
    'remaining': 'Integrated review/actualnative results, fullRootfactory/roles/target/P0/SIZEsplit/manualflags/SI925/gates/phase/merge/release/deployOPEN. No paid/modelCLI/LIVE/secrets/RouterOS/targetlock edits.'
}, indent=2) + '\n', encoding='utf-8')
pin = sha(target)
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=WORK, encoding='utf-8').strip()
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 integrated startup CURRENT CLAIM'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT finish two separately bound single-control packages, Root resource/source/staging review and actual first untraced HelperClient/daemon CLOCK-engine control plus separately labelled source-pinned causal worker-birth trace.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'Wrapper nowfrozenREADY893ff5eb, positivePREPARED79dd74d1 andnegative09fa320d atshortp/n; typedDATA4+89/Ruff/strictjudge/AST/source+V5resourcepins held, nativeUNRUN. ROOTfirsttwo-control claim' + pin[:12] + ' BEFOREdispatch, sameintegratedreview p7ACTIVE onimmutablepackages. NEXT Rootactualreview/pins thenpositiveonce; inspectactualresultbeforeseparatenegative, no dependentfallthrough. Full defaultCaps/netnone/4g/5/45/300/SRCRO/privateRWrootfs/64IDcleanup/custodyguardunchanged, no nativefromDATA/source-onlyclosure.')
old = 'helper author ACTIVE effective18 old-input selectors claim7933/AMENDMENT0b4f, no operational STATUS acceptance.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'effective18 old-input first26 RED13P13F91fb/layoutfinding16b76 beforeRuntime, narrowpath-only27a841/READYfd3928 adoptedd435; ROOTfirstfailed13native pending/other13needsactualinputbridge. No operational STATUS acceptance.')
prefix = '| P6 CLOCK ephemeral observer lifetime |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'strict V5 wrapper authorACTIVE/nativeUNRUN.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'strict V5 READY893f/positivePREPARED79dd+negative09fa/nativeUNRUN, samepeerreviewACTIVE/ROOTfirstclaim' + pin[:12] + '.')
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): claim first separately bound CLOCK relay controls'], ['push', 'origin', 'claude/p6-attestd-runkinds']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'claim_sha256': pin}))
