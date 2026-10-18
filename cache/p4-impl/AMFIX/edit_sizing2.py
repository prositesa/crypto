from pathlib import Path
p = Path("src/trader_domain/risk_sizing.py")
t = p.read_text(encoding="utf-8")
def rep(old, new):
    global t
    assert t.count(old) == 1, old[:70]
    t = t.replace(old, new)
rep('''    """True when an ADD would average down (RK-55, ``RISK.INV_NO_MARTINGALE``): the mark lies on
    the loss side of the weighted entry of the combined position ``legs`` (quantity, price; the
    held position and the add), below it for a long, above it for a short. The combined entry is
    ``risk_money.combined_entry`` (harmonic for an inverse contract, rounded against the position).

    Raises:
        ValueError: a FLAT side, a mark not above zero, or as ``combined_entry``.
    """
    sign = _sign(side)
    mark = _positive(mark_price, "the mark price")
    entry = Fraction(combined_entry(legs, side=side, contract_size=contract_size))
    return sign * (mark - entry) < 0
''', '''    """True when an ADD would average down (RK-55, ``RISK.INV_NO_MARTINGALE``; M§26 never raise
    risk after losses). ``legs`` are (quantity, price): the held position's legs first and the add
    last. Refused when any holds (the tighter reading wins):

    * the mark lies on the loss side of the weighted entry of the combined position (RK-55's
      words): below it for a long, above it for a short;
    * the held position itself is losing: the mark on the loss side of the held legs' entry (an
      add far below the mark can pull the combined entry under the mark of a losing long);
    * the add's price lies on the loss side of the held entry (a long buying below it, a short
      selling above it).

    A price exactly at an entry is not on its loss side. Every entry is
    ``risk_money.combined_entry`` (harmonic for an inverse contract, rounded against the
    position).

    Raises:
        ValueError: a FLAT side, a mark not above zero, fewer than two legs, or as
            ``combined_entry``.
    """
    sign = _sign(side)
    mark = _positive(mark_price, "the mark price")
    if len(legs) < _MIN_RESULTS:
        raise ValueError("an ADD has the held legs and the add")
    combined = Fraction(combined_entry(legs, side=side, contract_size=contract_size))
    held = Fraction(combined_entry(legs[:-1], side=side, contract_size=contract_size))
    add_price = _positive(legs[-1][1], "the add price")
    return sign * (mark - combined) < 0 or sign * (mark - held) < 0 or sign * (add_price - held) < 0
''')
rep('''* ``add_on_loss_side`` (RK-55, ``RISK.INV_NO_MARTINGALE``): an ADD is refused when the mark lies on
  the loss side of the combined position's weighted entry.
''', '''* ``add_on_loss_side`` (RK-55, ``RISK.INV_NO_MARTINGALE``): an ADD is refused when the mark lies on
  the loss side of the combined position's weighted entry. Decision (review A-math F2, M§26): also
  when the held position is losing (the mark on the loss side of its own entry) or the add's price
  lies on the loss side of the held entry, so a far LIMIT add cannot average down a losing trade.
''')
p.write_bytes(t.encode("utf-8"))
