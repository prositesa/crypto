from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-admin-composition/CRYPTO')
packet = root / '.cache/p6-full-closure/p5-safety-admin-binding-20261104/shutdown-owner-revision-v2/shutdown-owner-goal'
python = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(['git', *args], cwd=work, encoding='utf-8').strip()
assert git('rev-parse', 'HEAD') == '0bb384c253e3d357424236f26a291bc8af3dbadb' and not git('status', '--porcelain')
assert sha(packet / 'SOURCE_READY.json') == '3f9b0f771d829e0206f91cddf5621b8595a4ac808a6eda34e625837e920f3f33'
baseline = json.loads((root / '.cache/p5-shutdown-deadline-baseline1/P5-SHUTDOWN-DEADLINE-BASELINE-X86-result.json').read_text(encoding='utf-8'))
assert baseline['exit'] == 1 and baseline['after'] == []
subprocess.run(['git', 'switch', '-c', 'codex/p5-core-shutdown-owner', '34e2689d995c060984514900015e2f48960bfec7'], cwd=work, check=True)
ready = json.loads((packet / 'SOURCE_READY.json').read_text(encoding='utf-8'))
for name, item in ready['files'].items():
    path = work / name
    assert (sha(path) if path.exists() else None) == item['before_sha256'], name
    raw = (packet / 'files' / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item['sha256'], name
    formatted = subprocess.run([python, '-I', '-m', 'ruff', 'format', '--no-cache', '--stdin-filename', name, '-'], cwd=work, input=raw, capture_output=True, check=True)
    assert ast.dump(ast.parse(raw.decode('utf-8'))) == ast.dump(ast.parse(formatted.stdout.decode('utf-8')))
    path.write_bytes(formatted.stdout)
assert sha(work / 'src/trader/sys/control/authority.py') == 'eacd730315be85474ffdab712c3f40fb227fbf1ad979dfbe32f77367a224279d'
assert sha(work / 'tests/unit/service/test_safety_shutdown_deadline.py') == '7aad296e74edb78dd224535cf41d46335d24e552e7f82d97d56a75cb0d22fdcf'
checks = []
for mode in [('ruff', 'check', '--no-cache'), ('ruff', 'format', '--no-cache', '--check'), ('mypy', '--cache-dir', str(packet / 'root-mypy-cache'))]:
    command = [python, '-I', '-m', *mode, *ready['files']]
    result = subprocess.run(command, cwd=work, capture_output=True, text=True, encoding='utf-8', check=False)
    (packet / ('ROOT-static-' + str(len(checks)) + '.log')).write_text(result.stdout + result.stderr, encoding='utf-8')
    checks.append({'command': command, 'exit': result.returncode, 'tail': (result.stdout + result.stderr)[-1200:]})
    if result.returncode:
        break
proof = {'checks': checks, 'all_green': len(checks) == 3 and all(item['exit'] == 0 for item in checks), 'all_proposal_AST_held': True, 'baseline78_bytes_exact': True, 'baseline_native_RED_log': baseline['log_sha256'], 'files': {name: sha(work / name) for name in ready['files']}, 'source_diff_goal': 352, 'dependency': 'Exact34e stack including unmerged actual AuthorityState.end_lifetime eacd; unit actual authority dependency retained, final400 scope held until predecessors main. No standalone-on-main claim.', 'native': 'NEXT', 'ready': False}
(packet / 'ROOT-ACTUAL-STATIC.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
assert proof['all_green']
for base in (root, work):
    path = base / 'docs/HANDOFF.md'
    old = path.read_bytes()
    lines = old.decode('utf-8').splitlines()
    entry = '- **P5 E17 Core shutdown owner CURRENT REMEDY (ROOT01a187fc / win-naji):** Actual0bb/2048ZIPb04d ONE1FAILc996 atconfigureddeadline/closing.done preserved. Adopted3f9b v2 goal352/static3GREEN onexact34e stack (actualunmergedRAMend eacd dependency explicit). ONE retained cleanupTask/shieldONCE/capturedRAMend+stopadmission first; retainwholeborrowedservice stack untilquiescence; original78byteexact+new4cases/nativeNEXT. Errors/debt retained/no callbackrepeat/no timeoutincrease. SeparateAdminbindinggoal25010/289 cachedONLY; final400/deps/main/SAMEreview/gates/phaseOPEN.'
    anchor = next(index for index, line in enumerate(lines) if line.startswith('## Now'))
    lines[anchor + 2:anchor + 2] = [entry, '']
    row = '| P5 E17 Core shutdown owner | ROOT01a187fc / win-naji; codex/p5-core-shutdown-owner | Causal1FAILc996; v23f9b/352/static3GREEN/actualRAMend-eacd-dependency/new5nativeNEXT. Wholeborrowedstack debt retained; originalbudget/oracles held/finalSIZE+review+gatesOPEN. |'
    anchor = next(index for index, line in enumerate(lines) if line.startswith('| P5 E17 actual control owner composition |'))
    lines.insert(anchor, row)
    assert path.read_bytes() == old
    path.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    names = ['docs/HANDOFF.md'] + (list(ready['files']) if base == work else [])
    subprocess.run(['git', 'add', *names], cwd=base, check=True)
    subprocess.run(['git', 'commit', '-m', 'fix(service): retain owned cleanup while honoring shutdown deadline' if base == work else 'docs: record proven deadline failure and bounded lifetime remedy'], cwd=base, check=True)
head = git('rev-parse', 'HEAD')
(packet / 'ROOT-COMMITTED.json').write_text(json.dumps({'head': head, 'proof': proof, 'native': 'NEXT', 'ready': False}, indent=2) + '\n', encoding='utf-8')
print(head)
