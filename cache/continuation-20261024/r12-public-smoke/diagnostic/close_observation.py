"""Seal observed failures and a bounded source-only proposal; no project imports or execution."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SMOKE = HERE.parent
ARCHIVE = HERE.parents[1] / 'linux-archives/P4-INDEP-BASELINE'
SOURCE = ARCHIVE / 'source'


def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    with path.open('xb') as stream:
        stream.write((json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii'))


limits_path = SMOKE / 'runs/limits/result.json'
check_path = SMOKE / 'runs/check/result.json'
diag_path = HERE / 'actual/result.json'
limits, check, diag = (read(path) for path in (limits_path, check_path, diag_path))
events = read(HERE / 'actual/diagnostic.json')
raw = (HERE / 'actual/raw.log').read_text(encoding='utf-8')
original_raw = (SMOKE / 'runs/check/raw.log').read_text(encoding='utf-8')
assert 'error: unexpected ValueError; nothing was stored or sent' in original_raw
assert 'error: unexpected MarketRestError; nothing was stored or sent' in raw
assert check['actual_cli_exit'] == diag['actual_diagnostic_cli_exit'] == 4
assert limits['actual_cli_exit'] == 0
assert events['exception_counts'] == {'observed_exception_events': 0, 'observer_failures': 0}
assert not events['last_exception_events'] and not events['risk_boundary_exceptions']
assert diag['all_source_files_unchanged'] and diag['source_files'] == 1275
assert check['source_files_unchanged'] and limits['source_files_unchanged']
manifest = read(ARCHIVE / 'manifest.json')
for entry in events['actual_loaded_native_modules'].values():
    assert entry['sha256'] == manifest['files'][entry['path'].removeprefix('/work/')]

rels = (
    'src/trader/admin/ctl/risk_wiring.py', 'src/trader/admin/ctl/risk_render.py',
    'src/trader/admin/ctl/risk.py', 'src/trader/admin/ctl/exit_codes.py',
    'src/trader/admin/ctl/virtual_account.py', 'src/trader_domain/market_ports.py',
    'src/trader/adapters/binance/market_client.py', 'src/trader/marketdata/session.py',
    'src/trader/risk/inputs.py', 'src/trader/risk/engine.py',
    'tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py',
)
receipt = {
    'status': 'SOURCE_PROPOSAL_OPEN_ORIGINAL_VALUEERROR_NOT_REPRODUCED_BY_ONE_DIAGNOSTIC',
    'source_head': manifest['head'], 'source_manifest': pin(ARCHIVE / 'manifest.json'),
    'original_limits': pin(limits_path), 'original_check': pin(check_path),
    'one_failure_only_diagnostic': pin(diag_path), 'diagnostic_payload': pin(HERE / 'actual/diagnostic.json'),
    'trace_source': pin(HERE / 'trace_cli.py'), 'launcher': pin(HERE / 'launch.py'),
    'trace_source_review': pin(HERE / 'source-review.json'), 'sealed_plan': pin(HERE / 'launch-plan.json'),
    'results': {
        'limits': {'cli_exit': 0, 'native_seconds': limits['native_cli_seconds_rounded'], 'accepted_local_command_only': True},
        'original_check': {'cli_exit': 4, 'native_seconds': check['native_cli_seconds_rounded'], 'masked_class': 'ValueError', 'exact_cause_unknown': True, 'printed_weight': None},
        'diagnostic_check': {'cli_exit': 4, 'native_seconds': diag['native_diagnostic_seconds_rounded'], 'masked_class': 'MarketRestError', 'ValueError_ValidationError_events': 0, 'observer_failures': 0, 'loaded_native_module_origins': len(events['actual_loaded_native_modules']), 'all_origins_match_source': True},
    },
    'all1275_immutable_source_files_unchanged_for_all_actual_runs': True,
    'scope_honesty': 'Diagnostic run encountered a DIFFERENT native public-read failure. Its empty ValueError/ValidationError event lists do not diagnose the original ValueError or prove the observer captured a missing exception. No network rerun is authorized or performed after this observation. Original CLI4 and weight UNKNOWN remain RED/open. The diagnostic timing/origins cannot be donated to the exact original command.',
    'source_pins': {rel: pin(SOURCE / rel) for rel in rels},
    'proven_source_findings': [
        {
            'id': 'PUBLIC_READ_FAILURE_ESCAPES',
            'file': 'src/trader/admin/ctl/risk_wiring.py', 'lines': [365, 376, 385, 409],
            'fact': 'All four kinds of direct bootstrap public reads await declared native MarketRest methods without handling MarketRestError. That specific documented expected failure propagates through R12CheckWiring.check to run_risk generic exit4.',
            'contract': 'src/trader_domain/market_ports.py:383-410,450-455; market_client._fail/_get:621-708; run_risk:1089-1094',
            'runtime_evidence_limit': 'Diagnostic actual masked class matches MarketRestError; which read/fault/status failed was not captured by the deliberately ValueError-only observer.',
        },
        {
            'id': 'MISSING_CORRECTED_CLOCK_BEFORE_PREVIEW',
            'file': 'src/trader/admin/ctl/risk_wiring.py', 'lines': [198, 201, 390, 528],
            'fact': 'HubRiskInputs.now raises exact ValueError when its RepositoryClock legitimately returns None. Bootstrap history and pre-engine paper_account_of call now before RiskEngine can return its fail-closed preview. Native RepositoryClock deliberately never substitutes uncorrected host time.',
            'contract': 'src/trader/risk/inputs.py:1911-1929; src/trader/risk/virtual_account.py:108-159',
            'runtime_evidence_limit': 'Reachable typed-unavailability source path, not observed original cause.',
        },
        {
            'id': 'NONTRADING_DEPTH_PRECONDITION_MISSING',
            'file': 'src/trader/admin/ctl/risk_wiring.py', 'lines': [407, 408, 409],
            'fact': 'Caller checks only snapshot existence. Native MarketHub.depth_snapshot additionally requires a listed TRADING record and raises ValueError for a nontrading existing row. A known nontrading instrument should remain subject to native status refusal rather than crash optional depth collection.',
            'contract': 'src/trader/marketdata/session.py:928-944',
            'runtime_evidence_limit': 'Proven caller-contract mismatch by inspection, not observed original cause/BTC status assertion.',
        },
    ],
    'bounded_repair_proposal_not_applied': {
        'minimal_source_scope': ['src/trader/admin/ctl/risk_wiring.py'],
        'test_scope': ['tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py'],
        'ABI': 'No CheckResult/risk.py/renderer/exit-code ABI changes. CheckResult still requires a genuine RiskVerdict. No verdict remains exit4. A missing public fact reaches the actual engine and only its real computed refusal/unchanged exit mapping can produce3.',
        'public_reads': 'Handle only declared MarketRestError at the specific OPTIONAL public read boundaries. Leave the corresponding input absent and record a fixed operation/fault label in per-run inputs public-read gaps, combined with existing CheckResult.public_data_gaps. Missing risk listing stops its venue retry; missing schedule stays None; missing bars/depth is not converted to observations. Do not retry throttles/bans or reuse failed/consumed payloads. With native corrected clock/graph intact, continue actual collector/evaluator so existing reasons decide.',
        'clock': 'Preserve RepositoryClock None as native unavailability/exit4 before real preview. Never substitute SystemClock.now_utc_ns/default facts or synthesize a verdict/report returning3. Root explicitly rejected the earlier draft no-verdict3 idea; it was never applied or run.',
        'depth': 'Require snapshot.record.is_trading before optional depth_snapshot; otherwise retain missing depth and let native instrument status/unknown facts refuse. Do not catch arbitrary ValueError from malformed levels/calculation or alter native depth validations.',
        'fault_policy_boundary': 'Only the documented MarketRestError of optional reads may be retained as missing input, with exact controlled fault label. No blanket except Exception/ValueError or forced status3. Native initial clock/genesis/config establishment failures, internal missing virtual guard/book/config identity failures and unrelated ValueError/TypeError stay CLI4. Local MarketRestFault.REJECTED preconditions should have explicit policy/control so a programming error is not silently relabeled.',
        'meaningful_new_controls': [
            'Actual ScenarioRiskWiring with PublicScenarioHttp HTTP503/429/unreadable optional endpoint, initial clock/catalog valid, reaches actual computed native refusal with actual charged weight and no favorable facts/state writes.',
            'RepositoryClock None remains4 and never uses host time; guard/book structural defects remain4.',
            'Existing nonTRADING listed row does not request depth and remains refused by native status.',
            'Unrelated ValueError or TypeError at native calculation remains masked CLI4; no broad normalization.',
            'Local MarketRestFault.REJECTED precondition is not silently accepted as a public availability result.',
        ],
    },
    'remaining_acceptance_debt': [
        'Original ValueError exact cause remains unknown; do not claim reproduced/fixed without an actual causal offline witness or later fresh ordinary operator run.',
        'Actual risk check must terminate with truthful native report and acceptable status; original CLI4 is not accepted exit3.',
        'No actual weight line was printed; rolling60s own_in_window and cumulative whole-run<40 remain unknown, not0.',
        'Production rolling24h volume/last price/independent funding pair gaps stay explicit.',
        'Diagnostic-only loaded module origins are separate from exact original unwrapped CLI provenance.',
    ],
    'network_check_runs': {'original_operator': 1, 'failure_only_diagnostic': 1, 'additional_after_diagnostic': 0},
    'limits_replays': 0, 'source_test_gate_limit_default_router_or_credential_changes': 0,
    'phase4_complete_or_user_personal_acceptance': False,
}
path = HERE / 'observation-and-repair-proposal.json'
save(path, receipt)
print(json.dumps({'status': receipt['status'], 'receipt': pin(path), 'source_unchanged': True, 'network_reruns': 0}))
