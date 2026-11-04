from pathlib import Path
import json
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
folder = root / '.cache/p6-full-closure'
cache_kind = sys.argv[2] if len(sys.argv) == 3 else 'bytecode'
assert cache_kind in {'bytecode', 'type-cache'}
local_name = 'old-bytecode-cleanup-20261104.json' if cache_kind == 'bytecode' else 'old-type-cache-cleanup-20261104.json'
local = json.loads((folder / local_name).read_text(encoding='utf-8'))
if cache_kind == 'type-cache':
    flat = [row for group in local['directories'] for row in group['files']]
    removed = [row['path'] for group in local['directories'] if group['path'] in local['removed'] for row in group['files']]
    local = {**local, 'paths': flat, 'removed': removed}
assert local['local_deleted'] and len(local['removed']) == local['files']
report = folder / ('remote-old-bytecode-cleanup-20261104.json' if cache_kind == 'bytecode' else 'remote-old-type-cache-cleanup-20261104.json')

def git(*args, stdin=None):
    return subprocess.check_output(['git', *args], cwd=root, input=stdin)

if sys.argv[1] == 'plan':
    assert not report.exists()
    parent = git('ls-remote', 'origin', 'refs/heads/sync-state').decode().split()[0]
    git('cat-file', '-e', parent + '^{commit}')
    expected = {'cache/' + row['path']: row for row in local['paths']}
    rows, different = [], []
    prefixes = sorted({Path(path).parent.as_posix() for path in expected})
    for raw in git('ls-tree', '-rlz', parent, '--', *prefixes).split(b'\0'):
        if not raw:
            continue
        fields, name = raw.split(b'\t', 1)
        mode, kind, oid, size = fields.decode('ascii').split()
        path = name.decode('utf-8')
        if path not in expected:
            continue
        assert kind == 'blob' and mode in {'100644', '100755'}
        if oid != expected[path]['git_oid']:
            different.append(path)
        else:
            rows.append({'path': path, 'mode': mode, 'oid': oid, 'bytes': int(size)})
    doc = {'state': 'PLANNED_EXACT_OLD_GENERATED_CACHE_DELETION', 'kind': cache_kind, 'remote_parent': parent, 'paths': rows, 'files': len(rows), 'bytes': sum(row['bytes'] for row in rows), 'different_remote_versions_KEPT': different, 'absent_remote': len(expected) - len(rows) - len(different), 'remote_deleted': False}
    report.write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
elif sys.argv[1] == 'apply':
    doc = json.loads(report.read_text(encoding='utf-8'))
    assert doc['state'] == 'PLANNED_EXACT_OLD_GENERATED_CACHE_DELETION' and doc['kind'] == cache_kind and not doc['remote_deleted'] and doc['files'] > 0
    parent = doc['remote_parent']
    assert git('ls-remote', 'origin', 'refs/heads/sync-state').decode().split()[0] == parent, 'Concurrent state publish; replan, never force'
    expected = {row['path']: (row['mode'], row['oid']) for row in doc['paths']}
    assert all(path.removeprefix('cache/') in local['removed'] and not (root / '.cache' / path.removeprefix('cache/')).exists() for path in expected)

    def edit(tree, paths, base=''):
        entries, removed = [], set()
        for raw in git('ls-tree', '-z', tree).split(b'\0'):
            if not raw:
                continue
            fields, name = raw.split(b'\t', 1)
            mode, kind, oid = fields.decode('ascii').split()
            text = name.decode('utf-8')
            if text in paths:
                assert kind == 'blob' and (mode, oid) == expected[base + text]
                removed.add(text)
                continue
            children = {path.split('/', 1)[1] for path in paths if path.startswith(text + '/')}
            if children:
                assert kind == 'tree'
                oid, empty = edit(oid, children, base + text + '/')
                removed.update(text + '/' + path for path in children)
                if empty:
                    continue
            entries.append(mode.encode() + b' ' + kind.encode() + b' ' + oid.encode() + b'\t' + name + b'\0')
        assert removed == paths
        return git('mktree', '-z', stdin=b''.join(entries)).decode().strip(), not entries

    tree, _ = edit(git('rev-parse', parent + '^{tree}').decode().strip(), set(expected))
    changes = git('diff-tree', '--no-commit-id', '--name-status', '-r', parent, tree).decode().splitlines()
    assert {line.split('\t', 1)[1] for line in changes} == set(expected)
    assert all(line.startswith('D\t') for line in changes)
    commit = git('commit-tree', tree, '-p', parent, '-m', 'cleanup: remove verified old regenerable ' + cache_kind + ' caches').decode().strip()
    doc.update(local_commit=commit, tree=tree, verified_deletions=len(changes))
    report.write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
    subprocess.run(['git', 'push', 'origin', commit + ':refs/heads/sync-state'], cwd=root, check=True)
    remote = git('ls-remote', 'origin', 'refs/heads/sync-state').decode().split()[0]
    if remote != commit:
        subprocess.run(['git', 'fetch', 'origin', 'sync-state'], cwd=root, check=True)
        subprocess.run(['git', 'merge-base', '--is-ancestor', commit, remote], cwd=root, check=True)
    prefixes = sorted({Path(path).parent.as_posix() for path in expected})
    remaining = set(git('ls-tree', '-r', '--name-only', remote, '--', *prefixes).decode().splitlines())
    assert not set(expected).intersection(remaining)
    assert git('rev-list', '--parents', '-n', '1', commit).decode().split()[1:] == [parent]
    doc.update(state='VERIFIED_REMOTE_OLD_GENERATED_CACHE_DELETED', remote_deleted=True, verified_remote_head=remote, history_preserved=True)
    report.write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
else:
    raise ValueError('plan or apply')
print(json.dumps({key: doc[key] for key in ('state', 'files', 'bytes', 'remote_deleted')}))
