from pathlib import Path
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/current-main-merge-20261125')
spec = importlib.util.spec_from_file_location('actual_main_checked_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
measurement = json.loads((OUT / 'measurement.json').read_text())
head, main = measurement['head'], measurement['main']
assert g.git(ROOT, 'rev-parse', 'HEAD') == head and not g.git(ROOT, 'status', '--porcelain')
paths = ['docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md', 'docs/spec/readme-answers.md']
for path in paths:
    for side, revision in (('ours', head), ('main', main)):
        target = OUT / (side + '-' + Path(path).name)
        assert not target.exists()
        target.write_bytes(g.runner(['git', '-C', str(ROOT), 'show', revision + ':' + path]).stdout)
result = g.runner(['git', '-C', str(ROOT), 'merge', '--no-commit', '--no-ff', main], check=False)
(OUT / 'merge.stdout.txt').write_bytes(result.stdout)
(OUT / 'merge.stderr.txt').write_bytes(result.stderr)
assert result.returncode == 1
assert g.git(ROOT, 'rev-parse', 'MERGE_HEAD') == main
unmerged = g.git(ROOT, 'diff', '--name-only', '--diff-filter=U').splitlines()
assert unmerged == sorted(paths), unmerged
assert not g.git(ROOT, 'diff', '--cached', '--name-only', head, '--', 'src', 'tests', 'scripts')
assert not g.git(ROOT, 'diff', '--name-only', '--', 'src', 'tests', 'scripts')
(OUT / 'actual-unmerged.json').write_text(json.dumps({'head':head, 'main':main, 'paths':unmerged, 'code_changes':False}, indent=2) + '\n', encoding='utf-8')
ours = (OUT / 'ours-HANDOFF.md').read_text(encoding='utf-8').splitlines()
theirs = set((OUT / 'main-HANDOFF.md').read_text(encoding='utf-8').splitlines())
print(json.dumps({'unmerged':unmerged, 'code_changes':False, 'root_only_handoff_entries':[row for row in ours if row not in theirs and row.startswith(('- **', '| '))]}))
for path in paths[1:]:
    text = (ROOT / path).read_text(encoding='utf-8')
    chunks = text.split('<<<<<<< HEAD\n')[1:]
    print(json.dumps({'path':path, 'conflict_chunks':len(chunks), 'chunk_lengths':[len(c.split('>>>>>>>',1)[0]) for c in chunks]}))
