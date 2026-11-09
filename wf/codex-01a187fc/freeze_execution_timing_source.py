from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/p5-execution-timing'
O = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1'
paths = ['src/trader/config/keys.py', 'src/trader/config/consistency.py', 'src/trader/sys/service/runtime_inputs.py', 'tests/unit/service/test_native_paper_order_records.py', 'tests/unit/config/test_execution_timing_keys.py']

def git(*args: str) -> str:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=F).decode('utf-8')

assert git('branch', '--show-current').strip() == 'codex/p5-execution-timing'
assert git('rev-parse', 'HEAD').strip() == '72cb6e91e' or git('rev-parse', '--short=9', 'HEAD').strip() == '72cb6e91e'
before = {p: hashlib.sha256((F / p).read_bytes()).hexdigest() for p in paths}
python = str(R / '.venv/Scripts/python.exe')
checks = [
    ('RUFF_CURRENT.log', [str(R / '.venv/Scripts/ruff.exe'), 'check', '--no-cache', *paths]),
    ('FORMAT_CURRENT.log', [str(R / '.venv/Scripts/ruff.exe'), 'format', '--check', *paths]),
    ('MYPY_CURRENT_TEST.log', [python, '-I', '-B', '-X', 'utf8', '-m', 'mypy', '--strict', paths[-1]]),
]
for name, command in checks:
    run = subprocess.run(command, cwd=F, capture_output=True, text=True, encoding='utf-8')
    (O / name).write_text(run.stdout + run.stderr, encoding='utf-8')
    print(name, run.returncode, (run.stdout + run.stderr)[-1700:])
    if run.returncode:
        raise SystemExit(run.returncode)
assert before == {p: hashlib.sha256((F / p).read_bytes()).hexdigest() for p in paths}
base = 'eb4605f3ddc86b61afabf722dcfcd20aa6fa632a'
changes = {
    'src/trader/config/consistency.py': '_execution_windows',
    'src/trader/sys/service/runtime_inputs.py': 'RuntimeInputs.execution_inputs',
    'tests/unit/service/test_native_paper_order_records.py': '_registered_timing',
}

def nodes(source: str) -> dict[str, str]:
    result: dict[str, str] = {}
    tree = ast.parse(source)
    for item in tree.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result[item.name] = ast.dump(item, include_attributes=False)
        elif isinstance(item, ast.ClassDef):
            for child in item.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    result[item.name + '.' + child.name] = ast.dump(child, include_attributes=False)
    return result

proof: dict[str, object] = {}
for path, one in changes.items():
    old = nodes(git('show', base + ':' + path))
    new = nodes((F / path).read_text(encoding='utf-8'))
    assert set(old) == set(new)
    changed = [name for name in old if old[name] != new[name]]
    assert changed == [one], (path, changed)
    proof[path] = {'only_changed_function': one, 'old_functions': len(old), 'all_others_ast_exact': True}
keybase = git('show', base + ':src/trader/config/keys.py')
keynow = (F / 'src/trader/config/keys.py').read_text(encoding='utf-8')
assert nodes(keybase) == nodes(keynow)
tree = ast.parse((F / paths[-1]).read_text(encoding='utf-8'))
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        arg = node.args[0]
        assert isinstance(arg, ast.Tuple)
        assert not any(isinstance(v, ast.Constant) and v.value == 'request' for v in arg.elts)
proof['keys'] = 'Only two new declarations/group/REGISTERED_KEYS expansion; all original functions AST exact.'
proof['source_sha256'] = before
proof['status'] = 'SOURCE_STATIC_ONLY_WHOLE16_AND_ACTUAL_FAILED_CASE_UNRUN'
proof['prior_prep_checks'] = 'Whole5 strictmypy GREEN on original author bytes; Ruff combined-import/split-assert findings corrected automatically before current newtest strictmypy. No tests launched then.'
(O / 'ROOT_SOURCE_STATIC_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
hf = F / 'docs/HANDOFF.md'
raw = hf.read_bytes()
s = raw.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ROOT actual timing-producer SOURCE FROZEN next: planned3000write/1000margin registeredH/AI NEVER, originalread5000unchanged, originalsettlement plus write<=read collectallcontradictions. RuntimeInputs maxcap and originalfixturehelper maxcap nowconsume SAME genuine actualbundle.service.policy, no inventedtimekey/fallback/clockchange. Source3+fixtureonebody only; keysalloldfunctions +allotherRuntime/consistency/fixturefunctions ASTexact; defaults regenerated/glossary/AGENTS/DIP/formalMistakesLedger samefix. Ruff/format/currentnewtestmypyGREEN; initial whole5mypyGREEN/prepRuff2stylefindings preserved/corrected beforetests. NEWwhole16loader/registry/type/AI/boundary/dualcontradiction controls ALLUNRUN; original firstPRIMARY actualRED rawheld, defaultservice/phaseOPEN. No money/Source/evidence/FULL/timingmath/horizon/quality limits altered. Next actualwholeconfig Linuxdiagnostic then coherent H3/fcb dependency qualification and failedPRIMARY, not normalREADY.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
row = '| Native execution timing registration and owned clock cap | Root01a187fc / win-naji; codex/p5-execution-timing | SOURCE_STATIC_ONLY; planned2registration+write<=read+ownedclockcap, originals preserved/inverses/staticGREEN; generatedexport/glossary/formalprevention included. New16+wholeconfig+actualfailedPRIMARY UNRUN. Full5/6/default/open. |'
marker = '| P5 native PAPER SYSTEM setting producer |'
assert marker in s
s = s.replace(marker, row + '\n' + marker, 1)
assert hf.read_bytes() == raw
hf.write_bytes(s.encode('utf-8'))
staged = ['AGENTS.md', 'docs/HANDOFF.md', 'docs/GLOSSARY.md', 'docs/spec/dev-error-protection.md', 'docs/spec/mistakes-ledger.md', 'config/settings/defaults.export.toml', *paths]
for command in (['add', '--', *staged], ['commit', '-m', 'Register planned write timing and consume the original clock policy cap'], ['push', 'origin', 'codex/p5-execution-timing']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *command], cwd=F, check=True)
assert git('status', '--porcelain') == ''
(O / 'ROOT_FROZEN_SOURCE.json').write_text(json.dumps({'head': git('rev-parse', 'HEAD').strip(), 'tree': git('rev-parse', 'HEAD^{tree}').strip(), 'worktree': str(F), 'physical_source_sha256': before, 'base': base, 'new16': 'UNRUN', 'wholeconfig': 'UNRUN', 'firstPRIMARY': 'UNRUN_ON_THIS_SOURCE', 'static_proof': str(O / 'ROOT_SOURCE_STATIC_PROOF.json')}, indent=2) + '\n', encoding='utf-8')
print('SOURCE_FROZEN', git('rev-parse', 'HEAD').strip())
