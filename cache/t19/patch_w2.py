from pathlib import Path


def patch(path, pairs):
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, s.count(old), old[:70])
        s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8", newline="\n")


patch("src/trader_domain/market_ports.py", [(
    """    For the aggregate stream ``E`` equals ``T``: its event time measures push latency and carries
    no staleness information (the hub knows which stream it came from by ``stream``). ``pair`` is
    the ``ps`` field as given.
    \"\"\"""",
    """    On every ``bookTicker`` stream ``E`` is ``T`` or ``T`` plus 1 ms (a maximum of 23 ms was seen
    in 19,378 rows of the aggregate stream, LIVE captures of 2026-10-10; per symbol 12 ms), so the
    event time measures push latency and carries no staleness information (the hub knows which
    stream it came from by ``stream``). For ``depth`` ``E - T`` is at least 1 ms (median a few ms,
    maximum 300 ms): a lag measured from ``E`` leaves out the matching engine delay. ``pair`` is
    the ``ps`` field as given.
    \"\"\"""")])
patch("src/trader/adapters/binance/parse_stream.py", [(
    """  ``T`` and ``E`` times (``E`` equals ``T`` on the aggregate ``!bookTicker`` stream, so there it
  measures push latency and says nothing about staleness), ``ps`` pair and ``st`` venue tag.""",
    """  ``T`` and ``E`` times (``E`` is ``T`` or ``T`` plus 1 ms on every ``bookTicker`` stream, a
  maximum of 23 ms in 19,378 rows of the aggregate one, LIVE 2026-10-10, so there it measures push
  latency and says nothing about staleness; for ``depth`` ``E - T`` is at least 1 ms, median a few
  ms, maximum 300 ms), ``ps`` pair and ``st`` venue tag.""")])
