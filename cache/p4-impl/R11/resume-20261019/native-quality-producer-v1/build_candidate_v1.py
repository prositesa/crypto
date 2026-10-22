"""Build exact five-file cache prototype; actual source is read only."""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
pins = json.loads((HERE / "baseline-pins.json").read_bytes())["source"]
for name, digest in pins.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest


def read(name):
    return (HERE / "baseline" / name).read_text()


def put(name, text):
    path = HERE / "candidates-v3" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())


def once(text, before, after):
    assert text.count(before) == 1, before[:120]
    return text.replace(before, after)


name = "src/trader_domain/quality_publication.py"
text = read(name)
text = text.replace("    BookPolicy,", "    BookPolicy,")
text = once(text, "    Admission,", "    Admission,\n    BookFacts, BookPolicy, ConnectionFacts, QualityPolicy, RestProof,")
extra = (HERE / "domain_additions.txt").read_text()
extra = extra.replace("book: object", "book: BookFacts | None")
extra = extra.replace("proofs: tuple[object, ...]", "proofs: tuple[RestProof, ...]")
extra = extra.replace("policy: object", "policy: QualityPolicy")
extra = extra.replace("book_policy: QualityPolicy", "book_policy: BookPolicy")
extra = extra.replace("connections: tuple[tuple[str, object], ...]", "connections: tuple[tuple[str, ConnectionFacts], ...]")
put(name, text + extra)

name = "src/trader/marketdata/publisher.py"
text = read(name)
text = once(text, "        self._passes = 0", "        self._passes = 0\n        self._native_quality_candidate = None")
entry = '''    def _produce_native_quality(self, bridge):
        from trader.admin.ctl.market_source import BinanceMarketSource, _NQ_RUN
        from trader_domain.quality_publication import NativeQualityUnavailable
        if type(bridge) is not BinanceMarketSource:
            raise NativeQualityUnavailable("original native bridge required")
        return _NQ_RUN(bridge, self)

'''
text = once(text, "    def run_pass(self) -> PassResult:", entry + "    def run_pass(self) -> PassResult:")
extra = (HERE / "publisher_additions.txt").read_text()
extra = extra.replace("ConnectionVerdict(name, work._show(LINK_SUBJECT_PREFIX + name, v, now))",
                      "ConnectionVerdict(connection_id=name, verdict=work._show(LINK_SUBJECT_PREFIX + name, v, now))")
put(name, text + extra)

name = "src/trader_domain/market_source.py"
text = read(name)
text = once(text, "from trader_domain.quality_publication import (", "from trader_domain.quality_publication import (") if "from trader_domain.quality_publication import (" in text else text
marker = "from trader_domain.quality_publication import "
line = next(row for row in text.splitlines() if row.startswith(marker))
text = once(text, line, line + "\n    NativeQualityPassPublication, _NativeQualityHistory,")
before = "@dataclass(frozen=True, slots=True)\nclass _InvalidationUpdate:"
add = '''@dataclass(frozen=True, slots=True)
class _NativeQualityUpdate:
    publication: NativeQualityPassPublication
    post_history: _NativeQualityHistory
    predecessor_history: _NativeQualityHistory


'''
text = once(text, before, add + before)
text = once(text, "    | _QualityUpdate\n", "    | _QualityUpdate\n    | _NativeQualityUpdate\n")
put(name, text)

name = "src/trader/risk/market_source.py"
text = read(name)
text = once(text, "    _QualityUpdate,", "    _QualityUpdate,\n    _NativeQualityUpdate,")
text = once(text, "from trader_domain.quality_publication import QualityPassPublication",
            "from trader_domain.quality_publication import (QualityPassPublication, NativeQualityPassPublication, _NativeQualityHistory, _copy_native_history, copy_native_quality_pass)")
