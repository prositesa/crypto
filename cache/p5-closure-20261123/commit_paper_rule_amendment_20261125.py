from pathlib import Path
import importlib.util
import json
R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
def mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj
g = mod('paper_rule_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = mod('paper_rule_commit', C / '_wf/codex-01a20b61/checked_commit.py')
before = '3a74dbd04dbd3606acb62070c2f79ddd0c702fd7'
assert g.git(R, 'rev-parse', 'HEAD') == before
assert g.git(R, 'diff', '--name-only').splitlines() == ['docs/spec/RULES-PRECEDENCE.md']
c.pipeline(R, 'docs: reconcile PAPER local operating evidence precedence', ['docs/spec/RULES-PRECEDENCE.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=before)
head = g.git(R, 'rev-parse', 'HEAD')
p = C / '.cache/integration/p5-continuity-20261124/current-v7.json'
v = json.loads(p.read_text())
assert v['p5_root_head'] == before
v['p5_root_head'] = head
v['p5_carrier_pr']['head'] = head
p.write_text(json.dumps(v, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'head': head, 'code_unchanged': True}))
