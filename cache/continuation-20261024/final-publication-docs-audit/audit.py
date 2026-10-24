"""Read-only Git/blob publication preflight. Writes only this cache receipt."""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).parent
CANON = '57d18db0a7269d3bd901597813de59f76115d548'
PR9 = 'dddaf3b50576d68acd9c160b73c90c92e42835b2'
BASE = 'dabab80f01698952d373bfe041487af26f8d5b23'


def git(*args):
    return subprocess.check_output(['git', '--no-optional-locks', *args], cwd=ROOT)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


assert git('merge-base', PR9, CANON).decode().strip() == BASE
incoming_paths = git('diff', '--name-only', BASE, CANON).decode().splitlines()
assert incoming_paths == ['docs/HANDOFF.md', 'docs/spec/readme-answers.md']
commits = git('log', '--reverse', '--format=%H%x09%s', f'{BASE}..{CANON}').decode().splitlines()
assert len(commits) == 12
per_commit = {}
for line in commits:
    commit, title = line.split('\t', 1)
    paths = git('diff-tree', '--no-commit-id', '--name-only', '-r', commit).decode().splitlines()
    assert set(paths) <= set(incoming_paths), (commit, paths)
    per_commit[commit] = {'title': title, 'paths': paths}
blobs = {}
raw = {}
for path in ['AGENTS.md', *incoming_paths]:
    raw[path] = {}
    for name, ref in [('base', BASE), ('canonical', CANON), ('PR9', PR9)]:
        content = git('show', f'{ref}:{path}')
        raw[path][name] = content
    blobs[path] = {
        'sha256': {name: sha(data) for name, data in raw[path].items()},
        'canonical_equals_PR9': raw[path]['canonical'] == raw[path]['PR9'],
        'canonical_equals_base': raw[path]['canonical'] == raw[path]['base'],
        'PR9_equals_base': raw[path]['PR9'] == raw[path]['base'],
        'canonical_worktree_matches_pinned_commit_at_read': (ROOT / path).read_bytes() == raw[path]['canonical'],
    }
assert blobs['AGENTS.md']['canonical_equals_PR9'] is True
assert blobs['AGENTS.md']['canonical_equals_base'] is True
readme = raw['docs/spec/readme-answers.md']
canon_text, pr_text = (readme[k].decode() for k in ('canonical', 'PR9'))
headings = [
    '## 2026-10-24 — Cancel the per-slice independent-review blocking rule',
    '## 2026-10-24 — Router captures run by the assistants, like every other router task',
    '## 2026-10-24 — Install all agreed AI providers on the router and hand him the sign-ins',
    '## 2026-10-24 — One dedicated account per provider, and the router status record',
]
blocks = []
for heading in headings:
    assert canon_text.count(heading) == 1
    begin = canon_text.index(heading)
    end = canon_text.find('\n## ', begin + len(heading))
    text = canon_text[begin:None if end < 0 else end]
    blocks.append({'heading': heading, 'canonical_start_line': canon_text[:begin].count('\n') + 1,
                   'block_sha256': sha(text.encode()), 'present_in_PR9': heading in pr_text,
                   'exact_block_present_in_PR9': text in pr_text})
shared_paths = sorted(set(incoming_paths) & set(git('diff', '--name-only', BASE, PR9).decode().splitlines()))
patch = git('diff', '--binary', BASE, CANON, '--', *incoming_paths)
patch_path = HERE / 'canonical57d18-incoming-docs.patch'
patch_path.write_bytes(patch)
pr_patch_path = HERE / 'PR9-doc-overlap.patch'
pr_patch_path.write_bytes(git('diff', '--unified=3', BASE, PR9, '--', *incoming_paths))
result = {
    'schema': 'phase4-final-canonical-docs-publication-preflight-v1',
    'status': 'CLOSED_READ_ONLY_INCOMING_DOCS_ONLY_HANDOFF_TEXT_CONFLICT_EXPECTED',
    'canonical_branch': 'claude/project-status-remaining-dd262f',
    'canonical_pinned_head': CANON, 'PR9_frozen_head': PR9, 'merge_base': BASE,
    'incoming_commit_count': len(commits), 'incoming_commits': per_commit,
    'incoming_changed_paths': incoming_paths,
    'incoming_numstat': git('diff', '--numstat', BASE, CANON).decode().splitlines(),
    'AGENTS_incoming_change': False, 'AGENTS_identical_all_three_snapshots': True,
    'blobs': blobs, 'decision_blocks': blocks,
    'both_branches_changed_paths': shared_paths,
    'decision_summaries': [
        'Per-slice peer blocking cancelled; one combined batch remains required before verified merge. Gates/mutations/phase acceptance not waived.',
        'Assistants may perform the specified router O2 captures through existing Windows OpenSSH path; service deploy remains sync-only and sign-in remains user-owned. No credential inspection or Phase4 deployment authority inferred.',
        'Agreed provider CLI installation/shared sign-in runbook is a separate Phase6/router decision; preserve Mistral/DeepSeek opt-in, Qwen exclusion and user sign-in boundaries.',
        'One dedicated account per vendor, existing C13 switch cadence and shared provider status record remain explicit. These are preserved canonical owner records, not independently re-verified router facts in this audit.',
    ],
    'HANDOFF_resolution_requirements': [
        'Preserve canonical Kimi Phase6 ownership/PR13, O2 capture findings, 2311 focused Linux pass record, six-provider installation/canary status, and latest Kimi dedicated-account re-login record from57d18.',
        'Preserve PR9 latest Phase4 source/gate/report checkpoint and exact current finalbatch/accepted-obligation facts; do not let older duplicate pending H4/KR12 rows override newer verified PR9 evidence.',
        'Both sides add at Arabic summary/Now and edit work-board rows. A textual conflict is expected, not executed or asserted as an observed Git merge conflict.',
    ],
    'merge_binding': {
        'ordinary_merge_incoming_is_docs_only': True,
        'production_test_config_changes_from_canonical_delta': [],
        'reason': 'The canonical side changed only the two named documentation paths since the actual common ancestor; ordinary three-way merge therefore has no incoming change to any PR9 production/test/config blob. Resolve documentation only; do not copy canonical source trees over PR9.',
        'post_merge_required_readback': 'Lead must verify actual merged non-document source/test/config blobs remain exact frozen ddd manifest; expected incoming documentation paths are the two listed here. Any later report/HANDOFF adoption is separately authorized docs metadata, not a new financial source run.',
        'not_an_executed_merge_or_gate_waiver': True,
    },
    'artifact_pins': {'canonical_incoming_patch': sha(patch_path.read_bytes()),
                      'PR9_overlap_patch': sha(pr_patch_path.read_bytes()),
                      'helper': sha(Path(__file__).read_bytes())},
    'current_branch_head_after_query': git('rev-parse', 'claude/project-status-remaining-dd262f').decode().strip(),
    'execution': {'read_only_Git_queries': True, 'merge_or_merge_tree': 0,
                  'checkout_branch_index_or_config_mutation': 0,
                  'tracked_files_edited': 0, 'tests': 0, 'network': 0, 'project_imports': 0},
}
out = HERE / 'receipt.json'
out.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': result['status'], 'sha256': sha(out.read_bytes()),
                  'incoming_paths': incoming_paths, 'absent_PR9_decision_blocks': [
                      b['heading'] for b in blocks if not b['present_in_PR9']],
                  'shared_paths': shared_paths}))
