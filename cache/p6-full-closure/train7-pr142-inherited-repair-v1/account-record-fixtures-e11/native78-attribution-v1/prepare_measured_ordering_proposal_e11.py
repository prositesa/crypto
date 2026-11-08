import hashlib
import json
from pathlib import Path

q = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1')
cause = q / 'TERMINAL_OBSERVER_6A7B_MEASURED_CAUSE_E11.json'
assert hashlib.sha256(cause.read_bytes()).hexdigest() == '04dd75c13071f510cb7d6513d04018792b392c4e78c1811b2033c2dcbeeb796b'
proposal = {
    'status': 'UNIMPLEMENTED_PRODUCT_REMEDY_PROPOSAL_AFTER_ACTUAL_NATIVE_CAUSE',
    'source': '6a7b771bcb8ac91d0c642a925f8c6f17a7b59189',
    'cause_path': str(cause),
    'cause_sha256': hashlib.sha256(cause.read_bytes()).hexdigest(),
    'exact_proposed_nodes': [
        'src/trader/sys/service/brain_admin.py::BrainAdmin._action: remove only pre-prepare revoke_account_controls call.',
        'src/trader/sys/service/brain_account_operation.py::AccountOperationOwner.prepare: in existing try after actual INTENT append and before previous_witness/context capture/new _pending insertion, call self.runtime.revoke_account_controls(provider, cast("str", account)).',
    ],
    'preserved_order': [
        'Original preflight remains before durable HUMAN.',
        'Original exact actual HUMAN tip/type/actor/action fields and AccountBook(entries[:-1]) validate unchanged.',
        'Original actual journal appends INTENT with same HUMAN/account-add predecessor mapping.',
        'Original runtime local revocation runs only after genuine HUMAN and INTENT, before any new request/context publication and before new operation enters _pending.',
        'Original context/session/installation/budget/Clock capture and pending insertion remain in original try.',
        'Original publish/_fence checks unchanged, including same session, root/Clock/budget/current witness, prior HUMAN membership and no later same-provider HUMAN.',
        'Actual ProviderStateRecord from status cancellation may lie between INTENT and PUBLISHED; it never replaces HUMAN/INTENT lineage and never mints terminal completion.',
    ],
    'rejected_naive_alternative': {
        'change': 'prepare then revoke at current caller then publish',
        'actual_original_reason': 'runtime._retire_account_operation_context calls same owner.retire_provider, which cancels every provider pending including the newly prepared operation; unchanged publish fence rejects pending.revoked.',
        'source': ['src/trader/agent/brain/runtime.py:1612-1615', 'src/trader/sys/service/brain_account_operation.py:1740-1766', 'src/trader/sys/service/brain_account_operation.py:1388-1390'],
    },
    'failure_semantics_to_keep': [
        'Revoke/context IO or RuntimeError after actual INTENT enters existing catch and records UNKNOWN with original INTENT predecessor; no RUN/claim/completion is fabricated.',
        'Local status/canary revocation still executes through original runtime implementation, including cleanup failure and retirement debt.',
        'New pending not installed before old operation retirement, so no new-operation self-cancel.',
        'No arbitrary suffix whitelist, stale HUMAN acceptance, skip-retirement argument, callback authority or weakened tip predicate.',
        'Physical signed-out/removal terminal completion remains OPEN unless actual authenticated original completion succeeds separately.',
    ],
    'actual_existing_affected_controls': [
        'tests/unit/service/test_brain_account_status.py::test_actual_lifecycle_retires_only_its_pending_status_intent[signout] (already actual original failure, observer invokes once).',
        'tests/unit/service/test_brain_account_status.py::test_real_journal_signout_defeats_old_signin_lineage',
        'tests/unit/brain/test_account_operation_current_rpc.py::test_actual_journal_rejects_unowned_human_lineage_before_any_intent_or_context (3 original damages)',
        'tests/unit/brain/test_admin.py::test_actual_prepare_failure_early_unknown_replay_is_deferred_without_dispatch_or_lookup (actual valid HUMAN, absent runner, original INTENT/UNKNOWN/no dispatch goals)',
        'Existing original account operation publication/cancel/recovery and retirement-failure cases, exact selectors to be frozen by AST when actual lease granted.',
    ],
    'new_controls_proposed_not_authored': [
        'Use genuine pending STATUS fixture, prove original HUMAN -> actual INTENT -> actual state transition -> original PUBLISHED predecessor and original SIGNOUT RUN, original status path retired and no self-revoked new pending; no terminal effect claim.',
        'Use existing protected-file failure fixture at actual local STATUS retirement boundary after INTENT: actual UNKNOWN retains same HUMAN/INTENT lineage, no RUN/new context/pending approval, original failure debt visible.',
        'Preserve exact original foreign-entry/device/old-tip rejection before any INTENT or side effect; no passing fixture by fake completion/status receipts.',
    ],
    'ownership': 'No product file lease assumed. Root must release exact2 product nodes and concrete new test nodes; same PR142, no new branch/memory. No source edit performed.',
    'proposed_permanent_lesson_unnumbered': 'When durable admission requires the HUMAN record to be the current journal tip, capture and validate it before any local effect that can append state. Retire previous operations before registering the new pending operation. Keep actual HUMAN/INTENT lineage and failure UNKNOWN handling; a simple reorder can otherwise self-cancel the newly prepared operation.',
    'remaining': ['Root design review/precise lease', 'source change and meaningful current statics/default pregate', 'independent integrated review and actual changed/affected native checks', 'whole authoritative and ARM acceptance/integration/deployment/phase closure'],
}
out = q / 'MEASURED_SIGNOUT_ORDERING_REMEDY_PROPOSAL_E11.json'
out.write_text(json.dumps(proposal, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(str(out))
print(hashlib.sha256(out.read_bytes()).hexdigest())
