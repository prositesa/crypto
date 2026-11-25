from pathlib import Path
import json

base = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/writer-cost-baseline')
for suffix in ('B', 'NB'):
    value = json.loads((base / ('DIAG-P5-CAUSE-d62a92-' + suffix) / 'after-measured.json').read_text())
    cpu = value['finite_cpu_profiles']
    rows = {}
    for key, item in cpu['profiles'].items():
        rows[key] = {name:item[name] for name in ('state', 'admitted_originals', 'completed_originals', 'dropped_calls', 'partial')}
        for field in ('top_cumulative_cpu', 'top_self_cpu'):
            rows[key][field] = [{name:row[name] for name in ('filename','function','calls','cumulative_cpu_s','self_cpu_s')} for row in item[field][:10]]
    print(json.dumps({'suffix':suffix,'spans':value['protection_prelude']['async_spans'],'profiles':rows,'diagnostic_errors':cpu['diagnostic_errors'],'errors':value['errors']},indent=2))
