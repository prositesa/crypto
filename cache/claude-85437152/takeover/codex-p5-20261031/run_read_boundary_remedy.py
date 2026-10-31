from pathlib import Path
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');FROZEN=ROOT/'.cache/p5-read-boundary1';HERE=Path(__file__).resolve().parent/'e17-read-service-composition-20261031/native-boundary-repair-v1'
manifest=json.loads((FROZEN/'manifest.json').read_text(encoding='utf-8'));assert manifest['head']=='384ca3c3731bc4869f9db34f75fb6217e2bc2633' and manifest['file_count']==2029
selectors=[
    'tests/unit/service/test_admin_composition.py::test_peer_refusal_and_human_page_redirect_precede_missing_producers[request_1]',
    'tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract',
    'tests/architecture/test_working_limits_writers.py::test_a_seeded_writer_anywhere_but_r8_survives_the_allow_lists',
    'tests/architecture/test_working_limits_writers.py::test_only_r8_writes_the_working_limits',
    'tests/unit/service/test_admin_reads.py::test_native_sqlite_read_failure_is_translated_only_by_store',
    'tests/unit/service/test_admin_reads.py::test_risk_projection_refuses_unsafe_exposed_facts_without_rebuilding_working_limits',
    'tests/unit/service/test_admin_reads.py::test_risk_projection_refuses_missing_native_fact_without_raw_error',
    'tests/unit/service/test_admin_reads.py::test_risk_status_requires_actual_typed_source_and_preserves_unrestored_facts',
    'tests/unit/service/test_admin_reads.py::test_orders_are_verified_bounded_stably_ordered_and_never_write',
    'tests/unit/service/test_admin_reads.py::test_fills_order_by_exchange_event_then_full_identity_and_keep_exact_money',
    'tests/unit/service/test_admin_reads.py::test_journal_tail_is_sequence_bounded_and_never_exports_private_payload',
    'tests/unit/service/test_admin_reads.py::test_async_read_queues_on_actual_writer_without_blocking_event_loop',
    'tests/unit/service/test_admin_reads.py::test_read_wait_budget_and_cancellation_do_not_turn_late_reads_into_writes',
]
(HERE/'parent-native-selectors.json').write_text(json.dumps(dict(source=manifest['head'],selectors=selectors,expected_cases=37,scope='failed12 +new19 +actually affected6; no original38/1422-wide replay or whole-gate upgrade'),indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I','-B',str(ROOT/'.cache/p6-full-closure/frozen_native_p5_boundary.py'),'pytest',str(FROZEN),'P5-READ-BOUNDARY-FAILED-NEW-AFFECTED','B',*selectors],check=True)
