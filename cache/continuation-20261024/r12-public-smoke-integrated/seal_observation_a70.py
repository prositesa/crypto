"""Observe only the completed exact A70 public command; no imports/network/retry."""
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
RUN = HERE / 'runs/P4-R12-PUBLIC-A70'
ACTUAL = RUN / 'actual'


def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


result = json.loads((ACTUAL / 'result.json').read_bytes())
raw = (ACTUAL / 'raw.log').read_bytes()
masked = re.findall(r'^error: unexpected ([A-Za-z_][A-Za-z_0-9]*); nothing was stored or sent$', raw.decode('utf-8').split('LINUX-GATE-RESULT')[0], re.MULTILINE)
assert masked == ['ValueError']
assert result['actual_cli_exit'] == 4 and result['container_exit'] == 1
assert result['all_source_files_unchanged'] and result['native_snapshot_count_matches_manifest']
assert result['source_files'] == 1278 and result['printed_own_in_window'] is None
assert result['whole_run_below40_supported'] is None
receipt = {
    'status': 'EXACT_A70_PUBLIC_CHECK_EXIT4_VALUEERROR_WEIGHT_UNKNOWN_NO_AUTOMATIC_RETRY',
    'source_head': result['source_head'], 'manifest': result['manifest'],
    'sealed_plan': pin(RUN / 'launch-plan.json'), 'reviewed_runner': pin(HERE / 'runner.py'),
    'actual_result': pin(ACTUAL / 'result.json'), 'actual_raw': pin(ACTUAL / 'raw.log'),
    'actual_command': result['actual_command'], 'actual_cli_exit': 4, 'container_exit': 1,
    'native_command_seconds': result['native_cli_seconds_rounded'],
    'masked_exception_class': masked[0], 'exact_exception_file_line_cause': None,
    'verdict': None, 'codes': None, 'printed_weight': None,
    'cumulative_whole_run_weight': None, 'whole_run_under40': None,
    'unknown_not_zero': True, 'duration_also_exceeds_60s_weight_window': True,
    'all1278_source_files_unchanged': True, 'actual_snapshot_editable_install_context_verified': True,
    'actual_unwrapped_child_sysmodules_not_exported_not_fabricated': True,
    'full_raw_ASCII': all(byte < 128 for byte in raw),
    'same_readonly_bootstrap_image_resources_defaults_and_real_clock': True,
    'only_provisioning_delta': 'Previously reviewed secret-free bootstrap readonly bind; no trace/runpy/fake resources/default changes.',
    'concurrent_context': 'Root reported a separate V1 gate Docker process running concurrently; shared external IP exists. This command had a fresh private native pool. No global-IP/cumulative metric is invented.',
    'original59ac_and_failure_diagnostic_evidence_unchanged': True,
    'relationship_to_source_repair': 'Native13 and independent peer prove the scoped optional-public-read boundary repair. The same masked ValueError class recurred on this ordinary command; its original or current source cause is not established and is NOT declared repaired.',
    'phase4_public_smoke_acceptance': False, 'phase4_complete': False,
    'root_required_next_decision': 'Retain RED and unknowns. Diagnose only if root explicitly releases a bounded failure diagnostic or identifies an exact causal source fixture; no automatic network retry/source fix/exception normalization.',
    'limits_replays': 0, 'network_checks_in_this_integrated_run': 1, 'additional_network_attempts': 0,
    'source_or_credential_changes': 0, 'user_personal_acceptance': False,
}
target = ACTUAL / 'observation.json'
with target.open('xb') as stream:
    stream.write((json.dumps(receipt, indent=2, sort_keys=True) + '\n').encode('ascii'))
print(json.dumps({'observation': pin(target), 'raw': receipt['actual_raw'], 'status': receipt['status']}))
