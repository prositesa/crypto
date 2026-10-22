"""Preserve v18 typing RED; annotate only the fixed native dispatcher."""
from pathlib import Path
import ast
import shutil

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v19'
assert not SOURCE.exists()
shutil.copytree(HERE / 'candidates-v18', SOURCE)
path = SOURCE / 'src/trader/risk/market_source.py'
text = path.read_text(encoding='utf-8')
old = '            len(updates) != 1\n            or _market_blocked(market, _SourceFamily.QUALITY, ("*",))'
assert text.count(old) == 1
text = text.replace(old, '            _market_blocked(market, _SourceFamily.QUALITY, ("*",))')
old = '_NQ_NATIVE_PUBLISH = vars(OwnedMarketController)["_publish_native"]'
assert text.count(old) == 1
text = text.replace(old, '_NQ_NATIVE_PUBLISH: Callable[[OwnedMarketController, object, object, _MarketDelta], MarketSourcePublishStatus] = vars(OwnedMarketController)["_publish_native"]')
path.write_bytes(text.encode())
for path in SOURCE.rglob('*.py'):
    ast.parse(path.read_bytes())
(HERE / 'static_cache_v19.py').write_bytes((HERE / 'static_cache_v10.py').read_text(encoding='utf-8').replace('candidates-v10', 'candidates-v19').encode())
