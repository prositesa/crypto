"""Keep guarded v14 assembly stop; fix the formatted anchor before rebuilding."""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
old, copied = HERE / 'candidates-v13', HERE / 'candidates-v14'
assert all(p.read_bytes() == (copied / p.relative_to(old)).read_bytes() for p in old.rglob('*.py'))
(HERE / 'v14-assembly-guarded-stop.json').write_text(json.dumps({
    'status': 'STOP_BEFORE_SOURCE_WRITE_FORMATTED_ANCHOR_NOT_MATCHED',
    'all7_equal_v13': True,
    'helper_sha256': hashlib.sha256((HERE / 'matrix_native_v14.py').read_bytes()).hexdigest(),
}, indent=2)+'\n', encoding='utf-8')
text = (HERE / 'matrix_native_v14.py').read_text(encoding='utf-8').replace('candidates-v14', 'candidates-v15')
text = text.replace("'        if not _nq_current(self, invocation) or _NQ_CONTROLLER_CAPTURE(own[\"_controller\"]) is not expected:'", "'            not _nq_current(self, invocation)'")
text = text.replace("'        if not lease[_NQ_L_CURRENT]() or _NQ_CONTROLLER_CAPTURE(own[\"_controller\"]) is not expected:'", "'            not lease[_NQ_L_CURRENT]()'")
(HERE / 'matrix_native_v15.py').write_bytes(text.encode())
exec(compile(text, str(HERE / 'matrix_native_v15.py'), 'exec'))
