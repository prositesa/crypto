"""One developer compatibility capture; Linux must independently check its literals."""
import hashlib
import importlib.util
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-phase4-integration')
OUT = Path(__file__).resolve().parent
PREIMAGE = OUT / 'before/src/trader_domain/risk_replay.py'
PIN = '03bd62e805ceecf5043041db883f493cf303b26ee3873020071b6978d9285518'
assert hashlib.sha256(PREIMAGE.read_bytes()).hexdigest() == PIN
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / 'src'), str(ROOT)]
spec = importlib.util.spec_from_file_location('trader_domain.risk_replay', PREIMAGE)
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
assert Path(module.__file__).resolve() == PREIMAGE

from tests.unit.risk.family_support import family_case, family_spec
from trader_domain.contract_family import ContractFamily
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_records import GENESIS_HASH

case = family_case(family_spec('BTC', ContractFamily.CRYPTO_PERPETUAL),
                   price=Decimal(100), notional=Decimal(100))
v1 = module.DecisionContext.capture(*case, record_prev_hash=GENESIS_HASH,
                                   record_at_utc_ns=case[1].now_utc_ns)
v2 = module.DecisionContextV2.capture(*case, original_ceiling=case[5].ceiling,
    original_guard=case[5].guard, expected_answer=evaluate(*case), release_sha256='d' * 64,
    record_prev_hash=GENESIS_HASH, record_at_utc_ns=case[1].now_utc_ns)
pins = {}
for name in sorted(sys.modules):
    loaded = sys.modules[name]
    file = getattr(loaded, '__file__', None)
    if file is not None and name.startswith(('tests.unit.risk.', 'trader_domain.')):
        path = Path(file).resolve()
        if path.suffix == '.py':
            pins[name] = {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
proof = {'purpose': 'WINDOWS_DEVELOPER_PROBE_NOT_NATIVE_ACCEPTANCE',
         'python': sys.version, 'preimage_sha256': PIN, 'module_origin': str(module.__file__),
         'source_and_fixture_pins': pins, 'contexts': {}}
for label, context in [('v1', v1), ('v2', v2)]:
    data = context.to_bytes()
    target = OUT / ('legacy-preimage-' + label + '.json')
    assert not target.exists()
    target.write_bytes(data)
    proof['contexts'][label] = {'context_hash': context.context_hash,
        'bytes_sha256': hashlib.sha256(data).hexdigest(), 'bytes_length': len(data),
        'path': str(target)}
(OUT / 'legacy-preimage-probe.json').write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'preimage_sha256': PIN, 'contexts': proof['contexts']}, indent=2))
