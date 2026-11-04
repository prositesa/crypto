from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/p6-full-closure/p5-venue-refusal-classification-20261104'
sources = ['src/trader/adapters/bybit/outcomes.py', 'src/trader/adapters/okx/outcomes.py']
for name in sources:
    path = out / 'original' / name
    path.parent.mkdir(parents=True, exist_ok=True)
    assert not path.exists()
    path.write_bytes((root / name).read_bytes())
bybit = (root / sources[0]).read_text(encoding='utf-8')
old = '    {10001, 10002, 10006, 10018, 110003, 110004, 110007, 110012, 110017, 110094}\n'
assert bybit.count(old) == 1
bybit = bybit.replace(old, old.rstrip('\n') + '\n    | {110009, 110092, 110093}  # DOC V5 error: stop-count and invalid trigger direction.\n')
okx = (root / sources[1]).read_text(encoding='utf-8')
old = 'WRITE_CONFLICT_CODES: Final = frozenset({51016, 50071, 51400, 51503, 51603})'
assert okx.count(old) == 1
okx = okx.replace(old, 'WRITE_CONFLICT_CODES: Final = frozenset({51016, 51065, 50071, 51400, 51503, 51603})')
old = '"""State conflict (51016: the clOrdId already exists): query the order by its id."""'
okx = okx.replace(old, '"""State conflict: 51016/51065 identifier collisions require a query, never a resend guess."""')
old = '    | {54031, 54094, 51155, 59113}\n'
assert okx.count(old) == 1
okx = okx.replace(old, old + '    | {50036, 50037, 51112, 51134}  # DOC V5: request expiry and close constraints.\n')
old = '    {50102, 50110, 50105, 50100, 50119, 51024} | set(range(50111, 50115)) | {50027, 50028, 50029}\n'
assert okx.count(old) == 1
okx = okx.replace(old, '    {50102, 50110, 50105, 50100, 50119, 50120, 51024}\n    | set(range(50111, 50115))\n    | {50027, 50028, 50029}\n')
bybit_tests = '''"""DOC Bybit V5 error refusals; no venue request or retry authority.

https://bybit-exchange.github.io/docs/v5/error, checked 2026-11-04.
"""

import json

import pytest

from trader.adapters.bybit.outcomes import bybit_write_latch, classify_bybit_write
from trader_domain.contract_family import ContractVenue
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_write_binding import WriteOperation


@pytest.mark.parametrize("code", [110009, 110092, 110093])
@pytest.mark.parametrize("operation", [WriteOperation.ORDER_NEW, WriteOperation.ORDER_AMEND])
def test_documented_stop_count_and_wrong_trigger_side_are_definite_refusals(
    code: int, operation: WriteOperation
) -> None:
    body = json.dumps({"retCode": code, "retMsg": "untrusted message DATA"})
    result = classify_bybit_write(operation, 200, body)
    assert result.outcome_class is OutcomeClass.REJECTED
    assert result.rule == "write:rejected_other"
    assert result.exchange_code == code
    assert result.segment is ContractVenue.BYBIT_LINEAR
    assert not result.data_trustworthy
    assert not result.clock_resync_required
    assert not result.read_retry_allowed
    assert bybit_write_latch(result) is None
    assert "untrusted message DATA" not in repr(result)


@pytest.mark.parametrize("code", [110009, 110092, 110093])
@pytest.mark.parametrize(
    ("status", "kind"),
    [(403, OutcomeClass.RATE_LIMITED), (429, OutcomeClass.RATE_LIMITED),
     (400, OutcomeClass.INDETERMINATE), (500, OutcomeClass.INDETERMINATE),
     (503, OutcomeClass.INDETERMINATE)],
)
def test_new_ret_codes_never_override_original_http_uncertainty_or_ban(
    code: int, status: int, kind: OutcomeClass
) -> None:
    result = classify_bybit_write(WriteOperation.ORDER_NEW, status, json.dumps({"retCode": code}))
    assert result.outcome_class is kind
    assert not result.data_trustworthy
    assert not result.read_retry_allowed


@pytest.mark.parametrize(
    ("body", "kind"),
    [('{"retCode":"110092"}', OutcomeClass.INDETERMINATE),
     ('{"retCode":true}', OutcomeClass.INDETERMINATE),
     ('{"retCode":110092,"retCode":0}', OutcomeClass.INDETERMINATE),
     ('{"retCode":119999}', OutcomeClass.INDETERMINATE),
     ('{"retCode":110072}', OutcomeClass.STATE_CONFLICT)],
)
def test_malformed_unknown_and_duplicate_identifier_answers_keep_query_uncertainty(
    body: str, kind: OutcomeClass
) -> None:
    result = classify_bybit_write(WriteOperation.ORDER_NEW, 200, body)
    assert result.outcome_class is kind
    assert not result.read_retry_allowed
    assert bybit_write_latch(result) is None
'''
okx_tests = '''"""DOC OKX trading V5 refusals and duplicate-algo uncertainty; no live venue call.

https://www.okx.com/docs-v5/en/ error tables and Transaction Timeouts, 2026-11-04.
"""

import json

import pytest

from trader.adapters.base.gate_face import Latch, LatchKind
from trader.adapters.okx.outcomes import classify_okx_write, okx_write_latch
from trader_domain.contract_family import ContractVenue
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_write_binding import WriteOperation


def refusal(code: int, *, item: bool) -> str:
    if item:
        return json.dumps({"code": "1", "msg": "DATA", "data": [{"sCode": str(code)}]})
    return json.dumps({"code": str(code), "msg": "untrusted message DATA"})


@pytest.mark.parametrize("code", [50036, 50037, 51112, 51134])
@pytest.mark.parametrize("item", [False, True])
@pytest.mark.parametrize("operation", [WriteOperation.ORDER_NEW, WriteOperation.ALGO_NEW])
def test_documented_expired_requests_and_close_constraints_are_definite_refusals(
    code: int, item: bool, operation: WriteOperation
) -> None:
    result = classify_okx_write(operation, 200, refusal(code, item=item))
    assert result.outcome_class is OutcomeClass.REJECTED
    assert result.rule == "write:rejected_other"
    assert result.exchange_code == code
    assert result.segment is ContractVenue.OKX_SWAP
    assert not result.data_trustworthy
    assert not result.clock_resync_required
    assert not result.read_retry_allowed
    assert okx_write_latch(result) is None
    assert "untrusted message DATA" not in repr(result)


@pytest.mark.parametrize("item", [False, True])
def test_missing_function_permission_halts_instead_of_polling_or_resending(item: bool) -> None:
    result = classify_okx_write(WriteOperation.ORDER_NEW, 200, refusal(50120, item=item))
    assert result.outcome_class is OutcomeClass.AUTH_OR_CLOCK
    assert result.rule == "write:auth_clock"
    assert result.exchange_code == 50120
    assert okx_write_latch(result) == Latch(LatchKind.HALT, None)
    assert not result.clock_resync_required
    assert not result.read_retry_allowed


@pytest.mark.parametrize("item", [False, True])
def test_duplicate_algo_identifier_requires_reconciliation_and_never_certain_nonexecution(
    item: bool,
) -> None:
    result = classify_okx_write(WriteOperation.ALGO_NEW, 200, refusal(51065, item=item))
    assert result.outcome_class is OutcomeClass.STATE_CONFLICT
    assert result.rule == "write:state_conflict"
    assert result.exchange_code == 51065
    assert not result.data_trustworthy
    assert not result.read_retry_allowed
    assert okx_write_latch(result) is None


@pytest.mark.parametrize("code", [50120, 50036, 51065])
@pytest.mark.parametrize(
    ("status", "kind"),
    [(429, OutcomeClass.RATE_LIMITED), (500, OutcomeClass.INDETERMINATE),
     (503, OutcomeClass.INDETERMINATE)],
)
def test_new_codes_never_upgrade_server_or_rate_answers(
    code: int, status: int, kind: OutcomeClass
) -> None:
    result = classify_okx_write(WriteOperation.ALGO_NEW, status, refusal(code, item=False))
    assert result.outcome_class is kind
    assert not result.data_trustworthy
    assert not result.read_retry_allowed
    assert okx_write_latch(result) is None


@pytest.mark.parametrize(
    "body",
    ['{"code":"0","data":[{"sCode":"51065"}]}',
     '{"code":"1","data":[{"sCode":"50037"},{"sCode":"0"}]}',
     '{"code":"1","data":[{"sCode":"50120"},{}]}',
     '{"code":50120}', '{"code":"50120","code":"0"}',
     '{"code":"59999"}', '{"code":"1","data":[{"sCode":51065}]}'],
)
def test_malformed_mixed_success_and_unknown_answers_never_become_certain(body: str) -> None:
    result = classify_okx_write(WriteOperation.ALGO_NEW, 200, body)
    assert result.outcome_class is OutcomeClass.INDETERMINATE
    assert not result.read_retry_allowed
    assert okx_write_latch(result) is None
'''
files = {sources[0]: bybit, sources[1]: okx,
         'tests/unit/adapters/bybit/test_write_refusal_catalogue.py': bybit_tests,
         'tests/unit/adapters/okx/test_write_refusal_catalogue.py': okx_tests}
