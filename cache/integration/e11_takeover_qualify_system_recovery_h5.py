import hashlib
import json
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1'
p = Q / 'SYSTEM_STARTUP_NATIVE_RECOVERY_PREFLIGHT_E11.json'
raw = p.read_bytes()
historical = Q / 'SYSTEM_STARTUP_PREFLIGHT_H5_ADDRESS_UNQUALIFIED_HISTORICAL.json'
assert not historical.exists()
historical.write_bytes(raw)
data = json.loads(raw.decode('utf-8'))
rows = json.loads((W / 'tests/hardening/h5/rows/exec.json').read_text(encoding='utf-8'))
assert type(rows) is list
selected = [r for r in rows if r.get('module') == 'trader.execution.engine']
assert selected
source = (W / 'src/trader/execution/engine.py').read_text(encoding='utf-8')
qualified = [{'id': r['id'], 'kind': r['kind'], 'module': r['module'], 'anchor_count': source.count(r['anchor']) if type(r.get('anchor')) is str else None, 'killing': r.get('killing')} for r in selected]
data['hardening_disposition']['actual_engine_h5_rows_static'] = qualified
data['hardening_disposition']['catalogue_qualification'] = {'catalogue_rows': len(rows), 'selected_engine_rows': len(selected), 'grammar': 'Actual row.module is dotted module name trader.execution.engine, not src/... filesystem path. No empty selection is a complete inventory.', 'historical_bad_selector_packet': str(historical), 'historical_sha256': hashlib.sha256(raw).hexdigest(), 'limits': 'Anchor counts only, not native H5 baseline/kill acceptance.'}
p.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
print('SHA256', hashlib.sha256(p.read_bytes()).hexdigest())
print('ENGINE_ROWS', json.dumps(qualified))
