from pathlib import Path

p = Path("src/trader/adapters/binance/stream_names.py")
s = p.read_text(encoding="utf-8")
old = '''    Pure and stateless. Every builder returns a name that ``kind_of`` classifies; a bad argument is
    a ValueError, never a name that the exchange would acknowledge and ignore.
    """
'''
new = '''    Pure and stateless. Every builder returns a name that ``kind_of`` classifies; a bad argument is
    a ValueError, never a name that the exchange would acknowledge and ignore.

    One thing it cannot tell is a SYMBOL from a PAIR: ``build_mark_price("BTCUSD", 1)`` is the name
    ``btcusd@markPrice@1s``, which the exchange acknowledges and never answers (pair-level mark
    streams are silent, five captures of 2026-10-10; wire finding W5 of the chunk A review). The
    caller builds every name, and the reference symbol of a canary, from ``ContractRecord.symbol``
    (``BTCUSD_PERP``) and never from its ``pair``; ``tests/unit/marketdata/test_subscriptions.py``
    pins that the plans of the hub do.
    """
'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
