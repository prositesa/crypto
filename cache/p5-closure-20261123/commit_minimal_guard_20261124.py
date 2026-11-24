"""Keep only the actual missing-registration control, honoring the oracle guard."""
from pathlib import Path
import ast
import importlib.util
import json
import subprocess

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
area = root / '.cache/p5-closure-20261123/legacy-guard-collection-20261124'
result = json.loads((canon / '.cache/integration/qualifications/P5-GUARD-CONSTRUCTOR-d3c8-B-20261124/result.json').read_text())
assert result['status'] == 'PREGATE_RED' and result['leg_launched'] is False and result['worktree_removed']
(area / 'pregate-refusal-d3c8.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')

def module(name, p):
    spec = importlib.util.spec_from_file_location(name, p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

guard = module('guard', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
path = 'tests/unit/risk/test_paper_guard_source.py'
prior = guard.runner(['git', '-C', str(root), 'show', 'd3c885d61ac19ace707ea96a0829f656cdf717a7:' + path]).stdout
actual = (root / path).read_bytes()
assert prior.replace(b'    assert world.repo._paper_guards[RiskBook.PAPER] is fixed\n', b'') == actual
ast.parse(actual)
old = guard.runner(['git', '-C', str(root), 'show', '77a9d7ce9aa6a73693b261b878c0c4d6d880d612:' + path]).stdout
assert old.replace(b'    with pytest.raises(TypeError):\n        guard.PaperGuardOwner(world.repo, RiskBook.PAPER)',
                   b'    unregistered = guard.PaperGuardOwner(world.repo, RiskBook.PAPER)\n    with pytest.raises(guard.PaperGuardUnavailable, match="no registration"):\n        unregistered.capture()') == actual
logs = []
for action in (['check'], ['format', '--check', '--diff']):
    argv = [str(canon / '.venv/Scripts/ruff.exe'), *action, '--no-cache', '--stdin-filename', path, '-']
    run = subprocess.run(argv, input=actual, cwd=root, capture_output=True)
    logs.append(dict(argv=argv, exit=run.returncode, stdout=run.stdout.decode(), stderr=run.stderr.decode()))
    (area / 'minimal-ruff-static.json').write_text(json.dumps(logs, indent=2) + '\n', encoding='utf-8')
    run.check_returncode()

path = root / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
lines = text.splitlines(keepends=True)
index, = [i for i, line in enumerate(lines) if line.startswith('- **P5-LEGACY-GUARD-COLLECTION-20261124 / Root01a20925 / win-naji:**')]
lines[index] = ('- **P5-LEGACY-GUARD-COLLECTION-20261124 / Root01a20925 / win-naji:** Original77a9 full affected B collected71:70PASS/1RED2.10s, stale constructor TypeError505c/archivebb499859 clean/removed. Real unregistered.capture refusal replaces only that obsolete expectation. d3c8 complete pregate then refused an unnecessary NEW extra owner-map expected-value assertion as subject-derived RiskBook.PAPER oracle at249; no runtime launched, archive8b3fe10b/clean/removed. Remove ONLY that added redundant assertion, preserving original root identity/public no-authority, all old assertions and new actual missing-registration refusal. Exact source against77a9 is solely two-old-lines to three-new-lines, other38 definitions held. Ruff-stdin/format GREEN; prior freshMypy and all other d3 pre-gate findings reused, next official full affected B required. No oracle waiver/alias/pin exemption/product change/native; Core/P6 scopes separate, all18phase exitsOPEN.\n')
path.write_text(''.join(lines), encoding='utf-8', newline='\n')
path = root / 'docs/spec/mistakes-ledger.md'
text = path.read_text(encoding='utf-8')
text += ('\n\n### 2026-11-24 Keep the missing-registration regression focused\n\nThe actual d3c8 full pre-gate correctly refused the newly added redundant owner-map expected-value assertion using subject RiskBook.PAPER (test249); no Linux runtime launched, clean unchanged archive8b3fe10b preserved and owned freeze removed. The regression already retains the original unchanged root/public no-authority assertions and actual unregistered.capture refusal. Root removed only its extra assertion, without an alias, oracle exemption, tool change or alteration to any original financial guard. Source versus77a9 is now exactly old constructor TypeError to actual missing-registration read refusal, every other assertion held. Lesson: keep a regression on its actual externally meaningful failure boundary and reuse existing independent assertions; do not add a redundant subject-derived oracle.\n')
path.write_text(text, encoding='utf-8', newline='\n')
commit = module('commit', canon / '_wf/codex-01a20b61/checked_commit.py')
commit.pipeline(root, 'test: keep guard regression at missing-registration boundary',
    ['tests/unit/risk/test_paper_guard_source.py', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'],
    'HEAD:claude/p5-path-merge', guard.runner, expected_head='d3c885d61ac19ace707ea96a0829f656cdf717a7')
print(json.dumps(dict(status='CLEAN_PUSHED', head=guard.git(root, 'rev-parse', 'HEAD'))))
