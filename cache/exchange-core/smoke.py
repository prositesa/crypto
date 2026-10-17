import typing
from trader.adapters.base.interface import ExchangeAdapter, READ_METHODS
from trader.adapters.base.readonly import prove_read_only, ReadOnlyAdapterView, public_surface
cap = prove_read_only(ExchangeAdapter)
print(cap.public_names)
print(sorted(typing.get_protocol_members(ExchangeAdapter)))
print(prove_read_only(ReadOnlyAdapterView).public_names)
from trader_domain.exchange_models import Order
o = Order(symbol="BTCUSDT", order_id=1, client_order_id="x", side="BUY", order_type="LIMIT", status="NEW", exchange_status="NEW", price="1.5", original_quantity="1", executed_quantity="0", reduce_only=False, close_position=False)
print(o.model_dump())
