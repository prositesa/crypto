from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
packet = root / '.cache/p6-full-closure/p5-native-kernel-boot-20261104'
python = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(['git', *args], cwd=work, encoding='utf-8').strip()
assert not git('status', '--porcelain')
assert git('rev-parse', 'HEAD') == '4b752cd2849df424549c7f05ae7579363296147a'
assert sha(packet / 'SOURCE_READY.json') == 'ae922048eaa9bee6d9765512eb619b21a96f9ad35328c70950f72c2ecdfc4b4c'
subprocess.run(['git', 'switch', '-c', 'codex/p5-native-kernel-boot', 'main'], cwd=work, check=True)
inputs = json.loads((packet / 'readonly-input-pins.json').read_text(encoding='utf-8'))
for name, expected in inputs['sha256'].items():
    assert sha(work / name) == expected, name
ready = json.loads((packet / 'SOURCE_READY.json').read_text(encoding='utf-8'))
for name, item in ready['files'].items():
    assert not (work / name).exists() and sha(packet / 'files' / name) == item['sha256']
    raw = (packet / 'files' / name).read_bytes()
    result = subprocess.run([python, '-I', '-m', 'ruff', 'format', '--no-cache', '--stdin-filename', name, '-'], cwd=work, input=raw, capture_output=True, check=True)
    assert ast.dump(ast.parse(raw.decode('utf-8'))) == ast.dump(ast.parse(result.stdout.decode('utf-8')))
    (work / name).write_bytes(result.stdout)
results = []
for mode in [('ruff', 'check', '--no-cache'), ('ruff', 'format', '--no-cache', '--check'), ('mypy', '--cache-dir', str(packet / 'root-mypy-cache'))]:
    command = [python, '-I', '-m', *mode, *ready['files']]
    result = subprocess.run(command, cwd=work, capture_output=True, text=True, encoding='utf-8', check=False)
    tag = mode[0] + ('-format' if 'format' in mode else '')
    (packet / ('ROOT-' + tag + '.log')).write_text(result.stdout + result.stderr, encoding='utf-8')
    results.append({'command': command, 'exit': result.returncode, 'tail': (result.stdout + result.stderr)[-1200:]})
    if result.returncode:
        break
data = {'checks': results, 'all_green': len(results) == 3 and all(item['exit'] == 0 for item in results), 'input_pins_all_held': True, 'source_test_lines': sum(len((work / name).read_text(encoding='utf-8').splitlines()) for name in ready['files']), 'files': {name: sha(work / name) for name in ready['files']}}
(packet / 'ROOT-ACTUAL-STATIC.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
print(json.dumps(data))
assert data['all_green']
for base in (root, work):
    path = base / 'docs/HANDOFF.md'
    before = path.read_bytes()
    lines = before.decode('utf-8').splitlines()
    for index, line in enumerate(lines):
        if line.startswith('- **P5 E5 fixed native kernel boot producer CLAIM'):
            lines[index] = '- **P5 E5 fixed native kernel boot producer CURRENT (ROOT01a187fc / win-naji):** Adopted ae922 fixed noargument kernel_boot_id; bothoriginalfunctionAST+constants exact except exportedname, all readonlyinputs held. Source+tests205/static3GREEN;16meaningfulnativecasesNEXT. Kernelpath/UID/mode/FD/UUIDcustody only/no privilegedmount/Root/factory/target/LIVE claim. ActualfinalCORE400/fullgates/SAMEreview and SafetyRuntimechangedcaller qualification remainOPEN.'
        elif line.startswith('| P5 E5 native kernel boot producer |'):
            lines[index] = '| P5 E5 native kernel boot producer | ROOT01a187fc / win-naji; codex/p5-native-kernel-boot | Sourceae922/205source+tests/static3GREEN/16nativecasesNEXT; fixed actualproc/no callerUUID. FinalSIZE/review/gates/SafetycallerOPEN. |'
    assert path.read_bytes() == before
    path.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    names = ['docs/HANDOFF.md'] + (list(ready['files']) if base == work else [])
    subprocess.run(['git', 'add', *names], cwd=base, check=True)
    subprocess.run(['git', 'commit', '-m', 'feat(service): read fixed native kernel boot identity' if base == work else 'docs: record native kernel identity source adoption'], cwd=base, check=True)
head = git('rev-parse', 'HEAD')
(packet / 'ROOT-COMMITTED.json').write_text(json.dumps({'head': head, 'actual_static': data, 'native': 'NEXT', 'phase_closed': False}, indent=2) + '\n', encoding='utf-8')
print(head)
