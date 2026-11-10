from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/p5-quality-copy-baseline'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
N = Q / 'page-pin-repair-v1'
assert not N.exists()
N.mkdir()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, env=env)
assert git('rev-parse', 'HEAD').decode().strip() == '0794a1afdccfb973d7445123ca0ab6c12e156059'
assert not git('status', '--porcelain', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
relative = 'tests/unit/service/test_native_paper_order_records.py'
path = F / relative
before = path.read_bytes()
text = before.decode('utf-8')
old = '(_SourceOperations, "_complete", 762, "PAGE_PUBLISH", 0)'
new = '(_SourceOperations, "_complete", 772, "PAGE_PUBLISH", 0)'
assert text.count(old) == 1 and new not in text
current_domain = (F / 'src/trader_domain/market_source.py').read_text(encoding='utf-8')
old_domain = git('show', '3deba0214e92b2cba11dc0805018d035a3f847c5:src/trader_domain/market_source.py').decode('utf-8')
def complete(source):
    kind = next(node for node in ast.parse(source).body if isinstance(node, ast.ClassDef) and node.name == '_SourceOperations')
    return next(node for node in kind.body if isinstance(node, ast.FunctionDef) and node.name == '_complete')
original, current = complete(old_domain), complete(current_domain)
assert original.lineno == 762 and current.lineno == 772
assert ast.dump(original, include_attributes=False) == ast.dump(current, include_attributes=False)
path.write_text(text.replace(old, new, 1), encoding='utf-8', newline='\n')
assert path.read_text(encoding='utf-8').replace(new, old, 1) == text
guard = R / '_wf/codex-01a187fc/page_source_pin_preflight.py'
checks = []
for name, w, expected in [('original3de', R / '.claude/worktrees/run-page-receipts-3de-pg', 0), ('unchanged389_WRONG_PIN_EXPECTED_REFUSAL', R / '.claude/worktrees/run-quality-389-paper1-arm', 2), ('repaired_current_author', F, 0)]:
    child = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(guard), str(w)], cwd=R, env=env, capture_output=True)
    (N / (name + '.stdout.log')).write_bytes(child.stdout)
    (N / (name + '.stderr.log')).write_bytes(child.stderr)
    assert child.returncode == expected, (name, child.returncode, child.stdout[:600], child.stderr[:600])
    checks.append({'name': name, 'exit': child.returncode, 'expected': expected, 'stdout_sha256': hashlib.sha256(child.stdout).hexdigest()})
proof = {'status': 'SOURCE_PIN_ONLY_NO_PRODUCT_OR_RUNTIME_CHANGE', 'original_complete_line': 762, 'current_complete_line': 772, 'whole_SourceOperations_complete_AST_exact_to3de': True, 'whole_observer_file_inverse_exact_after_one_literal': True, 'mask_event_callback_clock_deadline_data_unchanged': True, 'compile_only_no_product_import_guard_results': checks, 'guard_sha256': hashlib.sha256(guard.read_bytes()).hexdigest()}
(N / 'SOURCE_PROOF_BEFORE_STATIC.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
commands = [[str(R / '.venv/Scripts/ruff.exe'), 'check', relative], [str(R / '.venv/Scripts/ruff.exe'), 'format', '--check', relative], [str(R / '.venv/Scripts/python.exe'), '-I', '-B', '-X', 'utf8', '-m', 'mypy', relative]]
for index, command in enumerate(commands, 1):
    run = subprocess.run(command, cwd=F, env=env, capture_output=True)
    (N / f'STATIC{index}.stdout.log').write_bytes(run.stdout)
    (N / f'STATIC{index}.stderr.log').write_bytes(run.stderr)
    assert run.returncode == 0, (index, run.stdout[-1200:], run.stderr[-1200:])
hf = F / 'docs/HANDOFF.md'
raw_hf = hf.read_bytes()
lines = raw_hf.decode('utf-8').replace('\r\n', '\n').splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'Root01a187fc takes SAMEqualityauthorW' in line]
assert len(hits) == 1
lines[hits[0]] = 'ANSWER 2026-11-10 14:17 UTC TO ROOT: PAGEpin SourceFIXED exact762→772 ONLYtesthelperliteral; wholeSourceOperations._complete ASTexact3de andremaining6PAGEfunctions/producer identities valid, allmasks/events/callbacks/clock/deadlines/data held. Newcompile-onlyPAGE7guard original3dePASS/current389wrongpinREFUSE2/repairedSourcePASS beforeproductimports/native. ConfiguredRuff/format/Mypy3GREEN, sourceproof atquality-copy-v1/page-pin-repair-v1/SOURCE_PROOF_BEFORE_STATIC.json. Fourproduct+quality22sourcebytes unchanged389, actual22nativePASS retained; old389PAPER1FAIL/4b67 atobserverSourcepin preserved, no performanceclaim. RootcurrentdefaultPG→ONLYoriginalPAPERcase next; full5/6OPEN.\n'
hits = [i for i, line in enumerate(lines) if line.startswith('| P5 PRICE native target integration |')]
assert len(hits) == 1
lines[hits[0]] = '| P5 PRICE native target integration | Root01a187fc / win-naji | ExactPAGEpin762→772/wholeobserverinverse/source_completeASTheld; compile-onlyguard7 originalPASS/wrongREFUSE2/fixedPASS +STATIC3GREEN. Product4+quality22held389/native22PASS retained; newdefaultPG+ONEoriginalPAPERcasepending. Old1FAILfixturepin preserved, no performance/fullphasecredit. |\n'
assert hf.read_bytes() == raw_hf
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for filename, addition in [('AGENTS.md', '\n- When frozen PAGE observation uses literal code line pins, compile the seven original function Code objects without product imports before a native run and compare the declared pins. Moving an unchanged definition through added DATA still requires its observer pin to move; preserve masks/callbacks and the original failure.\n'), ('docs/spec/mistakes-ledger.md', '\n### 2026-11-10 Root: PAGE observer line pin lagged a DATA-only definition shift\n\nThe original PAPER target on quality389 stopped with PAGE_ORIGINAL_CODE_UNKNOWN: adding Quality DATA shifted unchanged SourceOperations._complete from762 to772 while its PAGE observer pin remained762. Native22 controls passed separately; no new performance/frontier was inferred from the failed target. Preserved actual4b67 receipt/raw. Fixed exactly one observer literal after proving the whole original function AST and observer inverse; no product/mask/callback/clock/deadline/data relaxation. Added frozen compile-only seven-function PAGE preflight before dispatch, with actual3de positive, unchanged389 expected refusal2 and repaired positive.\n')]:
    target = F / filename
    previous = target.read_text(encoding='utf-8')
    assert addition not in previous
    target.write_text(previous.rstrip() + '\n' + addition, encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', relative, 'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'], ['commit', '-m', 'Move PAGE observer pin with unchanged source definition'], ['push', 'origin', 'codex/p5-quality-copy-baseline']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, env=env, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
tree = git('rev-parse', 'HEAD^{tree}').decode().strip()
assert not git('status', '--porcelain', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
(N / 'SOURCE_COMMITTED.json').write_text(json.dumps({'head': head, 'tree': tree, 'static3': 'GREEN', 'proof': proof}, indent=2) + '\n', encoding='utf-8')
print('PAGE_PIN_FIXED_SOURCE', head, tree)
