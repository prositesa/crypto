from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
out = cache / 'r14-property-domains'
tree = root / '.claude/worktrees/codex-r14-properties'
receipt = json.loads((out / 'final-verification.json').read_text(encoding='utf-8'))
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
assert git('branch', '--show-current') == 'codex/r14-property-domains'
assert git('rev-parse', 'HEAD') == receipt['claim']
assert not git('diff', '--cached', '--name-only')
assert set(git('diff', '--name-only').splitlines()) == set(receipt['files_sha256'])
pins = {}
for name, pin in receipt['files_sha256'].items():
    raw = (tree / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == pin
    pins[name] = pin
    original = ast.parse(subprocess.check_output(['git', 'show', 'HEAD:' + name], cwd=tree))
    current = ast.parse(raw)
    names = {node.name: node for node in current.body if isinstance(node, ast.FunctionDef)}
    for node in original.body:
        if not isinstance(node, ast.FunctionDef) or node.name not in receipt['nodes'][0] + receipt['nodes'][1] + receipt['nodes'][2]:
            continue
        original_asserts = [ast.dump(n, include_attributes=False) for n in ast.walk(node) if isinstance(n, ast.Assert)]
        current_asserts = [ast.dump(n, include_attributes=False) for n in ast.walk(names[node.name]) if isinstance(n, ast.Assert)]
        assert original_asserts == current_asserts
review = {'status': 'ROOT_INDEPENDENT_REVIEW_NO_FINDINGS', 'pins': pins,
          'checks': ['Read complete two-file diff and actual projected_quality consumer',
                     'Original assertion ASTs independently compared exactly',
                     'Ordered exact .1..1 multiplier pairs preserve interval without mirrored inputs',
                     'Exact USD40..100 headroom retains Fraction oracle',
                     'Disjoint first-bad partition consumes six actual critical aggregate inputs; literal GOOD_GLOBALS retains DEGRADED',
                     'No production, profiles, limits or other properties changed'],
          'acceptance': 'Native Linux 10000 per changed property pending; old33 campaigns not rerun'}
(out / 'root-independent-review.json').write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')
handoff = tree / 'docs/HANDOFF.md'
text = handoff.read_text(encoding='utf-8')
marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: R14 property-domain source frozen and independently
  reviewed on codex/r14-property-domains. ONLY3 existing generators in2testfiles broadened
  with meaningful consumed inputs: exact same .1..1 brake interval, USD40..100 headroom,
  six actual critical aggregate quality states. Original assertions identical; other62defs
  unchanged; no product/profile/limit edits. Exact3 gate-profile PASS500each/0fail/0invalid;
  Ruff/format/strictmypy2PASS. Positive controls observed, no vacuous rejection campaign.
  Original native64PASS and33x10000 retained; finite100/61/120 are not relabeled accepted.
  Evidence .cache/continuation-20261024/r14-property-domains/{final-verification,
  scope-and-oracle-audit,root-independent-review}.json. NEXT immutable archive then native
  Linux THOROUGH ONLY3 at10000each with exact current-Hypothesis statistics; no33/P5 repeat.
  Peer cross-review and full integrated acceptance remain pending; current source180 full
  gate runs separately without source mutation. Main changes only after user's PR merge.
'''
assert 'R14 property-domain source frozen and independently' not in text
handoff.write_text(text.replace(marker, marker + block, 1), encoding='utf-8', newline='\n')
message = out / 'source-commit-message.txt'
message.write_text('test(risk): broaden three finite property domains meaningfully\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *pins, 'docs/HANDOFF.md'], cwd=tree, check=True)
assert set(git('diff', '--cached', '--name-only').splitlines()) == {*pins, 'docs/HANDOFF.md'}
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
head = git('rev-parse', 'HEAD')
for name, pin in pins.items():
    assert hashlib.sha256(subprocess.check_output(['git', 'show', head + ':' + name], cwd=tree)).hexdigest() == pin
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'codex/r14-property-domains'], cwd=tree, check=True)
result = {'head': head, 'branch': git('branch', '--show-current'), 'source_pins': pins,
          'root_review_sha256': hashlib.sha256((out / 'root-independent-review.json').read_bytes()).hexdigest()}
(out / 'source-commit.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result), flush=True)
