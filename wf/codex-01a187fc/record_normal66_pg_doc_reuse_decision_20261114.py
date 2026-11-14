"""Record the already observed PG identity/dispatcher limit; no gate, Git or source operation."""
from pathlib import Path
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-http-runtime-next-v1/normal66-preparation-v1/attempt-002'
O = E / 'doc-carrier-756-v1'
P = B / 'portal-http-runtime-next-v1/role-data-fixture-pregate-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
pgraw = (P / 'RESULT.json').read_bytes()
assert sha(pgraw) == '9a802b19edb7e31d5a4115631741af7417671451956a691cbe667c601a9ba456'
pg = json.loads(pgraw)
assert pg['head'] == '0e5f8f011fe9b928d407eece3c63c8229194c742' and pg['exit'] == 0 and len(pg['actual_affected_paths']) == 66
decision = {'PG_actual_SHA256': sha(pgraw), 'PG_actual_head': pg['head'], 'PG_actual_tree': pg['tree'], 'PG_actual_count': pg['git_metadata_count'],
            'identity_delta_evidence_sha256': sha((O / 'IDENTITY_DELTA_AND_MERGE_FORECAST.json').read_bytes()),
            'reuse_decision': 'YES: preserve/reuse the valid actual PG and A/B64/healthy1/73 receipts as source-qualified evidence through the verified runtime+authority-equivalent document carrier. No passed pytest is rerun only because of these docs.',
            'mechanical_limit': 'The unchanged normal adapter reads its test HEAD/TREE from PG RESULT and requires full before-capture == PG AFTER. It cannot run a different Git HEAD from that old PG by a new binder label. Do not edit the old PG/receipt/capture or bypass the assertion.',
            'preferred_final_freeze_route': 'Root perform ordinary current-main/dependency doc join once, verify actual runtime/package/grant/config and authority doc identity, freeze final H/T/count, and obtain that HEADs actual canonical preGate if the normal66 dispatcher is to run that new Git HEAD. This is exact-head guard qualification, not a replay of passed x86 A/B64 or73. Scope66 remains conditional on that actual final PG; no manual override.',
            'alternative_only_with_explicit_Root_source_disposition': 'Retain actual0e5f as the final immutable runtime test freeze, use its valid PG verbatim to run first normal66 there, and link the separately reconciled doc carrier through the measured IdentityDelta while keeping all actual receipt heads unchanged. Never claim that the doc carrier itself was executed by the0e5f receipt.',
            'direct_doc_consumer_inspection': ['scripts/sync_state.py:190 is a reminder string only',
                'tests/unit/store/runtime_support.py:3, tests/unit/risk/test_hardening_arithmetic.py:8, tests/unit/execution/test_two_leg_journal.py:1 are comments/docstrings, not runtime reads of these process docs'],
            'actual_source_snapshot_for_inspection': pg['worktree'],
            'protected_access': 'No protected path stat/read/hash; Git metadata only where its name appears',
            'no_test_gate_source_Git_HF_or_merge_action': True, 'normal66_dispatch': 'HOLD_ROOT_REVIEW_AND_FINAL_SOURCE_ONLY'}
out = O / 'PG_GUARD_REUSE_DECISION.json'
assert not out.exists()
out.write_text(json.dumps(decision, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'decision_sha256': sha(out.read_bytes()), 'actual_PG_sha256': sha(pgraw), 'normal66_dispatch': 'HOLD'}))
