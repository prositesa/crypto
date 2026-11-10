from pathlib import Path
import hashlib
import json
import re

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
N = Q / 'DIAG-PAPER-PAGE676-ARM-A'
actual = json.loads((N / 'ROOT_ACTUAL_RESULT.json').read_bytes())
assert actual['outcomes'] == {'error': 1, 'failed': 1} and actual['router']['removed'] and actual['included_RAW_and_all_metadata_before_after_exact']
source = R / '.claude/worktrees/run-quality-page676-paper1-arm/.cache/linux-gate/DIAG-PAPER-PAGE676-ARM-A/run-0001'
raw = (source / 'router-pytest-A.log').read_bytes()
lines = raw.decode('utf-8').splitlines()
messages = [line for line in lines if line.startswith('E ') and 'Failed: actual native history/quality unavailable' in line]
assert len(messages) == 1
message = messages[0]
decoder = json.JSONDecoder()
def object_after(marker):
    assert message.count(marker) == 1
    return decoder.raw_decode(message.split(marker, 1)[1])[0]
paired = object_after('paired_quality=')
trace = object_after('original_http_trace=')
page = trace['page_observation']
masks = trace['monitoring_masks']
assert masks['qualified'] and masks['global_active'] == 0 and len(masks['local_active']) == 14
assert not trace['cost_observer_enabled'] and trace['cost_measurement'] == 'UNMEASURED'
rows = []
for row in page['rows']:
    rows.append({key: row[key] for key in ('slot', 'request', 'validated_request', 'http_receipt', 'decoded_json', 'kline_page', 'publication', 'history_merge', 'store_return', 'fault') if key in row})
published = [row for row in rows if row.get('publication') == 'PUBLISHED']
inputs = {row[0]: row for row in paired['global_inputs']}
warnings = list(dict.fromkeys(line.strip()[:500] for line in lines if any(word in line for word in ('ResourceWarning:', 'PytestUnraisableExceptionWarning:'))))
result = {'head': actual['head'], 'label': actual['label'], 'status': 'ACTUAL_1FAIL_1TEARDOWN_ERROR_BEFORE_READINESS_P4_PRIMARY_MARKET; NOT_COPY_OR_PERFORMANCE_ACCEPTANCE', 'raw_sha256': hashlib.sha256(raw).hexdigest(), 'actual_result_sha256': hashlib.sha256((N / 'ROOT_ACTUAL_RESULT.json').read_bytes()).hexdigest(), 'source_and_cleanup': {key: actual[key] for key in ('identity', 'included_RAW_and_all_metadata_before_after_exact', 'router', 'pack', 'protected_physical')}, 'paired_quality': paired, 'monitoring_masks': masks, 'cost_measurement': trace['cost_measurement'], 'http_trace_overflow': trace['overflow'], 'page_grade': page['grade'], 'page_overflow': page['overflow'], 'unsupported_or_ambiguous': page['unsupported_or_ambiguous'], 'actual_published_pages': published, 'all_page_rows': rows, 'global_loop': inputs['LOOP_LAG'], 'global_breadth': inputs['BREADTH'], 'teardown_warnings': warnings, 'boot_pages': int(re.search(r'; boot_pages=(\d+);', message).group(1)), 'not_inferred': ['No sole CPU/TCP/observer cause', 'No performance benefit from uncontrolled old/new comparisons', 'No current accepted order/P4/PRIMARY/financial/phase credit', 'No absence of accepted pages from boot_pages=0'], 'original_message': message}
path = N / 'ROOT_PAGE676_FRONTIER.json'
assert not path.exists()
path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'actual_published': [{'frame': row['request']['timeframe'], 'count': row.get('store_return'), 'publication': row.get('publication')} for row in published], 'page_rows': len(rows), 'loop': inputs['LOOP_LAG'], 'breadth': inputs['BREADTH'], 'page_grade': page['grade'], 'teardown_warning_count': len(warnings), 'frontier_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}))
