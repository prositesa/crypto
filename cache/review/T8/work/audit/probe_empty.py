import copy
from pathlib import Path
from trader.adapters.binance.parse_market_rest import parse_mark_prices
from trader.adapters.binance.parsing import decode_json
from trader_domain.contract_family import ContractVenue
C = ContractVenue.COIN_M
body = decode_json(next(Path(r"C:\Users\NSDAA\CRYPTO\.cache\review\T8\live").glob("09_*")).read_bytes())
delivery = next(r for r in body if r["nextFundingTime"] == 0)
for key in ("lastFundingRate", "estimatedSettlePrice", "interestRate"):
    for value in ("", None):
        b = copy.deepcopy(body); row = next(r for r in b if r["symbol"] == delivery["symbol"]); row[key] = value
        r = parse_mark_prices(C, b, 1)
        print(f"{delivery['symbol']}.{key} = {value!r:5} -> ticks={len(r.value.ticks)} rejected={r.rejected} samples={r.samples}")
