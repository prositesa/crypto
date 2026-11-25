"""Copy reviewed CACHE workflow and bind no execution until actual source facts arrive."""

from pathlib import Path
import hashlib
import json

B = Path(__file__).resolve().parent
R = B / 'v5-independent-e6da-diag-r3-producer'
A = B / 'v6-core-portal-host-import-current'
A.mkdir(exist_ok=False)
names = ('native_courier.py','native_bindings.py','run_current_diagnostic.py','component_ready.py','native_timing_projection.py','selfcheck.py')
for name in names:
    raw = (R / name).read_text(encoding='utf-8')
    if name in ('native_courier.py','native_bindings.py','run_current_diagnostic.py','component_ready.py'):
        raw = raw.replace('HEAD = "e6da23e7697c4a26d212c474536696e50880c976"', 'HEAD = "UNBOUND_CORRECTED_SOURCE"')
    if name in ('native_courier.py','run_current_diagnostic.py'):
        raw = raw.replace('p6-public-okx-main-01a20b61', 'p6-core-portal-host-import-01a20b61')
    if name == 'native_courier.py':
        raw = raw.replace('v5-independent-e6da-diag-r3-producer', A.name)
    if name == 'component_ready.py':
        raw = raw.replace('    _require(\n        before["head"] == HEAD', '    _require(HEAD != "UNBOUND_CORRECTED_SOURCE", "HOLD: corrected source/review/static/x86 not yet bound")\n    _require(\n        before["head"] == HEAD', 1)
    (A / name).write_text(raw, encoding='utf-8', newline='\n')
data = {'status': 'PREPARATION_UNBOUND_HOLD', 'parent_r3_manifest_sha256': hashlib.sha256((R/'MANIFEST.json').read_bytes()).hexdigest(), 'first_failure': str(B.parent / 'p6-independent-core-portal-diag-01a20b61/v1/NATIVE-FIRST-FAILURE.json'), 'awaiting_actual': ['corrected clean pushed source head and one-file source guard', 'same one-file review raw producer contract', 'actual bounded PG terminal raw output', 'current affected original x86 raw receipt and archived summary'], 'execution': 0, 'tracked_source_edits': False}
(A / 'PREPARATION-HOLD.json').write_text(json.dumps(data, indent=2)+'\n', encoding='utf-8')
print(str(A))
