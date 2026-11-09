from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
O = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1'
F = R / '.claude/worktrees/run-execution-timing-f6c-config-x86'
head = 'f6c90f3ce09acd3903e74bce2904bdc52832aa04'
frozen = json.loads((O / 'ROOT_FROZEN_SOURCE.json').read_text(encoding='utf-8'))
assert frozen['head'] == head and not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
for path, digest in frozen['physical_source_sha256'].items():
    assert hashlib.sha256((F / path).read_bytes()).hexdigest() == digest
    tree = ast.parse((F / path).read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                assert 'request' not in {s.strip() for s in arg.value.split(',')}
            elif isinstance(arg, (ast.Tuple, ast.List)):
                assert not any(isinstance(v, ast.Constant) and v.value == 'request' for v in arg.elts)
label = 'DIAG-EXEC-TIMING-F6C-CONFIG-X86-A'
args = ['pytest', '--leg', 'A', '--label', label, '--', 'tests/unit/config']
(O / 'ROOT_CONFIG_DIAGNOSTIC_PREFLIGHT.json').write_text(json.dumps({'head': head, 'worktree': str(F), 'command': args, 'grade': 'DIAGNOSTIC_NOT_QUALIFYING', 'source_static': 'Changed source5 Ruff/format/typing plus originalnodeinverses GREEN; current defaultfullaffectedPG NOT_RUN at this checkpoint.', 'scope': 'WHOLE tests/unit/config including NEW16; no fail-fast/skip/deselect. Actualengine/P4/native/finalqualification UNRUN.', 'base_debt': 'Unchanged5b originalH3 architectureRED independent5567fix97PASS notyetcomposed; do not claim normalREADY fromthisdiagnostic.'}, indent=2) + '\n', encoding='utf-8')
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Actualtimingproducer sourcef6c90f3ce09acd3903e74bce2904bdc52832aa04 frozen/pushed CLEAN: planned2H registration3000/1000+write<=read+existingclockpolicycap only. AllotherRuntime/fixture/consistency functions unchanged/keysoldfunctions exact, generatedexport/glossary/AGENTS/DIP/formalMistakesLedger in SAMEfix. Whole5typing/prepstyleerrorscorrected+currentnewfiletyping/Ruff/format5GREEN, sourceproof execution-timing-producer-v1. STARTONLY {label} WHOLE tests/unit/config including NEW16 actualLinuxx86, OWNdetachedfrozen run-execution-timing-f6c-config-x86, no-x/skip/deselect. OFFICIAL diagnostic NOTqualifying/currentdefaultPGnotyetexecuted; originalH3debt on5b remainsexplicit until ordinary5567dependencycomposed; actual97 boundedreuse,no waiver. EarlierfirstPRIMARY eb4601RED23.17s/CLEAN afterhistory/quality beforeP4 retained; firstretryaftercurrentconfig/coherentinputqualification, no acceptedorder/phaseclaim.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
lines = s.splitlines()
for i, line in enumerate(lines):
    if line.startswith('| Native execution timing registration and owned clock cap |'):
        lines[i] = '| Native execution timing registration and owned clock cap | Root01a187fc / win-naji; codex/p5-execution-timing f6c90f3ce | Sourcef6c CLEAN/pushed planned2registration+write<=read+genuineclockcap; sourceinverse/staticGREEN/export/glossary/formalprevention. WHOLEconfig includingnew16 actualx86diagnostic RUNNING, actualfailedPRIMARY retry/normalfullPG/coherent5567dependency stillUNRUN. OriginalfirstREDretained/no phaseclaim. |'
s = '\n'.join(lines) + '\n'
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for command in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Run whole configuration scope on planned execution timing repair'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *command], cwd=R, check=True)
run = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(F), label, '--diagnostic', *args], cwd=R, capture_output=True, text=True, encoding='utf-8')
(O / 'ROOT_CONFIG_OUTER.stdout.log').write_text(run.stdout, encoding='utf-8')
(O / 'ROOT_CONFIG_OUTER.stderr.log').write_text(run.stderr, encoding='utf-8')
print(run.stdout[-5000:] + run.stderr[-1000:])
raise SystemExit(run.returncode)
