from trader.adapters.binance.parsing import decode_json
from trader.adapters.base.transport import HttpResponse, extract_rate_limit_headers

try:
    decode_json(b'{"a": 1e9999999999999999999999}')
except BaseException as e:
    print("decode_json ->", type(e).__mro__[:3])

resp = HttpResponse(status=200, reason="OK", http_version="HTTP/1.1",
    headers=(("X-MBX-USED-WEIGHT-" + "9" * 5000 + "M", "5"),), body=b"", elapsed_ms=0)
try:
    extract_rate_limit_headers(resp)
except BaseException as e:
    print("headers ->", type(e).__name__)
