from pathlib import Path
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/current-main-merge-20261125')
spec = importlib.util.spec_from_file_location('main_merge_checked_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
head, main = g.git(ROOT, 'rev-parse', 'HEAD'), g.git(ROOT, 'rev-parse', 'origin/main')
assert head == '90c4ca4ca83561116a3f87c6b8baf5cbf0675bd0'
assert main == 'ab9d564719bd27534b660b7f471bd14ee62877c9'
assert not g.git(ROOT, 'status', '--porcelain')
OUT.mkdir(exist_ok=False)
result = g.runner(['git', '-C', str(ROOT), 'merge-tree', '--write-tree', '--name-only', '--messages', head, main], check=False)
(OUT / 'merge-tree.stdout.txt').write_bytes(result.stdout)
(OUT / 'merge-tree.stderr.txt').write_bytes(result.stderr)
assert result.returncode in (0, 1)
lines = result.stdout.decode('utf-8').splitlines()
tree = lines[0]
diff = g.runner(['git', '-C', str(ROOT), 'diff', '--name-only', head, tree, '--', 'src', 'tests', 'scripts'])
(OUT / 'predicted-code-change-paths.txt').write_bytes(diff.stdout)
value = {'head':head, 'main':main, 'exit':result.returncode, 'predicted_tree':tree, 'code_change_paths':diff.stdout.decode('utf-8').splitlines(), 'working_tree_unchanged':not g.git(ROOT, 'status', '--porcelain'), 'pr':216}
(OUT / 'measurement.json').write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
print(json.dumps(value))
print('\n'.join(lines[1:]))