for name, content in files.items():
    path = out / 'files' / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode('utf-8'))
pins = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in (
    *sources, 'src/trader/adapters/base/gate_face.py', 'src/trader_domain/outcomes.py',
    'src/trader_domain/venue_write_binding.py', 'tests/unit/adapters/bybit/test_trade_face.py',
    'tests/unit/adapters/okx/test_trade_face.py', 'pyproject.toml', 'requirements.lock', 'requirements-dev.lock',
)}
plans = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in (
    '.cache/mv-design/PLAN.md', '.cache/fv-design/PLAN.md', '.cache/p5-design/PLAN.md',
    'docs/spec/RULES-PRECEDENCE.md',
)}
(out / 'readonly-input-pins.json').write_bytes((json.dumps({'files': pins, 'plans': plans, 'effective_owner': 'ROOT01a187fc/native_ej_existing; MV17/18 write outcome catalogues, FV MV AMENDMENT (FV-L9 grants remain); Claude MV16 tests-only disjoint', 'scope': 'Recognize documented refusal codes in existing allowed-segment classifier; no new product enablement, grants or retries'}, indent=2) + '\n').encode('utf-8'))
notes = {'checked_date': '2026-11-04', 'sources': [
    {'url': 'https://bybit-exchange.github.io/docs/v5/error', 'codes': {'110009': 'conditional/stop order count limit', '110092': 'rising trigger requested below/equal current price', '110093': 'falling trigger requested above/equal current price'}, 'inference': 'These request constraints give existing REJECTED classification; no automatic retry authority'},
    {'url': 'https://www.okx.com/docs-v5/en/', 'sections': ['API error codes', 'Trade error codes', 'Transaction Timeouts'], 'codes': {'50120': 'key lacks permission for requested API operation; existing auth HALT class', '50036': 'request deadline precedes current server time', '50037': 'expired request; transaction-timeout rule discards requests beyond expTime', '51112': 'close size exceeds available position size', '51134': 'close request conflicts with reduce-only holdings/pending-order constraints', '51065': 'algo client identifier collision; prior order state needs reconciliation'}, 'inference': 'Four request/close constraints REJECTED; permission AUTH_OR_CLOCK/HALT; duplicate STATE_CONFLICT, no nonexecution or resend assertion'},
    {'url': 'https://bybit-exchange.github.io/docs/v5/order/create-order', 'section': 'Response parameters', 'inference': 'Success acknowledgement remains asynchronous; no classifier/ACK/fill change'},
], 'primary_sources_only': True, 'no_exchange_api_call': True, 'wording': 'Paraphrases of selected error semantics, not a mirrored full manual'}
(out / 'OFFICIAL-DOC-SEMANTICS.json').write_bytes((json.dumps(notes, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'files': list(files), 'plans': plans, 'source_before': {name: pins[name] for name in sources}}))
