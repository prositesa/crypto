from pathlib import Path
from collections import Counter
import hashlib
import json

area = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/merge-proposal-5281d5')
metadata = json.loads((area / 'result.json').read_text())
opening = '<<<<<<< ' + metadata['head']
closing = '>>>>>>> ' + metadata['main']
result = {}
proposals = {}
for relative, declared in metadata['files'].items():
    text = (area / relative).read_text()
    state = 'outside'
    blocks = []
    output = []
    for line in text.splitlines(keepends=True):
        stripped = line.rstrip('\r\n')
        if stripped == opening:
            assert state == 'outside', 'Nested or reordered opening'
            state = 'root'
            blocks.append(dict(root=[], main=[]))
        elif stripped == '=======':
            assert state == 'root', 'Separator outside an actual conflict'
            state = 'main'
        elif stripped == closing:
            assert state == 'main', 'Reordered closing'
            state = 'outside'
            # The ledger's new table rows stay before the appended prose lessons.
            order = ('main', 'root') if relative == 'docs/spec/mistakes-ledger.md' else ('root', 'main')
            for side in order:
                output.extend(blocks[-1][side])
        elif state != 'outside':
            blocks[-1][state].append(line)
        else:
            output.append(line)
    assert state == 'outside' and len(blocks) == declared['conflicts']
    result[relative] = blocks
    # The documentation courier copied identical P5 rows to main; retain one copy.
    seen = set()
    unique = []
    duplicates = []
    for line in output:
        eligible = relative == 'docs/HANDOFF.md' and line.startswith(('- **P5-', '| P5-', '| Phase5 full closure |'))
        if eligible and line in seen:
            duplicates.append(line)
            continue
        unique.append(line)
        if eligible:
            seen.add(line)
    assert Counter(output) == Counter(unique) + Counter(duplicates)
    candidate = ''.join(unique)
    assert not any(line.startswith(('<<<<<<< ', '>>>>>>> ')) or line.rstrip('\r\n') == '=======' for line in candidate.splitlines(keepends=True))
    target = area / 'resolved-preview' / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    data = candidate.encode('utf-8')
    assert not target.exists() or target.read_bytes() == data
    target.write_bytes(data)
    proposals[relative] = dict(sha256=hashlib.sha256(data).hexdigest(), removed_only_identical_P5_lines=len(duplicates), all_other_nonmarker_lines_preserved=True)
(area / 'strict-conflict-blocks.json').write_text(json.dumps(result, indent=2) + '\n')
(area / 'resolved-preview.json').write_text(json.dumps(dict(head=metadata['head'], main=metadata['main'], applied=False, qualifying=False, files=proposals), indent=2) + '\n')
wrong = area / 'conflict-outline.json'
if wrong.exists():
    erratum = dict(original_sha256=hashlib.sha256(wrong.read_bytes()).hexdigest(), status='REJECTED_EMPTY_SIDE_PARSER_OUTPUT', reason='The original substring parser skipped an empty conflict side; strict line-state parser and exact declared counts are authoritative.', replacement='strict-conflict-blocks.json', original_preserved=True)
    (area / 'CONFLICT_OUTLINE_ERRATUM.json').write_text(json.dumps(erratum, indent=2) + '\n')
print(json.dumps({name: [dict(root_lines=len(b['root']), main_lines=len(b['main']), root_first=next((x[:180] for x in b['root'] if x.strip()), ''), main_first=next((x[:180] for x in b['main'] if x.strip()), '')) for b in blocks] for name, blocks in result.items()}, ensure_ascii=False))
