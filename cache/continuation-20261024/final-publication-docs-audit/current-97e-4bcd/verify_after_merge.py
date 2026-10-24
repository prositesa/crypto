from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
DOCS = {b'docs/HANDOFF.md', b'docs/spec/readme-answers.md'}


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=ROOT)


def main() -> None:
    ref = sys.argv[1] if len(sys.argv) > 1 else 'codex/phase4-integration'
    head = git('rev-parse', ref).decode().strip()
    expected = (HERE / 'PR9-non-doc-tree.txt').read_bytes()
    rows = git('ls-tree', '-r', head).splitlines()
    current = b'\n'.join(row for row in rows if row.split(b'\t', 1)[1] not in DOCS) + b'\n'
    if current != expected:
        raise SystemExit('STOP: a non-document tracked path/mode/blob differs from source97e')
    parents = ('97e636807182ccfc19058232b848c98509e4faf6', '4bcd19ced51945ddae461eb38c4cd316b3a4ccdf')
    for ancestor in parents:
        subprocess.run(['git', '-c', 'core.fsmonitor=false', 'merge-base', '--is-ancestor', ancestor, head],
                       cwd=ROOT, check=True)
    print(json.dumps({'status': 'PASS_READ_ONLY_POST_MERGE_SOURCE_AND_HISTORY', 'head': head,
                      'both_parents_included': list(parents), 'non_document_count': len(current.splitlines()),
                      'non_document_tree_sha256': hashlib.sha256(current).hexdigest(),
                      'no_source_tests_repeated': True, 'no_git_mutations': True}, indent=2))


if __name__ == '__main__':
    main()
