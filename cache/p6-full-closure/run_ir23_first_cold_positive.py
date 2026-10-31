from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
SOURCE5 = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5'
BASE = SOURCE5 / 'IR23-cold-calls-mode-v1/root-wrapper-rebind-v1'
BOUND = ROOT / '.cache/clock-ir23-p/bound'
OLD = ROOT / '.cache/clock-relay18c-p/bound'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def function_asts(path):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    return [ast.dump(n, include_attributes=False) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


assert sha(BASE / 'READY.json') == '0163a9276be4dff1d446f533d61a9b7a73fd882956ce24e46c39feb418737c51'
assert sha(SOURCE5 / 'IR23-cold-calls-mode-v1/independent-source-review.json') == 'f975006d3fd53dffe3ce7fbf477c0b193918c42cdc1445578d22b4efa3b9ca92'
assert sha(SOURCE5 / 'actual-clock-relay-native-v1/root-wrapper-v1/independent-bound-wrappers-review-v1.json') == '900c138dcffd9a4435bd4e710a04e2a7c372acf3c4ded10f10b733c01187b6c8'
ready = json.loads((BASE / 'READY.json').read_text(encoding='utf-8'))
for name, pin in ready['artifacts'].items():
    assert sha(BASE / name) == pin, name
package = next(row for row in ready['packages'] if row['kind'] == 'positive')
for name, pin in package['artifacts'].items():
    assert sha(BOUND / name) == pin, name
assert function_asts(BOUND / 'runner.py') == function_asts(OLD / 'runner.py')
assert function_asts(BOUND / 'container_driver.py') == function_asts(OLD / 'container_driver.py')
assert sha(BOUND / 'PREPARED.json') == '1c10a4192a7ceef76ac49830562bb2564085ed10c2374cf7cedd383740ae4af6'
prepared = json.loads((BOUND / 'PREPARED.json').read_text(encoding='utf-8'))
label = 'P6-CLOCK-ROOT-IR23-positive'
argv = ['C:/Python314/python.exe', '-I', '-B', str(BOUND / 'runner.py'), '--label', label]
assert prepared['execute_argv'] == argv and package['execute_argv'] == argv
assert not (BOUND / label).exists()
target = BASE / 'ROOT-first-positive-dispatch-claim.json'
assert not target.exists()
target.write_text(json.dumps({
    'state': 'ROOT_CLAIMS_FIRST_REPAIRED_COLD_POSITIVE_BEFORE_NATIVE',
    'owner': 'ROOT01a187fc / win-naji', 'READY_sha256': sha(BASE / 'READY.json'),
    'PREPARED_sha256': sha(BOUND / 'PREPARED.json'), 'argv': argv,
    'source': 'c0758016577324c92c0ec52c7227e5e2f858bf7f', 'files': 2031,
    'zip': 'c7e6759943ae6a4f9d5a8b7e8147a84a0afac1c0619c2e6a6d65fe8e875abd01',
    'proof': 'Exact oldreviewed positive runner+driver every functionAST unchanged, typedjudge/resource/passed/sourceguard bodies reused900c. Newproductioncreateddir branch independently source-reviewedf975. Onlyauthorizednewbinding/helper4b0d/teste585/pathlabel/manifest fields differ; actual fullbeforeafter checks remainmandatory.',
    'review_discipline': 'User cancelled per-slice independent-review blocking; reuse valid900c/f975 unchanged proof and Root exactnewbindingchecks now, carry newbinding result into same integrated batch beforemerge. No fullgate/phase/target acceptance inferred, no policy waiver.',
    'order': 'One actualcoldpositive first; inspect outcome before separateworkerbirthnegative. Originalold18c/D1/D2 remainRED/diagnostic onoriginalsource, no coldcallsprestage or cleanuprepair. IR23 staysOPEN until actualsourcebound proof+reviewclosed.',
    'remaining': 'Gate71ordinaryimport/affectedarchitecture/fullgates, SIZEactualsplit/manualflags/SI925/fullfactory/roles/target/P0/verifiedmerge/release/deploy/wholephaseOPEN.'
}, indent=2) + '\n', encoding='utf-8')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=WORK, encoding='utf-8').strip()
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 integrated startup CURRENT CLAIM'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT actualcoldpositive first afterfreeze/rebind, sourcefixstillnativeUNRUN/IR23notclosed.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'ReboundREADY0163a927/PREPAREDpositive1c10a419+negative52221995 nowfrozen c075/2031/ZIPc7e67599; allold900c runner+driver functionAST/typedjudges/resource71c73/passedconjunction exact, newsourcepeerf975 CLOSED0 tuple5scope. ROOTfirstcoldpositiveclaim' + sha(target)[:12] + ' BEFOREdispatch, exactnewbinding/source/pinsheld; userper-slicereviewwaiver permitsproceedwithreusedvalidsource/frameworkproof andcarrysameintegratedbinding/resultreview beforemerge, notgateswaiver. Actualcoldpositivepending/IR23OPEN; inspectbeforeseparatenegative.')
prefix = '| P6 CLOCK ephemeral observer lifetime |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT actualfreeze/rebind/coldpositive, IR23stillOPEN/negativeUNRUN.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'ReboundREADY0163/positive1c10/negative5222/c0752031ZIPc7e/sourcef975/alloldfnASTheld, Rootfirstcoldpositiveclaimed' + sha(target)[:12] + '/actualpending/IR23OPEN. Sameintegratedreview beforemerge, no per-slicewait or gatewaiver; negativeUNRUN.')
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): claim first cold helper repair qualification'], ['push', 'origin', 'claude/p6-attestd-runkinds']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'state': 'FIRST_IR23_COLD_POSITIVE_DISPATCH', 'claim_sha256': sha(target), 'argv': argv}), flush=True)
completed = subprocess.run(argv, cwd=ROOT)
print(json.dumps({'state': 'IR23_COLD_POSITIVE_PROCESS_FINISHED', 'exit': completed.returncode}), flush=True)
raise SystemExit(completed.returncode)
