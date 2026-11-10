from pathlib import Path
import ast
import hashlib
import json
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
normal = R / sys.argv[1]
assert normal.is_relative_to(R / '.cache/p6-full-closure') and '..' not in normal.parts
N = Path('\\\\?\\' + str(normal))
actual_raw = (N / 'ROOT_ACTUAL_RESULT.json').read_bytes()
actual = json.loads(actual_raw)
assert actual['label'].startswith('DIAG-PAPER-') and actual['outcomes']['failed'] == 1
raw = (N / 'actual-results/router-pytest-A.log').read_text(encoding='utf-8')
lines = [line for line in raw.splitlines() if line.startswith('E ') and 'Failed: actual native history/quality unavailable;' in line]
assert lines
fields = dict(item.split('=', 1) for item in lines[0].split('; ')[1:] if '=' in item)
scalar_names = ('coverage_count', 'coverage_incomplete', 'coverage_gaps', 'required_days', 'http_pages', 'state', 'snapshots_requested', 'snapshots_loaded', 'snapshots_failed', 'boot_started', 'boot_complete', 'boot_partial', 'boot_pages')
values = {name: fields.get(name, 'UNMEASURED') for name in scalar_names}
quality = json.loads(fields['paired_quality'])
trace = json.loads(fields['original_http_trace'])
pages = trace['page_observation']
rows = []
for row in pages['rows']:
    rows.append({key: row[key] for key in ('slot', 'task_ordinal', 'request', 'fault', 'http_receipt', 'publication', 'history_merge', 'store_return') if key in row})
summary = {'head': actual['head'], 'result_sha256': hashlib.sha256(actual_raw).hexdigest(), 'outcomes': actual['outcomes'], 'seconds': actual['seconds'], 'scalars': values, 'reasons': ast.literal_eval(fields['reasons']), 'codes': ast.literal_eval(fields['codes']), 'paired_quality': quality, 'critical': ast.literal_eval(fields['critical']), 'history_pages': ast.literal_eval(fields['history_pages']), 'http_trace': {'overflow': trace['overflow'], 'max_concurrent': trace['max_concurrent'], 'cost_observer_enabled': trace['cost_observer_enabled'], 'monitoring_masks_qualified': trace['monitoring_masks']['qualified'], 'page_grade': pages['grade'], 'page_overflow': pages['overflow'], 'page_ambiguous': pages['unsupported_or_ambiguous'], 'rows': rows}, 'limits': 'Existing bounded DATA observations only; no latency improvement, exclusive cause, accepted order or whole phase claim'}
out = N / 'ROOT_PAPER_FRONTIER_DATA.json'
assert not out.exists()
out.write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
print(json.dumps(summary, ensure_ascii=False, indent=2))
print('FRONTIER_SHA256', hashlib.sha256(out.read_bytes()).hexdigest())
