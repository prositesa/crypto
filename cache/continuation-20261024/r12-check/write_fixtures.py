import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from tests.unit.risk.support import make_intent
from tests.unit.risk.input_support import make_position
from trader_domain.virtual_account import VirtualStaticPosition

target = Path('tests/integration/risk/data')
base = dict(
    origin='MANUAL', authority_ref=None, authority_kind=None,
    authority_valid_until_utc_ns=None, authority_scope=None,
    entry_price='1000', invalidation_price='985', created_utc_ns=1792800000000000000,
    sizing={'basis': 'RISK_FRACTION', 'value': '0.00015'},
    protection={'stop': {'trigger_price': '985', 'working_type': 'MARK_PRICE'},
                'take_profits': [], 'trailing': None},
)
for filename, change in (
    ('intent_btc_long.json', {}),
    ('intent_tradfi_long.json', {'symbol': 'TSLAUSDT', 'reference_symbol': 'TSLAUSDT'}),
    ('intent_coinm_long.json', {'symbol': 'BTCUSD_PERP', 'reference_symbol': 'BTCUSDT', 'venue': 'COIN_M'}),
):
    intent = make_intent(**{**base, **change})
    (target / filename).write_text(intent.model_dump_json(indent=2) + '\n', encoding='utf-8')
rows = []
for symbol in ('BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'SOLUSDT'):
    held = make_position(
        symbol=symbol, quantity=Decimal('0.1'), entry_price=Decimal('1000'),
        liquidation_price=Decimal('500'), isolated_wallet=Decimal('50'), stop_price=Decimal('985'),
    )
    row = VirtualStaticPosition(
        held=held, contract_size=None, margin_usd_price=Decimal(1),
        predicted_funding_rate=Decimal(0), last_funding_rate=Decimal(0),
    )
    rows.append(dict(held=json.loads(row.held.model_dump_json()), contract_size=None,
                     margin_usd_price='1', predicted_funding_rate='0', last_funding_rate='0'))
(target / 'book_four_longs.json').write_text(json.dumps(rows, indent=2) + '\n', encoding='utf-8')
