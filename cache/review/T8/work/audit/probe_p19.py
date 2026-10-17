import copy, importlib
from pathlib import Path
from trader.adapters.binance.parsing import decode_json, ParseFailure
from trader_domain.contract_family import ContractVenue
L = Path(r"C:\Users\NSDAA\CRYPTO\.cache\review\T8\live")
U = ContractVenue.USD_M
def load(n): return decode_json(next(L.glob(f"{n:02d}_*")).read_bytes())
m = importlib.import_module("pm_p19")
for bad in (5, ["BTCUSDT"], {"a": 1}, b"x" if False else 1.5):
    b = copy.deepcopy(load(5)[:3]); b[1]["symbol"] = bad
    r = m.parse_book_tickers_all(U, b, 1)
    print("book symbol", repr(bad), "-> rows kept", len(r.value.tops), "rejected", r.rejected)
    b = copy.deepcopy(load(8)[:3]); b[1]["symbol"] = bad
    r = m.parse_mark_prices(U, b, 1)
    print("mark symbol", repr(bad), "-> rows kept", len(r.value.ticks), "rejected", r.rejected)
