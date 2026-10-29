"""Read-only probe of trader.obs.sink_scanner at PR #27 head; synthetic canaries only."""

import base64
import time
import uuid

from trader.admin.vault.vaultkey import _key_text  # noqa: PLC2701 - probe of the real rendering
from trader.obs.sink_scanner import redact_text, scan_text

raw = bytes([3]) * 32
tvk1_real = _key_text(raw)
cases = {
    "real tvk1 rendering": tvk1_real,
    "client_secret label": "client_secret=" + "aB1" * 6,
    "access_token label": "access_token=" + "aB1" * 6,
    "db_password label": "db_password=" + "aB1" * 6,
    "smtp_password non-16-letter": "smtp_password=" + "Abc123!xyz",
    "JSON api_key": '{"api_key": "' + "aB1" * 6 + '"}',
    "JSON secret": '{"secret": "' + "aB1" * 6 + '"}',
    "OK-ACCESS-KEY uuid": "OK-ACCESS-KEY: " + str(uuid.UUID(int=0x1234567890ABCDEF1234567890ABCDEF)),
    "OK-ACCESS-PASSPHRASE": "OK-ACCESS-PASSPHRASE: " + "Zq9" * 8,
    "okx passphrase label": "passphrase=" + "Zq9" * 8,
    "OKX secret 32 hex": "secret_key " + "0123456789ABCDEF" * 2,
    "Bybit secret 36": "bybit " + "aB1x" * 9,
    "Bybit key 18": "X-BAPI-API-KEY: " + "aB1" * 6,
    "X-BAPI-SIGN 64 hex": "X-BAPI-SIGN: " + "0f" * 32,
    "Kraken API-Key 56": "API-Key: " + base64.b64encode(bytes([5]) * 42).decode(),
    "Kraken private 88": base64.b64encode(bytes([6]) * 64).decode(),
    "bare pairing code": "pairing ABCD2345 shown",
    "bare smtp app pw": "login failed for abcd efgh ijkl mnop",
    "pem public key": "-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEA" + "A" * 43 + "=\n-----END PUBLIC KEY-----",
    "sha256 hex public": "sha256 " + "ab" * 32,
    "git sha 40": "commit " + "a" * 40,
    "signature empty": "signature=&x=1",
    "Authorization quoted value": 'Authorization: "' + "aB1" * 6 + '"',
    "cookie header": "Cookie: __Host-trader_dev=" + "aB1" * 4,
    "Set-Cookie": "Set-Cookie: __Host-trader_dev=" + "aB1" * 4 + "; Path=/",
    "Basic no header": "Basic " + base64.b64encode(b"u:p").decode(),
    "url basic auth": "https://user:" + "aB1" * 6 + "@host/x",
}
for label, text in cases.items():
    out = redact_text(text)
    kinds = [f.kind.value for f in scan_text(text)]
    print(f"{label}: kinds={kinds} redacted={out!r}" if label != "real tvk1 rendering" else
          f"{label}: kinds={kinds} len={len(text)} redacted_shape={out.replace(tvk1_real, '<KEY>')!r} "
          f"suffix_left={out != '***' and out.endswith(tvk1_real[-7:])}")

big = "A=" * 200_000
t = time.perf_counter()
scan_text(big)
print("A= x200k seconds", round(time.perf_counter() - t, 3))
big2 = "-----BEGIN " + "A " * 200_000
t = time.perf_counter()
scan_text(big2 * 3)
print("BEGIN x3 run seconds", round(time.perf_counter() - t, 3))
big3 = ("eyJ" + "a" * 50 + ".") * 20000
t = time.perf_counter()
scan_text(big3)
print("jwt-ish seconds", round(time.perf_counter() - t, 3))
