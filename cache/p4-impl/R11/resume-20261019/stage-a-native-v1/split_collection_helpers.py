from pathlib import Path
p=Path('src/trader/admin/ctl/market_source.py')
s=p.read_text()
start=s.index('    mapped, records = _owned_map(root, settings)',s.index('def _collect_native_stage_a('))
end=s.index('    required_frames = ',start)
mapping=s[start:end]
mapping=mapping.replace('    facts = []','    facts: list[CoinMappingFacts] = []')
helper='''def _mapped_keys(
    root: "_Root", settings: Settings, required: tuple[InstrumentKey, ...]
) -> tuple[dict[InstrumentKey, str], dict[InstrumentKey, InstrumentKey],
           tuple[CoinMappingFacts, ...], dict[InstrumentKey, ContractRecord]]:
'''+mapping+'    return coins, links, tuple(facts), records\n\n\n'
s=s[:start]+'    coins, links, facts, records = _mapped_keys(root, settings, required)\n'+s[end:]
start=s.index('    series = []',s.index('def _collect_native_stage_a('))
end=s.index('    bars = _decision_rows(',start)
statistics=s[start:end]
statistics=statistics.replace('    series = []','    series: list[CoinSeries] = []').replace('    owned_series = _series(tuple(series))','    return _series(tuple(series))')
helper+='''def _statistics_series(
    observations: dict[tuple[InstrumentKey, Timeframe], OwnedSeries],
    coins: dict[InstrumentKey, str], records: dict[InstrumentKey, ContractRecord], now: int,
) -> tuple[CoinSeries, ...]:
'''+statistics+'\n\n'
s=s[:start]+'    owned_series = _statistics_series(observations, coins, records, now)\n'+s[end:]
index=s.index('def _collect_native_stage_a(')
s=s[:index]+helper+s[index:]
s=s.replace('        op._revision\n        for op in operations  # noqa: SLF001','        op._revision for op in operations  # noqa: SLF001')
s=s.replace('        op._revision\n        for op in operations\n','        op._revision for op in operations  # noqa: SLF001\n')
p.write_text(s)
