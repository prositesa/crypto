from pathlib import Path

path=Path('src/trader/risk/inputs.py')
text=path.read_text()
tail=text[text.index('def _native_graph('):]
tail=tail.replace('    from trader.admin.ctl.market_source import BinanceMarketSource  # noqa: PLC0415 - fixed native composition cycle\n\n','')
native=Path('src/trader/admin/ctl/market_source.py')
current=native.read_text()
assert '\ndef _native_graph(' not in current
native.write_text(current+'\n\n'+tail)
body=text[text.index('class NativeStageAUnavailable'):text.index('def _native_graph(')]
body=body.replace('.payload.decision.inputs.restore()', '.payload.decision.inputs')
imports='''"""Retained native Stage A originals; historical values, never ENTRY authority."""

from dataclasses import dataclass

from trader.risk.stage_a import DecisionBars, StageACapture, capture_stage_a_from_context
from trader_domain.candles import Timeframe
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_evaluate import DerivedInputs
from trader_domain.risk_inputs import CoinMappingFacts
from trader_domain.risk_limits import RiskMethod
from trader_domain.risk_stats import BarClock, CoinSeries
from trader_domain.venues import InstrumentKey


'''
path.write_text(imports+body)
