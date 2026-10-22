"""Reject stale/replaced candidate after all detached work, before publication."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / 'candidates-v5'
path = ROOT / 'src/trader/admin/ctl/market_source.py'
text = path.read_text(encoding='utf-8')
old = '''            outward, update = prepared
            candidate = (invocation, update)'''
new = '''            outward, update = prepared
            if (self._controller._capture() is not invocation.expected_root
                    or not invocation.operations._current(invocation)):
                return None
            candidate = (invocation, update)'''
assert text.count(old) == 1
path.write_bytes(text.replace(old, new).encode())
path = ROOT / 'src/trader/risk/market_source.py'
text = path.read_text(encoding='utf-8')
old = '''        repository = self._repository
        if invocation.family is _SourceFamily.RISK_LISTING:''' 
new = '''        repository = self._repository
        if native_update is not None and not _NQ_VALIDATE(owner, invocation, native_update):
            return MarketSourcePublishStatus.STALE
        if invocation.family is _SourceFamily.RISK_LISTING:''' 
assert text.count(old) == 1
path.write_bytes(text.replace(old, new).encode())
