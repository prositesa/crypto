import json
from pathlib import Path
C = "src/trader/admin/ctl/"
V = "src/trader/admin/vault/"
M = []
def add(id_, file, old, new, tests, **kw):
    M.append(dict(id=id_, file=file, old=old, new=new, tests=tests, **kw))
add("Y01_prod_futures_host_typo", C+"real_wiring.py", 'PRODUCTION_FUTURES_ORIGIN: Final = "https://fapi.binance.com"', 'PRODUCTION_FUTURES_ORIGIN: Final = "https://fapi.binance.org"', ["tests/unit/ctl", "tests/architecture", "tests/unit/boundary"])
add("Y02_prod_spot_host_is_futures", C+"real_wiring.py", 'PRODUCTION_SPOT_ORIGIN: Final = "https://api.binance.com"', 'PRODUCTION_SPOT_ORIGIN: Final = "https://fapi.binance.com"', ["tests/unit/ctl", "tests/architecture", "tests/unit/boundary"])
add("Y03_emitter_unmasked", V+"scrub.py", 'self._stream.write(self._masker.mask(text) + "\n")', 'self._stream.write(text + "\n")', ["tests/unit/vault", "tests/unit/ctl"])
Path(r"C:\Users\NSDAA\CRYPTO\.cache\review-conf\spec5.json").write_text(json.dumps(M, indent=1), encoding="utf-8")
print(len(M))
