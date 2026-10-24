"""One read-only native builder invocation; never generates expected fixture bytes."""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-ASSEMBLED/source'
OUT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(SOURCE / 'src'), str(SOURCE)]

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.gate_support import approved_case
from trader_domain.risk_verdict import check_record

case = entry_case()
answer = approved_case(case)
record = check_record(case[0], answer.verdict, prev_hash='0' * 64,
                      at_utc_ns=1_791_619_201_000_000_123)
raw = record.to_json().encode('ascii')
origins = []
for name, module in sorted(sys.modules.items()):
    if not (name.startswith('trader') or name.startswith('tests')):
        continue
    file = getattr(module, '__file__', None)
    if not file:
        continue
    path = Path(file).resolve()
    expected = path.is_relative_to(SOURCE.resolve())
    origins.append({'name': name, 'file': str(path), 'within_frozen_source': expected,
                    'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
assert all(row['within_frozen_source'] for row in origins)
(OUT / 'actual-current.json').write_bytes(raw)
result = {'status': 'READ_ONLY_NATIVE_BUILDER_COMPLETE', 'interpreter': sys.executable,
          'source': str(SOURCE), 'source_head': 'b9096e80e6332ed7c37cd08ca5c6979001ea9a80',
          'evaluation_utc_ns': case[1].now_utc_ns, 'record_utc_ns': record.at_utc_ns,
          'engine_version': case[5].engine_version, 'module_origins': origins,
          'record_sha256': hashlib.sha256(raw).hexdigest(), 'record_hash': record.record_hash,
          'record_bytes': len(raw), 'pytest_executions': 0}
(OUT / 'probe-receipt.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf8')
print(json.dumps({key: value for key, value in result.items() if key != 'module_origins'}))
