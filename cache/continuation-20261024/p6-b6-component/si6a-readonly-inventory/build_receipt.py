"""Read only named project plans, source metadata and saved SI receipts."""
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
OUT = ROOT / '.cache/continuation-20261024/p6-b6-component/si6a-readonly-inventory'
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'
MEMORY = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')


def pin(path):
    return {'path': str(path), 'bytes': path.stat().st_size,
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def source_metadata(base):
    return sorted(str(p.relative_to(base)).replace('\\', '/') for p in base.rglob('*') if p.is_file())


references = [
    ROOT / 'docs/HANDOFF.md', ROOT / 'docs/spec/RULES-PRECEDENCE.md',
    MEMORY / 'MEMORY.md', MEMORY / 'project_ai-trader-desktop.md',
    ROOT / '.cache/brain-design/PLAN.md', ROOT / '.cache/si-design/PLAN.md',
    ROOT / '.cache/si-impl/SI3/decisions.md', ROOT / '.cache/si-impl/SI3/rebase-map.json',
    ROOT / '.cache/si-impl/SI3/candidate/results.json',
    ROOT / '.cache/si-impl/SI11/adoption.json',
    ROOT / '.cache/claude-85437152/NOTES.md',
    ROOT / 'src/trader_safebox/wire.py', ROOT / 'src/trader_safebox/data/peers.toml',
    ROOT / 'tests/safebox/test_wire_codec.py', ROOT / 'tests/safebox/test_wire_parity.py',
    ROOT / 'tests/safebox/samples.py',
    WT / 'src/trader_harness/supervisor/runner.py', WT / 'src/trader_harness/supervisor/env.py',
    WT / 'src/trader_domain/brain_wire.py', WT / 'src/trader_domain/brain_specs.py',
    OUT.parent / 'native-a81ed4de70/native-verification.json',
]
path_inventory = {}
for rel in ('.cache/si-impl', '.cache/brain-impl', '.cache/si-design/architect',
            '.cache/si-design/safebox', '.cache/si-design/build-test',
            '.cache/si-design/planner', 'src/trader_safebox', 'deploy/router'):
    path_inventory[rel] = source_metadata(ROOT / rel)
name_hits = {}
needles = ('attestd', 'spawn_profile', 'deciders.toml', 'root_helper', 'root-helper')
for rel, names in path_inventory.items():
    name_hits[rel] = [name for name in names if any(token in name.lower() for token in needles)]
absent_targets = [
    'src/trader_safebox/attestd/protocol.py', 'src/trader_safebox/attestd/server.py',
    'src/trader_safebox/attestd/spawn_profile.py', 'src/trader_safebox/attestd/data/deciders.toml',
    'src/trader_safebox/guard/authority.py', 'src/trader_safebox/gate/attest.py',
    'tests/invariants/test_attest.py',
]
presence = {rel: {'canonical_exists': (ROOT / rel).exists(), 'PR13_exists': (WT / rel).exists()}
            for rel in absent_targets}
assert not any(v for state in presence.values() for v in state.values())
receipt = {
    'status': 'READ_ONLY_SI6A_LOCAL_RECOVERY_INVENTORY_CLOSED_WITH_REMOTE_SCOPE_LIMIT',
    'source_basis': 'PR13 B6 component a81ed4de72f6f87c98753155eb28b2fe683b29af; current canonical shared plans/claims',
    'reference_pins': [pin(p) for p in references],
    'local_filename_inventory': path_inventory,
    'attestd_filename_matches': name_hits,
    'exact_target_presence': presence,
    'authority': [
        {'path': '.cache/brain-design/PLAN.md', 'lines': '1562-1565', 'rule': 'AMEND6 separates bot runner from SAFE_BOX attestd and IMAGE execution/custody/limits.'},
        {'path': '.cache/si-design/PLAN.md', 'lines': '784-807', 'rule': 'call.run peer/provider binding; charter-first exact bytes; native helper pipes; attest before return.'},
        {'path': '.cache/si-design/PLAN.md', 'lines': '1982-2005', 'rule': 'SI6A slot after SI6 and B10; server/profile/deciders, authority registration, attest endpoint, IMAGE helper and C-AT1/2/3.'},
    ],
    'existing_reusable_native': [
        {'path': 'src/trader_safebox/wire.py', 'lines': '561-605,738,918', 'what': 'AuthorityStatementV1 and AttestFrame plus strict canonical stdlib codec already exist; do not recreate or alter their frozen fields.'},
        {'path': 'src/trader_safebox/data/peers.toml', 'lines': '98-113', 'what': 'attest.sock, peer attestd1120, attest/charter.get and fixed quotas already declared; declaration is not a running authenticated endpoint.'},
        {'path': 'tests/safebox/test_wire_codec.py', 'lines': '280-284,311', 'what': 'Existing AttestFrame bound and literal hash controls; reuse their actual source, no fresh execution credit.'},
        {'path': '.claude/worktrees/kimi-p6-chatgpt/src/trader_harness/supervisor/runner.py', 'what': 'Tested fixed-account typed CallPort coordination; explicit missing backend refusal. Does not authenticate, spawn or attest.'},
        {'path': '.claude/worktrees/kimi-p6-chatgpt/src/trader_domain/brain_specs.py', 'what': 'Current provider constants are the future pinned SUBSET source to reconcile against SAFE_BOX deciders, not authority to accept runner argv/environment.'},
    ],
    'saved_work_to_preserve': [
        {'path': '.cache/si-impl/SI3/candidate/results.json', 'what': 'Existing saved Linux vault/key/index/composition closure and evidence maps; not attestd server/profile/helper.'},
        {'path': '.cache/si-impl/SI3/rebase-map.json', 'what': 'Historical candidate-to-tracked source mapping. Preserve and selectively compare when SI3 is actually resumed; no mass restore.'},
        {'path': '.cache/si-impl/SI3/decisions.md', 'what': 'Historical decision paper, not adopted code. HANDOFF1936 records later Q-SI3-1 option1/program-side A3; do not revive superseded questions.'},
        {'path': '.cache/si-impl/SI11/adoption.json', 'what': 'Saved pure SI vocabulary/release/selection/verdict candidate, not the SI6A execution path; unrelated to this minimal dependency.'},
        {'path': '.cache/si-design/architect and safebox/planner/build-test', 'what': 'Named design/prototype files inspected for attestd/call.run/profile/helper references; no matching implementation found.'},
    ],
    'claims': [
        {'path': 'docs/HANDOFF.md', 'lines': '7743-7744', 'owner': 'Codex successor of Claude85437152, SAME Linux SAFE BOX foundation SI3/SI7 and decision-quality B2/B3/B6/B8/LE claims', 'effect': 'Do not take a distinct owner lane or overwrite SI3 partials; root must name exact new delegated files.'},
        {'path': 'docs/HANDOFF.md', 'lines': '202-256,7718', 'owner': 'ROOT/handoff_audit/mv14 SAME PR13 B6/B13 component', 'effect': 'Eight B6 files frozen and native70 completed; not an open edit claim for SAFE_BOX/IMAGE.'},
    ],
    'minimum_real_next_delta': {
        'proposal_only_not_claimed': True,
        'bounded_foundation': [
            'NEW src/trader_safebox/attestd/__init__.py',
            'NEW src/trader_safebox/attestd/protocol.py: closed peer-bound call.run input, strict body/model/role/size validation; reuse existing AttestFrame output, reject execution overrides.',
            'NEW src/trader_safebox/attestd/spawn_profile.py and data/deciders.toml: SAFE_BOX-owned immutable profile loading and exact provider/peer mapping, hard resource limits and final templated UTF8 admission.',
            'NEW tests/safebox/attestd/{test_protocol,test_spawn_profile}.py plus package initializers; exact MANIFEST/scope pins are separately root-owned adoption work.',
        ],
        'inseparable_runtime_follow_on': [
            'SAFE_BOX attestd/server.py owns actual charter/system/prompt/answer bytes, global slots and sending attest before returning; authenticated socket and gate/attest endpoint must be real before runtime acceptance.',
            'IMAGE brain supervisor/root helper owns trusted pinned binary exec, ai UID isolation, SCM_RIGHTS, limits/RSS/group kill, run-dir ownership and release/pin verification. No existing local helper was found to transplant.',
            'guard/authority.py implements independent registration rules1-8 on an actual ledger; no component result or synthetic port grants authority.',
        ],
        'required_dependency_boundaries': ['SI6 and B10 remain preconditions to full SI6A task acceptance', 'SF-1/release signature/approval pin and no downgrade are IMAGE custody, not bot-runner options', 'actual Grok tool observer/S09 cannot be replaced with a new stop enum or fixture-only evidence'],
    },
    'remote_scope_limit': 'No Git object read/restore was performed. Local named inventories cannot prove absence inside unmaterialized sync-state objects or unexamined archives. Parent-reported1165SI3 remote paths remain preserved, not restored or claimed as attestd.',
    'activity': {'read_credentials_or_transcripts': False, 'project_imports': False, 'tests_or_network': False,
                 'git_or_source_or_docs_mutations': False, 'mass_restore': False,
                 'ongoing_property_worker': '94629 unchanged'},
}
OUT.mkdir(parents=True, exist_ok=True)
target = OUT / 'receipt.json'
assert not target.exists()
target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'receipt': str(target), 'sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
                  'named_attestd_files_found': sum(len(v) for v in name_hits.values()),
                  'local_target_presence': presence}))
