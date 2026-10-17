from pathlib import Path
base = Path('src/trader/admin/ctl')
BS = chr(92) * 2
def sub(name, old, new, count=1):
    p = base / name
    s = p.read_text(encoding='utf-8')
    assert s.count(old) == count, (name, old, s.count(old))
    p.write_text(s.replace(old, new), encoding='utf-8', newline='\n')

sub('app.py', 'two output streams): public market data needs no key, so the Vault is never built for it, and ``run``\ndoes not run it.',
    'two output streams): public market data needs no key, so the Vault is never built for it,\nand ``run`` does not run it.')
sub('market.py', f'    .venv{BS}Scripts{BS}python.exe -m trader.admin.ctl market check --seconds 90 --symbols BTCUSDT,BTCUSD_PERP',
    f'    .venv{BS}Scripts{BS}python.exe -m trader.admin.ctl market check --seconds 90 --symbols BTCUSDT,XAUUSDT')
sub('market.py', '        f"  {GROUP} {COMMAND_CHECK} [{FLAG_SECONDS} N] [{FLAG_SYMBOLS} S1,S2 | {FLAG_FAMILIES} F1,F2]"\n        f" [{FLAG_ALL}]",',
    '        f"  {GROUP} {COMMAND_CHECK} [{FLAG_SECONDS} N] "\n        f"[{FLAG_SYMBOLS} S1,S2 | {FLAG_FAMILIES} F1,F2] [{FLAG_ALL}]",')
sub('market.py', '            ``MAX_WINDOW_S``, a bad or repeated symbol, an unknown family word, or both ``--symbols``\n            and ``--families``',
    '            ``MAX_WINDOW_S``, a bad or repeated symbol, an unknown family word, or both\n            ``--symbols`` and ``--families``')
sub('market_plan.py', 'Owner document: research/binance.md BX-RL-01 (the weight pool), MARKET_INTELLIGENCE.md section 3 (what\n    the hub reads and when)',
    'Owner document: research/binance.md BX-RL-01 (the weight pool), MARKET_INTELLIGENCE.md section 3\n    (what the hub reads and when)')
sub('market_plan.py', '"""``fstream/public`` and ``fstream/market``: every hub has them (the universe streams ride them)."""',
    '"""``fstream/public`` and ``fstream/market``: every hub has them (the universe rides them)."""')
sub('market_real_wiring.py', '* the HTTP transport (``create_transport``) for the REST reads of both hosts (``fapi`` and ``dapi``),\n  allowed',
    '* the HTTP transport (``create_transport``) for the REST reads of both hosts (``fapi`` and\n  ``dapi``), allowed')
sub('market_real_wiring.py', '# --- the numbers -----------------------------------------------------------------------------------', '# --- the numbers ------------------------------------------------------------------------------')
sub('market_real_wiring.py', '    """The REST settings of the market group: the two futures hosts, no spot host, the ``time.*`` keys.', '    """The REST settings of the market group: the two futures hosts, no spot host, ``time.*``.')
sub('market_real_wiring.py', '    """The ``MarketConfig`` of the registry values in ``config`` (``read`` carries the ``time.*`` keys).', '    """The ``MarketConfig`` of the registry values in ``config`` (``read`` holds the ``time.*``).')
sub('market_real_wiring.py', '        """Apply a 429 or a 418 seen on ``host_kind``; return the wait in seconds that was applied."""', '        """Apply a 429 or a 418 seen on ``host_kind``; return the wait applied, in seconds."""')
sub('market_real_wiring.py', '# --- the wiring -------------------------------------------------------------------------------------', '# --- the wiring -------------------------------------------------------------------------------')
sub('market_render.py', '    """The symbol table: a header, then at most ``MAX_ROWS`` rows (every scored row with ``--all``)."""', '    """The symbol table: a header, then at most ``MAX_ROWS`` rows (all of them with ``--all``)."""')
sub('market_render.py', 'from trader_domain.order_book import BookState\n', '')
sub('market_render.py', '        f"{item.link:<{LINK_WIDTH}} {item.phase.value:<{PHASE_WIDTH}} {rate:>8.1f} {kilobytes:>8.1f}"\n        f"  {_seconds(item.last_frame_age_ms):<{AGE_WIDTH}}"',
    '        f"{item.link:<{LINK_WIDTH}} {item.phase.value:<{PHASE_WIDTH}}"\n        f" {rate:>8.1f} {kilobytes:>8.1f}  {_seconds(item.last_frame_age_ms):<{AGE_WIDTH}}"')
sub('market_render.py', '    lines += [\n        f"{INDENT}{item.symbol:<{SYMBOL_WIDTH + 4}} {item.status_raw:<10} margin {item.margin_asset}"\n        for item in shown\n    ]',
    '    lines += [\n        f"{INDENT}{item.symbol:<{SYMBOL_WIDTH + 4}} {item.status_raw:<10}"\n        f" margin {item.margin_asset}"\n        for item in shown\n    ]')
