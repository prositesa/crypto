"""Build an unapplied append proposal from already audited native artifacts only."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
H4 = ROOT / '.cache/continuation-20261024/h4-execution'
HERE = Path(__file__).parent
PACK = H4 / 'packs/kr12-14-0691'
RUN = H4 / 'runs/KR12-14-0691'
BUNDLE = H4 / 'bundles/KR12-14-0691'

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path): return json.loads(path.read_text(encoding='utf-8'))
def key(row):
    return tuple(sorted((t['path'], t.get('candidate_mutant_sha256', t.get('mutant_sha256'))) for t in row.get('targets', [row])))

peer_path = PACK / 'mv14-runtime-review.json'
peer, catalogue = read(peer_path), read(PACK / 'catalogue.json')
parent = H4 / 'acceptance/first991.json'
prior = read(parent)
assert sha(peer_path) == 'f9052e52b8ad270250d885558403454b4f763299f2bacfe1fece334e0eaef4c3'
assert sha(parent) == catalogue['accepted_inventory']['sha256']
assert len(prior['kill_table']) == prior['total_accepted'] == 991
assert not {key(r) for r in prior['kill_table']} & {key(r) for r in catalogue['mutations']}
pinned = {}
def pin(path): pinned[path.relative_to(ROOT).as_posix()] = sha(path)
for path in [parent, peer_path, PACK / 'mv14-source-review.json', PACK / 'catalogue.json', BUNDLE / 'bundle.json',
             BUNDLE / 'source-manifest.json', RUN / 'results.json', H4 / 'launchers/KR12-14-0691-result.json',
             H4 / 'launchers/KR12-14-0691.log']:
    pin(path)
rows = []
for candidate in catalogue['mutations']:
    proof = next(r for r in peer['rows'] if r['id'] == candidate['id'])
    for phase in ('baseline', 'trial', 'restored'):
        record = proof[phase]
        for field in ('proof_path', 'log_path'):
            pin(Path(record[field]))
    raw = next(r for r in read(RUN / 'results.json')['results'] if r['id'] == candidate['id'])
    pin(RUN / raw['junit_file'])
    pin(RUN / raw['restored_recheck']['junit_file'])
    baseline = read(RUN / 'results.json')['baselines'][raw['baseline']]
    pin(RUN / baseline['junit_file'])
    rows.append({
        'id': candidate['id'], 'origin': candidate['origin'], 'description': candidate['description'],
        'path': candidate['path'], 'base_sha256': candidate['base_sha256'],
        'mutant_sha256': candidate['candidate_mutant_sha256'], 'primary_nodes': candidate['primary_nodes'],
        'raw_status': 'KILLED_CANDIDATE', 'native_log': proof['trial']['log_path'],
        'native_log_sha256': proof['trial']['log_sha256'], 'peer_review_sha256': sha(peer_path),
        'actual_failure_signatures': proof['trial']['failure_signatures'],
        'scope_limit': proof['source_oracle_reason'], 'same_complete_payload_as': None, 'own20_extra': 0,
    })
proposal = {
    'schema': 'h4-kr12-fourteen-append-proposal-v1',
    'status': 'CANDIDATE_ROOT_ACTUAL_CAUSE_REVIEW_REQUIRED_UNAPPLIED',
    'parent': parent.relative_to(ROOT).as_posix(), 'parent_sha256': sha(parent),
    'source_head': peer['source_head'], 'source_manifest_sha256': peer['source_manifest_sha256'],
    'bundle_sha256': peer['bundle_sha256'], 'peer_review': peer_path.relative_to(ROOT).as_posix(),
    'peer_review_sha256': sha(peer_path), 'pinned_inputs': pinned,
    'count_before': 991, 'candidate_unique_additions': 14, 'potential_count_after_root_acceptance': 1005,
    'original_obligations': 14, 'actual_physical_trials': 14, 'complete_payload_duplicates': 0, 'own20_extra': 0,
    'actual_counts': peer['actual_counts'], 'rows': rows,
    'old_v1_v2_bad_aliases': 'Frozen rejected unexecuted proposals,0credit; no metadata-only K1-4 alias substituted for actual K12-6 hysteresis trial.',
    'bounded_closure_proposed': 'Exactly14 KR12 original named task mutations at0691, with actual native primary call assertions and fresh baseline/restored/source proofs. No final H4 or Phase4 gate closure.',
    'remaining_after_candidate': 'Historical first991 proofs remain on original sources. Complete explicit final integrated-source impact/rebind plus authoritative required gates/remaining formal Phase4 obligations before any phase completion claim.',
    'phase_acceptance': False, 'H4_full_acceptance': False,
    'execution': 'Proposal generation only; no tests, source execution, replay, acceptance-file writes or tracked edits.',
}
out = HERE / 'acceptance-proposal.json'
out.write_text(json.dumps(proposal, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'path': str(out), 'sha256': sha(out), 'rows': len(rows), 'pinned_inputs': len(pinned)}))
