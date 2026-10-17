from pathlib import Path
base = Path('src/trader/admin/ctl')
BS = chr(92) * 2
def sub(name, old, new, count=1):
    p = base / name
    s = p.read_text(encoding='utf-8')
    assert s.count(old) == count, (name, old, s.count(old))
    p.write_text(s.replace(old, new), encoding='utf-8', newline='\n')

sub('app.py', 'and ``run`` does not run it. The composition root that builds the real Vault, transport and adapter, and the\none that builds the market data hub, is ``trader.admin.ctl.entry``.',
    'and ``run`` does not run it. The composition root that builds the real Vault, transport and\nadapter, and the one that builds the market data hub, is ``trader.admin.ctl.entry``.')
sub('market.py', f'    .venv{BS}Scripts{BS}python.exe -m trader.admin.ctl market check --seconds 90 --symbols BTCUSDT,XAUUSDT',
    f'    .venv{BS}Scripts{BS}python.exe -m trader.admin.ctl market check --seconds 90 --symbols BTCUSDT')
sub('market.py', '            ``--symbols`` and ``--families`` (families narrow the default set, so with symbols they would mean\n            nothing).',
    '            ``--symbols`` and ``--families`` (families narrow the default set, so with symbols\n            they would mean nothing).')
sub('market.py', '''        f"  {GROUP} {COMMAND_CHECK} [{FLAG_SECONDS} N] "
        f"[{FLAG_SYMBOLS} S1,S2 | {FLAG_FAMILIES} F1,F2] [{FLAG_ALL}]",''',
    '''        (
            f"  {GROUP} {COMMAND_CHECK} [{FLAG_SECONDS} N] "
            f"[{FLAG_SYMBOLS} S1,S2 | {FLAG_FAMILIES} F1,F2] [{FLAG_ALL}]"
        ),''')
sub('market_plan.py', '    (what the hub reads and when); the Phase 3 design of 2026-10-10 (task T16: "before sending anything it\n    prints the exact request and connection counts"; decisions D1, D11 and D15 for the weights).',
    '    (what the hub reads and when); the Phase 3 design of 2026-10-10 (task T16: "before sending\n    anything it prints the exact request and connection counts"; decisions D1, D11 and D15 for\n    the weights).')
sub('market_real_wiring.py', '  ``dapi``), allowed to name those two origins only (the origins are imported from ``real_wiring``, not\n  repeated here);',
    '  ``dapi``), allowed to name those two origins only (the origins are imported from\n  ``real_wiring``, not repeated here);')
