from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
out = root / '.cache/p6-full-closure/p5-owned-safety-runtime-20261104/current-native-caller-repair'
proof = json.loads((out / 'ROOT-CALLER-REPAIR-STATIC.json').read_text(encoding='utf-8'))
assert proof['all_green'] and proof['old10_test_case_functions_AST_held'] and proof['causal_original_function_AST_exact_in_existing_module']
for name, expected in proof['files'].items():
    assert hashlib.sha256((work / name).read_bytes()).hexdigest() == expected
for base in (root, work):
    path = base / 'docs/HANDOFF.md'
    old = path.read_bytes()
    lines = old.decode('utf-8').splitlines()
    for index, line in enumerate(lines):
        if line.startswith('- **P5 E17 owned emergency/control lifetime CURRENT'):
            lines[index] = '- **P5 E17 owned emergency/control lifetime CURRENT REMEDY (ROOT01a187fc / win-naji):** Actualdependencyunion exactkernel9ea+EJ103cf; importqualifiednativeprocfs producer (duplicate removed), existing_only=notfresh forbids postpreflightcreation. Original10casefunctions+exactcausalracefunctionAST held in sameexistingtestmodule; original994/2376RED/cache/Gitbytes preserved. Source+tests394/static3GREEN/current11+affectedarchitectureNEXT; finalactualCORE400/depsmain/metadataHELD. Earlier34e x86410/ARM402P8F nottransferred. BorrowStore/closeRAM+fallback→EJ; actualbootinit/rotation/service/phaseOPEN.'
        elif line.startswith('| P5 E17 owned emergency/control lifetime |'):
            lines[index] = '| P5 E17 owned emergency/control lifetime | ROOT01a187fc / win-naji; codex/p5-owned-safety-runtime | Currentprocfs+existing-onlycaller/source+tests394/static3GREEN/new11nativeNEXT; original10+samecausalAST retained/oldRED preserved. FinalactualSIZE/deps/gates/service/init/phaseOPEN. |'
    assert path.read_bytes() == old
    path.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    names = ['docs/HANDOFF.md'] + (list(proof['files']) if base == work else [])
    subprocess.run(['git', 'add', *names], cwd=base, check=True)
    subprocess.run(['git', 'commit', '-m', 'fix(service): bind qualified kernel and existing-only emergency owners' if base == work else 'docs: record concrete safety caller remedy and retained race oracles'], cwd=base, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip()
(out / 'ROOT-COMMITTED.json').write_text(json.dumps({'head': head, 'proof': proof, 'native': 'NEXT', 'ready': False}, indent=2) + '\n', encoding='utf-8')
print(head)
