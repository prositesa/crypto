"""Source-only next-step inventory. No project imports, network, processes or source edits."""
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'
OUT = Path(__file__).resolve().parent


def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


source_paths = [
    'src/trader_safebox/wire.py', 'src/trader_safebox/data/peers.toml',
    'src/trader_safebox/si/data/paths.toml', 'src/trader_safebox/data/MANIFEST.toml',
    'src/trader_safebox/attestd/protocol.py', 'src/trader_safebox/attestd/spawn_profile.py',
    'src/trader_safebox/attestd/data/deciders.toml',
    'src/trader_domain/brain_catalog.py', 'src/trader_domain/brain_wire.py',
    'src/trader_harness/supervisor/runner.py', 'src/trader_harness/supervisor/env.py',
    'tests/architecture/rules/scope_sb.py', 'deploy/router/entrypoint.sh',
    'deploy/router/Dockerfile',
]
first = [
    'src/trader_safebox/attestd/server.py', 'src/trader_safebox/attestd/slots.py',
    'tests/safebox/attestd/test_server.py', 'tests/safebox/attestd/test_slots.py',
]
image_next = [
    'deploy/router/brain_spawn_helper.py', 'tests/unit/deploy/test_brain_spawn_helper.py',
]
assert all(not (WT / p).exists() for p in first + image_next)
proposal = {
    'status': 'READONLY_MINIMAL_NEXT_COMPONENT_PROPOSAL_NOT_SOURCE_RELEASE',
    'worktree': str(WT), 'branch': 'kimi/p6-chatgpt-provider',
    'frozen8_reused': pin(ROOT / '.cache/continuation-20261024/p6-si6a-protocol-profile/source-ready.json'),
    'peer_reused': pin(ROOT / '.cache/continuation-20261024/p6-si6a-protocol-profile/kr4-source-review.json'),
    'preserved_partial_inventory': pin(ROOT / '.cache/continuation-20261024/p6-b6-component/si6a-readonly-inventory/receipt.json'),
    'retained_SI3_metadata_only': pin(ROOT / '.cache/continuation-20261024/sync-deletions-review/receipt.json'),
    'existing_source_pins': {p: pin(WT / p) for p in source_paths},
    'authority': [
        {'path': '.cache/si-design/PLAN.md', 'lines': '784-797', 'meaning': 'Real peer UID -> provider; privileged execution/own pipes/charter first/hash exact bytes/attest acknowledgement before answer.'},
        {'path': '.cache/si-design/PLAN.md', 'lines': '1982-2006', 'meaning': 'After SI6+B10; SAFE_BOX and IMAGE components and own container/native acceptance remain required.'},
        {'path': '.cache/brain-design/PLAN.md', 'lines': '1563-1565', 'meaning': 'Runners never execute CLI or attest. Trusted limits/custody remain attestd+IMAGE.'},
        {'path': 'src/trader_safebox/si/data/paths.toml', 'lines': '60-66', 'meaning': 'SAFE_BOX and IMAGE are different classes; IMAGE is deploy/router/**.'},
    ],
    'smallest_immediate_claim': {
        'new4_paths': first,
        'server_component': [
            'Real bounded local AF_UNIX transport admission: obtain actual SO_PEERCRED, never caller-supplied peer_uid; bind provider with unchanged ProfileTable/bind_call.',
            'Use existing CallRun canonical body decoder/MAX_CALL_BYTES; bounded framing and connection closure on malformed/unknown/oversized input. Do not fabricate BrainCallResult or a new authority envelope.',
            'Require an explicitly installed trusted backend; absent backend or actual UNKNOWN release profile refuses before any CLI, file staging or attestation.',
            'Reserve the native 3 host/1 provider lease atomically before awaiting a backend; release exactly once on success, refusal, disconnect, cancellation and failure.',
            'Do not return an answer before successful trusted sbox attestation acknowledgement. No answer success path may be satisfied by a runner-supplied hash or body.',
            'Test peer framing/identity/concurrency/cancellation using real local emulated transport and controlled fake backends; label those component tests, never real authority/IMAGE acceptance.',
        ],
        'slots_component': 'Own real 3/1 counters inside attestd; no wrapper around the bot runner SlotPool and no ownership of IMAGE RSS/process kill.',
        'root_shared_claim_extension_only': [
            'src/trader_safebox/data/MANIFEST.toml: exact FILE rows for the new4.',
            'tests/architecture/rules/scope_sb.py and tests/architecture/test_tripwires.py only for exact native socket findings after actual source shape is known; do not pregrant arbitrary network/process access.',
        ],
        'preserve_exact': ['The frozen8 protocol/profile/data files', 'Existing AttestFrame/AuthorityStatement wire ABI',
                           'B6 runner/env/CallPort', 'B5 proposal02b057', 'Existing peers.toml and authority limits'],
    },
    'next_disjoint_IMAGE_claim': {
        'new2_paths': image_next,
        'class': 'IMAGE, not bot-written trader_harness supervisor code',
        'capabilities': [
            'Authenticate the sole attestd1120 peer and reject all runner/CLI/other UIDs.',
            'Choose binary/ai UID/frozen argv/env from verified table; refuse caller overrides and unpinned or changed trees.',
            'Create protected run/in root:ai0750/files0640, tmp/cwd ai0700 using exclusive safe paths; no runner ownership or writable answer file.',
            'Spawn from long-lived parent context with the justified setpriv/prlimit/pdeathsig/no-new-privs restrictions, own process group and enforce RSS/time kill.',
            'Transfer only actual stdin/stdout/stderr pipe FDs to1120 using SCM_RIGHTS; receiver validates count/type/truncation and closes every unexpected FD.',
            'Fake CLI/tree in a native container proves mode/UID/caps/FD/kill mechanics without any vendor account, capture or paid call.',
        ],
        'boot_wiring_later_explicit_claim': ['deploy/router/supervisor.py (currently absent)',
                                            'deploy/router/entrypoint.sh', 'deploy/router/Dockerfile',
                                            'scripts/container_checks.py and exact tests/unit/deploy controls'],
        'no_deployment_in_this_proposal': True,
    },
    'strict_sequence': [
        'ROOT publishes exact claim and successful sync before tracked code. First finish/checkpoint pending frozen8 native proof and preserve its archive.',
        'Implement only peer/admission/lease component with strict missing-backend refusal and native fake transport tests; no attestation claim from tests.',
        'In separately reviewed IMAGE scope implement helper/custody/FD/kill, then SF1+MANIFEST+signed statement/key pin/no-downgrade startup and service UID table.',
        'Add trusted charter.get/attest receiver and authority.register ledger/rules1-8 in their native SAFE_BOX owners; no in-memory substitute advertised as production ledger.',
        'Bind actual server to helper pipes, trusted charter and independent output extraction/live tool observation; hash exact bytes written/read and attest first, return second.',
        'Only then bind B6 CallPort via explicitly specified episode/kind/purpose/deadline context and close actual S09 watcher. Existing adapters/account/canary activation remain separate user-deferred runtime actions.',
        'Run source-appropriate full SI6A/B10 container checks/invariants/mutations before any runtime/full Phase6 acceptance. No replay of unrelated completed cohorts.',
    ],
    'concrete_interface_gaps_to_resolve_before_positive_real_dispatch': [
        {'fact': 'CallRun intentionally has6 fields and body only system_text/user_text; no deadline.',
         'action': 'Specify trusted deadline context for C9 remaining-time calculation; never fabricate a deadline or silently replace it by outer300s.'},
        {'fact': 'BrainCallRequest has deadline/purpose but no episode_id/kind.',
         'action': 'Future adapter must receive explicit native episode/kind and PROBE policy. No request_id->episode or PROBE->FINAL guess.'},
        {'fact': 'CallRun role is syntactically bounded; existing timeout helper knows FORECASTER/ADVISOR/FINAL categories, while role enum also has BULL/BEAR/RISK/PORTFOLIO/SCREENER.',
         'action': 'Resolve exact spec-derived role/category mapping; unknown CODE_REVIEW/ENGINEERING mappings stay HELD.'},
        {'fact': 'SAFE_BOX imports no trader* package, so importing existing trader_domain parser or trusting the runner answer would cross its security boundary.',
         'action': 'Add a separately claimed trusted bounded answer extractor/watcher in SAFE_BOX or an explicitly reviewed frozen dependency projection; preserve current parser source. No fake parsed answers/lockdown attestations.'},
        {'fact': 'Existing wire.AttestFrame, AuthorityStatementV1 and peers.toml attest.sock1120 roles exist, but actual charter/get server, attest receiver, authority ledger and SF1 startup verification do not.',
         'action': 'Reuse exact types/table; do not claim missing services are supplied by an injected fake backend.'},
        {'fact': 'All four release tree hashes remain genuinely UNKNOWN in trusted profiles.',
         'action': 'Production dispatch remains HELD. Coding and native fake CLI security checks can proceed without accounts/captures/paid calls.'},
    ],
    'acceptance_boundaries': {
        'account_auth_capture_deploy_required_to_program_component': False,
        'synthetic_backend_proves_real_vendor_or_attestd_authority': False,
        'existing_1165_SI3_paths': 'Preserved audit metadata only; no restore/export/rebuild or takeover of those active scopes.',
        'full_SI6A_or_IMAGE_or_B6_or_S09_or_Phase6_accepted': False,
    },
    'E0_live_gate': {'exec_session': 53913, 'native_pid': 47904, 'label': 'P5-E0-FINAL',
                     'source_head': '1b1de34cb33b1271c7e53dedfa0841cb99e93599',
                     'note': 'Existing single job, no new launch or result claim from this source-only proposal.'},
    'tracked_edits': 0, 'tests_or_network_or_project_imports': 0,
}
destination = OUT / 'proposal.json'
assert not destination.exists()
destination.write_text(json.dumps(proposal, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': proposal['status'], 'path': str(destination), 'sha256': pin(destination)['sha256'],
                  'first_new4': first, 'next_IMAGE2': image_next}))
