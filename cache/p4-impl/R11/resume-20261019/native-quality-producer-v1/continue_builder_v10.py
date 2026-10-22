"""Record failed guarded assembly; use an exact whole-line import anchor."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
proof = {p.relative_to(HERE / 'candidates-v9').as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
         for p in sorted((HERE / 'candidates-v9').rglob('*.py'))}
assert all(hashlib.sha256((HERE / 'candidates-v8-unfixed' / n).read_bytes()).hexdigest() == h for n,h in proof.items())
(HERE / 'assembly-v9-guarded-stop.json').write_bytes((json.dumps({
    'status': 'BUILDER_STOP_BEFORE_ANY_TRANSFORMED_SOURCE_WRITE',
    'cause': 'Import anchor substring also occurred in existing type annotation; whole-line anchor required.',
    'copied7_exactly_equal_unfixed_v8': proof, 'runtime': False,
}, indent=2) + '\n').encode())
text = (HERE / 'prepare_fixed_v9.py').read_text(encoding='utf-8')
text = text.replace("HERE / 'candidates-v9'", "HERE / 'candidates-v10'")
text = text.replace("once(text, '    _ProducerInvocation,', '    _ProducerInvocation,\\n    _ProducerCompletion,\\n    _ProducerSlot,')", "once(text, '\\n    _ProducerInvocation,\\n', '\\n    _ProducerInvocation,\\n    _ProducerCompletion,\\n    _ProducerSlot,\\n')")
target = HERE / 'prepare_fixed_v10.py'
assert not target.exists()
target.write_bytes(text.encode())
