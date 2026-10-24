from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
OUT = Path(__file__).resolve().parent
DOCS = ('docs/HANDOFF.md', 'docs/spec/readme-answers.md')


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=ROOT)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    refs = {name: git('rev-parse', name).decode().strip() for name in (
        'claude/project-status-remaining-dd262f', 'origin/claude/project-status-remaining-dd262f',
        'codex/phase4-integration', 'origin/codex/phase4-integration',
    )}
    theirs = refs['claude/project-status-remaining-dd262f']
    ours = refs['codex/phase4-integration']
    base = git('merge-base', theirs, ours).decode().strip()
    snapshots = {}
    merges = {}
    for path in DOCS:
        stem = Path(path).name
        files = {}
        snapshots[path] = {}
        for role, ref in [('base', base), ('PR9', ours), ('canonical', theirs)]:
            raw = git('show', f'{ref}:{path}')
            dest = OUT / f'{role}-{stem}'
            dest.write_bytes(raw)
            files[role] = dest
            snapshots[path][role] = {'ref': ref, 'sha256': sha(raw), 'lines': len(raw.splitlines()), 'snapshot': str(dest)}
        proc = subprocess.run(['git', 'merge-file', '-p', '--diff3', '-L', 'PR9', '-L', 'BASE', '-L', 'CANONICAL',
                               str(files['PR9']), str(files['base']), str(files['canonical'])],
                              cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        dest = OUT / f'automerge-{stem}'
        dest.write_bytes(proc.stdout)
        conflicts = []
        start = None
        for number, line in enumerate(proc.stdout.decode('utf-8').splitlines(), 1):
            if line.startswith('<<<<<<< '):
                start = number
            elif line.startswith('>>>>>>> '):
                conflicts.append({'start_line': start, 'end_line': number})
        merges[path] = {'exit_code': proc.returncode, 'stderr': proc.stderr.decode(), 'sha256': sha(proc.stdout),
                        'path': str(dest), 'conflicts': conflicts}
    patches = {}
    for role, ref in [('canonical', theirs), ('PR9', ours)]:
        raw = git('diff', '--no-ext-diff', '--unified=3', base, ref, '--', *DOCS)
        dest = OUT / f'{role}-since-base.patch'
        dest.write_bytes(raw)
        patches[role] = {'path': str(dest), 'sha256': sha(raw)}
    incoming = git('diff', '--name-status', base, theirs).decode().splitlines()
    commits = git('log', '--format=%H%x09%s', f'{base}..{theirs}').decode().splitlines()
    commit_files = []
    for row in commits:
        commit, subject = row.split('\t', 1)
        commit_files.append({'commit': commit, 'subject': subject,
                             'files': git('diff-tree', '--no-commit-id', '--name-only', '-r', commit).decode().splitlines()})
    treepins = {}
    for role, ref in [('base', base), ('PR9', ours), ('canonical', theirs)]:
        tree = git('ls-tree', '-r', ref).splitlines()
        filtered = [line for line in tree if line.split(b'\t', 1)[1].decode() not in DOCS]
        raw = b'\n'.join(filtered) + b'\n'
        dest = OUT / f'{role}-non-doc-tree.txt'
        dest.write_bytes(raw)
        treepins[role] = {'count': len(filtered), 'sha256': sha(raw), 'path': str(dest)}
    receipt = {'status': 'READ_ONLY_SNAPSHOTS_PREPARED_RESOLUTION_PENDING', 'refs': refs, 'merge_base': base,
               'incoming': incoming, 'commits': commit_files, 'snapshots': snapshots, 'merge_file_cache_only': merges,
               'patches': patches, 'non_doc_trees': treepins,
               'incoming_non_doc_tree_identical_to_base': treepins['base']['sha256'] == treepins['canonical']['sha256'],
               'no_git_mutations': True, 'no_tracked_writes': True}
    dest = OUT / 'inspection.json'
    dest.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'receipt': str(dest), 'sha256': sha(dest.read_bytes()), 'incoming': incoming,
                      'merges': merges, 'non_doc_trees': treepins}, indent=2))


if __name__ == '__main__':
    main()
