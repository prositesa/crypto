"""Qualify the prior local inventory using the already-reviewed sync receipt only."""
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
OUT = ROOT / '.cache/continuation-20261024/p6-b6-component/si6a-readonly-inventory'
SYNC = ROOT / '.cache/continuation-20261024/sync-deletions-review/receipt.json'
EXPECTED = 'cce603230b0fc1bc77d3100f617e6b9675e6f0d4ec28e214ef6436238ae14b07'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(SYNC) == EXPECTED
sync = json.loads(SYNC.read_text(encoding='utf-8'))
group = next(row for row in sync['original_refused_set']['groups'] if row['prefix'] == 'cache/si-impl/SI3/')
assert group['count'] == 1165
new_paths = [
    'src/trader_safebox/attestd/__init__.py',
    'src/trader_safebox/attestd/protocol.py',
    'src/trader_safebox/attestd/spawn_profile.py',
    'src/trader_safebox/attestd/data/__init__.py',
    'src/trader_safebox/attestd/data/deciders.toml',
    'tests/safebox/attestd/__init__.py',
    'tests/safebox/attestd/test_protocol.py',
    'tests/safebox/attestd/test_spawn_profile.py',
]
assert not any((ROOT / path).exists() for path in new_paths)
proposal = {
    'status': 'CACHE_ONLY_EXACT_OWNERSHIP_PROPOSAL_NOT_CLAIMED_OR_IMPLEMENTED',
    'prior_inventory': {'path': str(OUT / 'receipt.json'), 'sha256': sha(OUT / 'receipt.json'), 'preserved': True},
    'sync_qualification': {
        'receipt': str(SYNC), 'sha256': EXPECTED,
        'base': sync['original_refused_set']['base_commit'],
        'remote': sync['original_refused_set']['origin_sync_state_snapshot'],
        'SI3_group': group,
        'conclusion': '1165 absent retired scratch/candidate paths are preserved as reviewed local Git blobs; candidate/tree, tree-pins.json and provenance.json remain present. This is preservation evidence, not an attestd implementation or proof every raw log is duplicated.',
        'no_restore_export_or_Git_operation_here': True,
    },
    'proposed_ownership': {
        'implementation_owner_new_only': new_paths,
        'root_owned_existing_metadata_path': 'src/trader_safebox/data/MANIFEST.toml',
        'manifest_change_only': 'Append exact FILE rows/pins for the eight new files; preserve all existing kind and hash rows.',
        'total_exact_claim_paths': 9,
        'no_scope_change_needed': 'scope_sb.SB_PACKAGES already contains trader_safebox. Pure stdlib protocol/profile validators require no restricted grants.',
    },
    'unchanged_paths': [
        'src/trader_safebox/wire.py', 'src/trader_safebox/data/peers.toml',
        'tests/safebox/frozen/test_boundary.py', 'tests/architecture/rules/scope_sb.py',
        'tests/architecture/test_tripwires.py', 'pyproject.toml',
        'src/trader_harness/supervisor/runner.py', 'src/trader_harness/supervisor/env.py',
    ],
    'functional_contract': {
        'protocol': 'A closed strict call.run request using the plan fields call_id,episode_id,kind,role,model,body; authenticated peer identity is a separate trusted input, never JSON. Reject runner-supplied provider,argv,env,uid,binary,path,limit or attestation fields.',
        'native_reuse': 'Use existing SAFE_BOX CallKind, AttestFrame, AuthorityStatementV1 and frozen output codec where applicable. Do not import trader_domain or trader_harness across AR-SB-02; do not alter old wire record fields.',
        'profile': 'Parse/validate bounded supplied bytes of SAFE_BOX-owned deciders.toml into immutable exact profiles. Peer-to-provider and CLI UID are table-owned; provider/model/absolute-binary/tree/version facts and resource limits must be pinned, never guessed. Missing authoritative facts refuse admission.',
        'admission': 'Evaluate complete templated UTF8 argv size before execution; fixed max_concurrent3/provider1,1536MiB and timeout/output budgets are immutable profile facts, not runner options. No global resource claim until actual server/helper enforces it.',
        'callport': 'Existing B6 CallPort stays the bot-facing request/result seam. This pure foundation does not install a socket backend or allow the bot to send attest frames; a separately claimed authenticated adapter will consume the protocol later.',
    },
    'meaningful_future_test_scope_no_execution_now': {
        'protocol': ['closed fields and duplicate/unknown keys', 'wrong peer/provider and body/kind/role/model refusal', 'strict UTF8 and exact byte bounds', 'execution/attestation override refusal', 'existing AttestFrame byte compatibility'],
        'profile': ['exact peer/CLI UID mapping', 'unknown or missing native pins fail closed', 'argv/env/limits cannot come from the call', 'limits/resource-field validation', 'PC2-14 full templated UTF8 threshold equality and before/after controls', 'no filesystem,process,clock,network or credential access'],
        'affected_existing': ['SAFE_BOX wire codec/parity', 'MANIFEST and frozen boundary', 'scope law/owner census only if the static scanner actually identifies a new finding'],
    },
    'claims_and_dependencies': {
        'existing_owner': 'HANDOFF Linux SAFE BOX foundation SI3/SI7 is SAME Codex successor of Claude85437152; B6/B13 is SAME PR13 ROOT/mv14/handoff_audit. No separate SI6A tracked edit released by this proposal.',
        'AMEND6': '.cache/brain-design/PLAN.md1562-1565; .cache/si-design/PLAN.md784-807 and1982-2005',
        'full_SI6A_preconditions': ['SI6', 'B10 brain supervisor'],
        'still_not_implemented': ['attestd server owns charter/input/output bytes, slots and attest-before-return', 'IMAGE helper owns real exec/SCM_RIGHTS/UID/caps/RSS/group kill/run-dir ownership/release pins', 'gate.attest authenticated endpoint', 'guard.authority registration1-8 on native ledger', 'actual Grok tool watcher and S09'],
        'not_acceptance': 'No full B6/SI6A/Phase6, account activation, runtime deployment or provider-call acceptance.',
    },
    'inspection_only_pins': {
        'scope_sb.py': sha(ROOT / 'tests/architecture/rules/scope_sb.py'),
        'MANIFEST.toml': sha(ROOT / 'src/trader_safebox/data/MANIFEST.toml'),
    },
}
target = OUT / 'ownership-proposal.json'
assert not target.exists()
target.write_text(json.dumps(proposal, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': proposal['status'], 'path': str(target), 'sha256': sha(target), 'new_paths': 8, 'root_metadata_paths': 1}))