text = once(text, "@dataclass(frozen=True, slots=True)\nclass _OwnedMarket:", '''@dataclass(frozen=True, slots=True)
class _AcceptedNativeQuality:
    publication: NativeQualityPassPublication
    history: _NativeQualityHistory


@dataclass(frozen=True, slots=True)
class _NativeQualityState:
    last_winner: _AcceptedNativeQuality | None
    continuation: _NativeQualityHistory | None


@dataclass(frozen=True, slots=True)
class _OwnedMarket:''')
text = once(text, "    fences: _MarketFence | _FenceIndex | None\n", "    fences: _MarketFence | _FenceIndex | None\n    native_quality: _NativeQualityState | None\n")
text = once(text, "_OwnedMarket(object(), rows, None)", "_OwnedMarket(object(), rows, None, _NativeQualityState(None, _NativeQualityHistory()))")
text = once(text, "        kind: MarketControlKind,\n    ) -> \"_Root\":", "        kind: MarketControlKind,\n        *, native_history_block: bool = False,\n    ) -> \"_Root\":")
text = once(text, "            old = market.observations\n", "            old = market.observations\n            native_scope = family is _SourceFamily.QUALITY and key == (\"NATIVE_PASS\",)\n")
text = once(text, "                old.watched,\n                None,", "                old.watched,\n                old.quality if native_scope else None,")
text = once(text, "            closed = _OwnedMarket(object(), rows, fences)", "            native = market.native_quality\n            if native_history_block and native is not None:\n                native = _NativeQualityState(native.last_winner, None)\n            closed = _OwnedMarket(object(), rows, fences, native)")
before = "        rows = market.observations\n        for patch in delta.updates:\n"
after = '''        native = market.native_quality
        native_update = next((item for item in delta.updates if type(item) is _NativeQualityUpdate), None)
        rows = market.observations
        if native_update is not None:
            from trader.admin.ctl.market_source import BinanceMarketSource, _NQ_VALIDATE
            if (len(delta.updates) != 1 or type(owner) is not BinanceMarketSource
                    or vars(BinanceMarketSource).get("_validate_native_quality_update") is not _NQ_VALIDATE
                    or not _NQ_VALIDATE(owner, invocation, native_update)
                    or native is None or native.continuation is None
                    or native_update.predecessor_history is not native.continuation):
                return MarketSourcePublishStatus.STALE
            publication = copy_native_quality_pass(native_update.publication)
            history = _copy_native_history(native_update.post_history)
            native = _NativeQualityState(_AcceptedNativeQuality(publication, history), history)
        for patch in delta.updates:
            if type(patch) is _NativeQualityUpdate:
                continue
'''
text = once(text, before, after)
text = once(text, "_OwnedMarket(governing, rows, fences)", "_OwnedMarket(governing, rows, fences, native)")
put(name, text)

name = "src/trader/admin/ctl/market_source.py"
text = read(name)
text = once(text, "from trader_domain.clock import NS_PER_MS,", "from trader_domain.clock import NS_PER_S, NS_PER_MS,")
text = once(text, "from trader_domain.market_quality import LinkPhase", "from trader_domain.market_quality import LinkPhase, QualityPolicy, BookPolicy")
text = once(text, "    _QualityUpdate,", "    _QualityUpdate,\n    _NativeQualityUpdate,\n    _copy_market_value,")
text = once(text, "from trader_domain.quality_publication import copy_quality_pass", "from trader_domain.quality_publication import (copy_quality_pass, copy_native_quality_pass, _copy_native_history, NativeQualityTime, NativeQualityUnavailable)")
text = once(text, "        \"VerdictPublisher.reset\":", '''        "VerdictPublisher._produce_native_quality": (VerdictPublisher, _SourceFamily.QUALITY, "native_pass", True),
        "VerdictPublisher.reset":''')
text = once(text, '        "host": pair and key[0] in venues and key[1] == "*",', '        "native_pass": key == ("NATIVE_PASS",),\n        "host": pair and key[0] in venues and key[1] == "*",')
before = "            expected = self._controller._close(self, invocation.family, invocation.key, control)"
text = once(text, before, "            expected = self._controller._close(self, invocation.family, invocation.key, control, native_history_block=invocation.callsite in {\"VerdictPublisher.reset\", \"VerdictPublisher.forget\"})")
text = once(text, "        if invocation.family is _SourceFamily.RISK_LISTING:\n            return self._complete_risk_listing(invocation)", "        if invocation.callsite == \"VerdictPublisher._produce_native_quality\":\n            return self._complete_native_quality(invocation)\n        if invocation.family is _SourceFamily.RISK_LISTING:\n            return self._complete_risk_listing(invocation)")
extra = (HERE / "bridge_additions.txt").read_text()
extra = extra.replace("hub._sync.link_of(symbol)", "hub._books.link_of(symbol)")
text = once(text, "    def close_control(self, kind: MarketControlKind, *, symbols: tuple[str, ...]) -> None:", extra + "\n    def close_control(self, kind: MarketControlKind, *, symbols: tuple[str, ...]) -> None:")
text += (HERE / "bridge_helpers.txt").read_text()
put(name, text)
print(json.dumps({name: hashlib.sha256((HERE / 'candidates-v3' / name).read_bytes()).hexdigest() for name in pins}, indent=2))
