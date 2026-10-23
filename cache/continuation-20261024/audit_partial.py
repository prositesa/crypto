from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
old = root / '.claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152'
reports = []
for name, base, candidate in [
    ('H1', old / 'hard/base', old / 'hard/H1/tree'),
    ('H2', old / 'hard/base', old / 'hard/H2/tree'),
    ('H3', old / 'hard/base', old / 'hard/H3/tree'),
    ('KR1', old / 'kr1/base', old / 'kr1/tree'),
]:
    if not base.exists() or not candidate.exists():
        reports.append({'task': name, 'missing_base_or_tree': True})
        continue
    paths = set()
    for tree in (base, candidate):
        for folder in ('src', 'tests'):
            paths.update(p.relative_to(tree).as_posix() for p in (tree / folder).rglob('*')
                         if p.is_file() and p.suffix in {'.py', '.json', '.toml', '.md'}
                         and '__pycache__' not in p.parts)
    changes = []
    for relative in sorted(paths):
        before, after = base / relative, candidate / relative
        left = before.read_bytes() if before.exists() else None
        right = after.read_bytes() if after.exists() else None
        if left == right:
            continue
        changes.append({'path': relative, 'base_sha256': None if left is None else hashlib.sha256(left).hexdigest(),
                        'candidate_sha256': None if right is None else hashlib.sha256(right).hexdigest(),
                        'base_bytes': None if left is None else len(left),
                        'candidate_bytes': None if right is None else len(right)})
    reports.append({'task': name, 'base': str(base), 'tree': str(candidate), 'changes': changes,
                    'note': 'Read-only inventory only; partial artifacts are not accepted or applied.'})
out = root / '.cache/continuation-20261024/partial-work-inventory.json'
out.write_text(json.dumps(reports, indent=2) + '\n', encoding='utf-8')
for report in reports:
    print(json.dumps({'task': report['task'], 'missing': report.get('missing_base_or_tree', False),
                      'changed_paths': [x['path'] for x in report.get('changes', [])]}), flush=True)
