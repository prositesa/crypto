from __future__ import annotations

import difflib
import json
from pathlib import Path

P = Path(__file__).resolve().parent


def sections(text: str) -> list[dict]:
    lines = text.splitlines(keepends=True)
    result = []
    i = 0
    while i < len(lines):
        if not lines[i].startswith('<<<<<<< '):
            i += 1
            continue
        start = i
        j = next(n for n in range(i + 1, len(lines)) if lines[n].startswith('||||||| '))
        k = next(n for n in range(j + 1, len(lines)) if lines[n].startswith('======='))
        end = next(n for n in range(k + 1, len(lines)) if lines[n].startswith('>>>>>>> '))
        result.append({'start_line': start + 1, 'end_line': end + 1,
                       'ours': ''.join(lines[start + 1:j]),
                       'base': ''.join(lines[j + 1:k]),
                       'theirs': ''.join(lines[k + 1:end])})
        i = end + 1
    return result


def blocks(text: str) -> list[str]:
    lines = text.splitlines(keepends=True)
    starts = [i for i, x in enumerate(lines) if x.startswith('- ')]
    return [''.join(lines[a:b]) for a, b in zip(starts, starts[1:] + [len(lines)])]


def main() -> None:
    conflicts = sections((P / 'automerge-HANDOFF.md').read_text(encoding='utf-8'))
    for i, conflict in enumerate(conflicts, 1):
        for role in ('ours', 'base', 'theirs'):
            (P / f'conflict-{i}-{role}.txt').write_text(conflict[role], encoding='utf-8')
    c = conflicts[1]
    ours, theirs = blocks(c['ours']), blocks(c['theirs'])
    rows = []
    for role, bb, other in [('PR9', ours, theirs), ('canonical', theirs, ours)]:
        for n, block in enumerate(bb):
            heading = block.splitlines()[0]
            candidates = [(j, b) for j, b in enumerate(other) if b.splitlines()[0] == heading]
            match = next(((j, b) for j, b in candidates if b == block), None)
            item = {'source': role, 'index': n, 'heading': heading, 'lines': len(block.splitlines()),
                    'status': 'EXACT_DUPLICATE' if match else 'SAME_HEADING_CHANGED' if candidates else 'UNIQUE',
                    'other_indexes': [j for j, b in candidates]}
            if candidates and not match:
                item['diff'] = ''.join(difflib.unified_diff(candidates[0][1].splitlines(True), block.splitlines(True)))
            rows.append(item)
    (P / 'now-conflict-blocks.json').write_text(json.dumps(rows, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    for item in rows:
        print(item['source'], item['index'], item['status'], item['lines'], item['heading'])
        if item.get('diff'):
            print(item['diff'])


if __name__ == '__main__':
    main()
