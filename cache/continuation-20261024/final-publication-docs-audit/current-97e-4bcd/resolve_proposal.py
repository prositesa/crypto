from __future__ import annotations

import difflib
import hashlib
import json
import runpy
from pathlib import Path

P = Path(__file__).resolve().parent
_helpers = runpy.run_path(str(P / 'inspect_blocks.py'))
blocks, sections = _helpers['blocks'], _helpers['sections']


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def location(text: str, needle: str) -> dict:
    found = text.find(needle)
    if found < 0:
        raise ValueError('missing preserved block: ' + needle.splitlines()[0])
    if text.find(needle, found + 1) >= 0:
        raise ValueError('duplicated preserved block: ' + needle.splitlines()[0])
    return {'start_line': text.count('\n', 0, found) + 1,
            'end_line': text.count('\n', 0, found + len(needle.rstrip('\n'))) + 1,
            'sha256': sha(needle.encode())}


def main() -> None:
    info = json.loads((P / 'inspection.json').read_text(encoding='utf-8'))
    auto = (P / 'automerge-HANDOFF.md').read_text(encoding='utf-8')
    conflicts = sections(auto)
    ours, theirs = blocks(conflicts[1]['ours']), blocks(conflicts[1]['theirs'])
    # A stable union preserves each parent's ordering, sharing the six common headings.
    # Canonical versions 0/2 add only explicit PR9 checkpoint identities.
    order = [('canonical', i) for i in range(9)]
    order += [('PR9', i) for i in range(4, 9)]
    order += [('canonical', i) for i in range(9, 14)]
    order += [('PR9', 9), ('canonical', 14), ('canonical', 15), ('PR9', 10), ('PR9', 11),
              ('canonical', 16), ('canonical', 17), ('PR9', 14), ('PR9', 15)]
    selected = [(role, index, (ours if role == 'PR9' else theirs)[index]) for role, index in order]
    headings = [text.splitlines()[0] for _, _, text in selected]
    if len(headings) != len(set(headings)):
        raise ValueError('duplicate Now heading')
    now = ''.join(text for _, _, text in selected)
    replacements = [conflicts[0]['theirs'], now, conflicts[2]['theirs'], conflicts[3]['theirs']]
    lines = auto.splitlines(keepends=True)
    for conflict, replacement in reversed(list(zip(conflicts, replacements, strict=True))):
        lines[conflict['start_line'] - 1:conflict['end_line']] = [replacement]
    resolved = ''.join(lines)
    if any(marker in resolved for marker in ('<<<<<<< PR9', '||||||| BASE', '>>>>>>> CANONICAL')):
        raise ValueError('unresolved marker')
    dest = P / 'proposed-HANDOFF.md'
    dest.write_bytes(resolved.encode())
    canonical_readme = (P / 'canonical-readme-answers.md').read_bytes()
    (P / 'proposed-readme-answers.md').write_bytes(canonical_readme)
    now_mappings = []
    for role, source_blocks, snapshot in [
            ('PR9', ours, 'PR9-HANDOFF.md'), ('canonical', theirs, 'canonical-HANDOFF.md')]:
        source_text = (P / snapshot).read_text(encoding='utf-8')
        for index, text in enumerate(source_blocks):
            same = next(t for _, _, t in selected if t.splitlines()[0] == text.splitlines()[0])
            item = {'source': role, 'index': index, 'heading': text.splitlines()[0],
                    'source_location': location(source_text, text), 'proposed_location': location(resolved, same),
                    'disposition': 'EXACT_ONCE' if same == text else 'CANONICAL_CHECKPOINT_ENRICHMENT',
                    'source_sha256': sha(text.encode()), 'resolved_sha256': sha(same.encode())}
            if same != text:
                # Only the two documented checkpoint additions are permissible.
                diff = ''.join(difflib.unified_diff(text.splitlines(True), same.splitlines(True)))
                item['exact_diff'] = diff
            now_mappings.append(item)
    all_canonical = (P / 'canonical-HANDOFF.md').read_text(encoding='utf-8')
    kimi_blocks = [b for b in blocks(all_canonical) if b.startswith('- 2026-10-24, Kimi Code session kimi-p6')]
    # Only blocks wholly inside Now (before the next section) are relevant here.
    now_start = all_canonical.index('## Now (')
    now_end = all_canonical.find('\n## ', now_start + 1)
    kimi_blocks = [b for b in blocks(all_canonical[now_start:now_end]) if b.startswith('- 2026-10-24, Kimi Code session kimi-p6')]
    kimi = [{'heading': b.splitlines()[0], 'source': location(all_canonical, b),
             'proposed': location(resolved, b)} for b in kimi_blocks]
    readme_text = canonical_readme.decode('utf-8')
    base_readme = (P / 'base-readme-answers.md').read_text(encoding='utf-8')
    if not readme_text.startswith(base_readme):
        raise ValueError('canonical readme changed old decision text')
    suffix = readme_text[len(base_readme):]
    header_lines = [(i, l) for i, l in enumerate(suffix.splitlines(keepends=True)) if l.startswith(('## ', '### '))]
    decisions = []
    suffix_lines = suffix.splitlines(keepends=True)
    for pos, (start, header) in enumerate(header_lines):
        end = header_lines[pos + 1][0] if pos + 1 < len(header_lines) else len(suffix_lines)
        text = ''.join(suffix_lines[start:end]).rstrip('\n')
        decisions.append({'heading': header.strip(), 'canonical_and_proposed': location(readme_text, text)})
    original_cancel = (P / 'PR9-readme-answers.md').read_text(encoding='utf-8')[len(base_readme):].strip()
    cancel_location = location(readme_text, original_cancel)
    artifacts = []
    for path in ('docs/HANDOFF.md', 'docs/spec/readme-answers.md'):
        stem = Path(path).name
        old = (P / ('PR9-' + stem)).read_text(encoding='utf-8')
        proposed = (P / ('proposed-' + stem)).read_text(encoding='utf-8')
        patch = ''.join(difflib.unified_diff(old.splitlines(True), proposed.splitlines(True),
                                            fromfile='a/' + path, tofile='b/' + path))
        patch_path = P / ('proposed-' + stem + '.patch')
        patch_path.write_text(patch, encoding='utf-8')
        artifacts.append({'file': path, 'proposed_path': str(P / ('proposed-' + stem)),
                          'proposed_sha256': sha(proposed.encode()), 'patch': str(patch_path),
                          'patch_sha256': sha(patch.encode())})
    board_start = resolved.index('## Work board (')
    board = resolved[board_start:]
    provider_rows = [line for line in all_canonical.splitlines() if line.startswith((
        '| Phase 6 ChatGPT (codex_cli)', '| B13 Grok (grok_cli)'))]
    board_mapping = [{'task': row.split('|')[1].strip(), 'canonical_location': location(all_canonical, row),
                      'proposed_location': location(resolved, row)} for row in provider_rows]
    meter_rows = [line for line in board.splitlines() if line.startswith((
        '| R12 whole-run charged-weight metric |', '| P4 R12 whole-run weight meter |'))]
    if len(meter_rows) != 1:
        raise ValueError('duplicate lifetime metric task row')
    receipt = {'status': 'CLOSED_CACHE_ONLY_DOCUMENTATION_MERGE_PROPOSAL',
               'refs': info['refs'], 'merge_base': info['merge_base'],
               'incoming_paths': info['incoming'], 'incoming_commits': len(info['commits']),
               'incoming_non_doc_tree_identical_to_base': info['incoming_non_doc_tree_identical_to_base'],
               'expected_post_merge_non_doc_tree': info['non_doc_trees']['PR9'],
               'source_gate_binding': '97e all 1277 non-document tracked tree entries must remain mode/blob/name exact after the ordinary merge',
               'conflict_resolutions': [
                   {'file': 'docs/HANDOFF.md', 'conflict': 1, 'choice': 'Canonical current Arabic summary; common older summary once. PR9 stale first summary is superseded.'},
                   {'file': 'docs/HANDOFF.md', 'conflict': 2, 'choice': 'Stable union of unique Now checkpoint blocks, both parent orders preserved; six shared headings once, canonical two checkpoint enrichments retained.',
                    'PR9_blocks': len(ours), 'canonical_blocks': len(theirs), 'unique_proposed_blocks': len(selected), 'shared_headings_once': 6},
                   {'file': 'docs/HANDOFF.md', 'conflict': 3, 'choice': 'Canonical two Kimi provider work-board rows restored byte-exact; no duplicate deleted old slice1 row.'},
                   {'file': 'docs/HANDOFF.md', 'conflict': 4, 'choice': 'Canonical board rows chosen once. Current detailed PR9 clock/lifetime/claim context is preserved in unique Now checkpoints, not duplicated board aliases. Root must refresh active statuses after merge.'},
                   {'file': 'docs/spec/readme-answers.md', 'conflict': 1, 'choice': 'Canonical full file byte-exact: common old decisions unchanged, four new canonical decision blocks plus identical human natural-completion decision once.'},
               ],
               'now_block_mapping': now_mappings, 'kimi_now_mapping': kimi,
               'kimi_board_mapping': board_mapping, 'user_decisions': decisions,
               'PR9_human_cancellation_decision_retained_once': cancel_location,
               'artifacts': artifacts,
               'no_git_mutations': True, 'no_tracked_writes': True, 'no_tests_repeated': True,
               'no_credential_or_transcript_reads': True,
               'limitations': ['Proposal retains historical checkpoint snapshots with their old running statuses; root supplied latest post-merge status is a separate cache-only draft.',
                               'No merge has run. After root ordinary merge/resolution, verify all non-doc entries against PR9 tree receipt; latest moving refs must be checked before action.',
                               'No new source-gate or phase-completion acceptance is inferred from this documentation-only proposal.']}
    out = P / 'resolution-receipt.json'
    out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out.read_bytes()),
                      'unique_now_blocks': len(selected), 'kimi_now_blocks': len(kimi),
                      'decision_blocks': len(decisions), 'artifacts': artifacts}, indent=2))


if __name__ == '__main__':
    main()
