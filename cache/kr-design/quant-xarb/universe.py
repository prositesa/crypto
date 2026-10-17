import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net
R = "raw/"
def save(name, url, w=1):
    d, t, el, h = net.get(url, weight=w)
    json.dump({"t": t, "ms": el, "data": d}, open(R + name, "w"))
    print(name, round(el), "ms")
    return d
save("kr_instruments.json", "https://futures.kraken.com/derivatives/api/v3/instruments")
save("kr_tickers_u.json", "https://futures.kraken.com/derivatives/api/v3/tickers")
save("bn_premium_u.json", "https://fapi.binance.com/fapi/v1/premiumIndex", 10)
save("bn_book_u.json", "https://fapi.binance.com/fapi/v1/ticker/bookTicker", 5)
save("bn_24h_u.json", "https://fapi.binance.com/fapi/v1/ticker/24hr", 40)
save("bn_fundinginfo.json", "https://fapi.binance.com/fapi/v1/fundingInfo", 1)
save("by_tickers_u.json", "https://api.bybit.com/v5/market/tickers?category=linear")
save("by_instr_u.json", "https://api.bybit.com/v5/market/instruments-info?category=linear&limit=1000")
save("ok_tickers_u.json", "https://www.okx.com/api/v5/market/tickers?instType=SWAP")
save("ok_instr_u.json", "https://www.okx.com/api/v5/public/instruments?instType=SWAP")
try:
    save("ok_funding_any.json", "https://www.okx.com/api/v5/public/funding-rate?instId=ANY")
except Exception as e:
    print("okx ANY failed", str(e)[:200])
save("kr_spot_fx.json", "https://api.kraken.com/0/public/Ticker?pair=USDTUSD,USDCUSD,USDCUSDT")
