from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

Q = Path(__file__).parent
P = Q.parent


def pin(path: Path) -> dict[str, str]:
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


inverse = json.loads((Q / 'RECON_FIXED_DELTA_INVERSE.json').read_text(encoding='utf-8'))
assert inverse['expected_cases'] == 31 and inverse['native'] == 'ALL31_UNRUN'
report = {
    'status': 'CLOSED0_SOURCE_ONLY_SAME_INTEGRATED_BATCH',
    'grade': 'NONAUTHOR_READONLY_SOURCE_REVIEW_NO_RUNTIME_EXECUTION',
    'reviewer': '/root/recon_takeover',
    'utc': datetime.now(timezone.utc).isoformat(),
    'initial_integrated_source': 'eb077f25f4bed01aeb1f636cd75e44d8ab20e293',
    'corrected_source': inverse['source_head'],
    'current_handoff_only_carrier': inverse['current_carrier'],
    'scope': 'One integrated six-product/two-whole-test ENTRY batch; initial whole-batch review reused, exact OPEN2 corrective delta and all appended controls reviewed now.',
    'prior_artifacts_preserved': [pin(P / 'RECON_INTEGRATED_ENTRY_REVIEW_OPEN1.json'), pin(P / 'RECON_INTEGRATED_ENTRY_REVIEW_OPEN2.json'), pin(P / 'RECON_SOURCE_INVERSE.json')],
    'independent_fixed_delta_proof': pin(Q / 'RECON_FIXED_DELTA_INVERSE.json'),
    'source_findings': [
        {
            'id': 'ENTRY-NESTED-DESCRIPTOR-ORDER-01',
            'disposition': 'CLOSED_SOURCE',
            'cause': 'New nested metadata/DATA/owner holder definitions could change before constructors, reads, equality or implicit weak-key hash/equality.',
            'reviewed_remedy': [
                'Six explicit defining-class helpers check frozen original surfaces and actual original module class bindings before returning a constructor/type.',
                'Originals/Data/PublicationOwner guards precede their constructors and corresponding values/field/equality reads.',
                'Metadata/Loan/Stage guards precede their owned constructors and weak registry operations; inherited/absent hash and equality slots are pinned for the new identity holders and new publication surface.',
                'The new prepared one-use tombstone is id plus exact weakref identity, avoiding a new call to the legacy prepared class hash; original issuance/currentness remains mandatory.',
                'All affected new product call sites were inspected for guard ordering; no legacy class/math/physical protocol expansion.',
            ],
            'controls': '18 direct defining-mechanism variants (six holders times descriptor/constructor/binding replacement) plus actual completed metadata zero-hash callback control. These are mechanism controls, not a completed publication positive.',
        },
        {
            'id': 'ENTRY-PREPARED-INPUT-ORDER-02',
            'disposition': 'CLOSED_SOURCE',
            'cause': 'The receiver called supplied prepared methods/properties before original completed-lease authentication.',
            'reviewed_remedy': 'Receiver invokes imported defining original _prepared_capture first, checks the actual capture currentness, and reads retained known approval. It no longer invokes the supplied check_current/answer surface.',
            'control': 'Foreign object with donated method and property is rejected at the exact original capture boundary with zero supplied callbacks; receiver call ordering independently verified from source.',
        },
    ],
    'new_open_findings': [],
    'independent_checks': {
        'whole_three_changed_modules_AST_inverse_exact_after_only_reviewed_delta': True,
        'all_old_eleven_testcase_bodies_exact': True,
        'whole_old_service_test_prefix_AST_inverse_exact_after_only_new_imports': True,
        'native_paper_Store_Runtime_and_kernel_test_bytes_exact_to_initial_batch': True,
        'current_carrier_only_HANDOFF_difference_and_all_eight_source_test_blobs_equal': True,
        'all_appended_twenty_controls_read_in_full': True,
        'literal_selectors_and_parameter_names_checked_without_import': True,
        'old_math_original_guard_and_same_Writer_FULL_retained_custody_protocol_unchanged_by_fix': True,
    },
    'current_static': inverse['current_static'],
    'static_limit': 'PREGATE GREEN static171/CLEAN is preparation evidence; affected native/full gates are not implied.',
    'native': {'old_cases': 11, 'appended_mechanism_cases': 20, 'total': 31, 'status': 'ALL_UNRUN'},
    'declared_acceptance_debts_remain_open': [
        'Genuine approved retained ENTRY and ADD operational positives.',
        'Concrete PAPER actor/admission/machine/journal/TX2/O2 ownership and default integration.',
        'Source read borrowed deadline API and exact original horizon propagation.',
        'Pre-plan same-Task configuration/current observation refresh and current G1/S9/ACTIVE/Clock dependency union.',
        'Actual Source2/retained physical FULL receiver controls and affected architecture/hardening/full gates.',
        'Verified integration/merge, required deployment/release and complete Phase5/Phase6 acceptance.',
    ],
    'no_authority_inferred_from': ['class shape', 'metadata or private DATA', 'control fixture', 'focused static success', 'source review closure'],
    'reviewer_actions': {'tracked_UID_files_edited': False, 'tests_imported_or_run': False, 'native_Docker_router_launched': False, 'inbox_acknowledged': False},
}
path = Q / 'RECON_INTEGRATED_ENTRY_REVIEW_CLOSED0_SOURCE.json'
path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps(pin(path), indent=2))
