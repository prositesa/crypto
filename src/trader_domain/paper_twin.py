"""BT21d: the PAPER twin of a LIVE intent (HO13-05) and the twin collision counter (L0, pure).

After GO LIVE every LIVE intent has a PAPER twin: the same decision routed to the PAPER book, so
the paper record keeps running beside the real one. The twin is the SAME ``IntentKey`` with only
``book`` changed from LIVE to PAPER. ``book`` is an input of ``trade_intent_id`` (GLOSSARY 2.13,
``risk_intent.trade_intent_id``), so the twin's ``ti_`` id differs from the live one, and every
client id derived from it (``exec_ids``, which hashes ``ti``) differs too: a twin can never be
mistaken for, or reconcile against, its live order (mutation M13-01, a twin reaching a venue).

This module only computes identities. It sends nothing, writes nothing and reads no clock; the
Phase 13 exit key ``twin_collisions`` (``phase13_exit``) is fed by ``count_twin_collisions``.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from trader_domain.risk_intent import IntentKey, RiskBook, trade_intent_id

_INTENT_ID_RE: Final = re.compile(r"^ti_[0-9A-HJKMNP-TV-Z]{26}$")
"""The shape of a ``trade_intent_id`` (the pattern of ``risk_records`` and ``risk_verdict``)."""


def paper_twin_key(live_key: IntentKey) -> IntentKey:
    """The PAPER twin of a LIVE intent key: every field kept, ``book`` LIVE becomes PAPER.

    The twin is built through the original ``IntentKey`` constructor, so every field validator
    runs again; the input is never mutated (it is frozen).

    Raises:
        TypeError: ``live_key`` is not an ``IntentKey``.
        ValueError: ``live_key`` is not in the LIVE book (only a LIVE intent has a twin).
    """
    if type(live_key) is not IntentKey:
        raise TypeError("live_key must be an IntentKey")
    if live_key.book is not RiskBook.LIVE:
        raise ValueError("only a LIVE intent key has a PAPER twin")
    fields = {name: getattr(live_key, name) for name in IntentKey.model_fields}
    fields["book"] = RiskBook.PAPER
    return IntentKey(**fields)


def _intent_id(value: object, name: str) -> None:
    if type(value) is not str or _INTENT_ID_RE.fullmatch(value) is None:
        raise ValueError(f"{name} must be a trade intent id (ti_ + 26 Crockford characters)")


@dataclass(frozen=True, slots=True)
class TwinPair:
    """The ``trade_intent_id`` of a LIVE intent and of its PAPER twin."""

    live_intent_id: str
    paper_intent_id: str

    def __post_init__(self) -> None:
        _intent_id(self.live_intent_id, "live_intent_id")
        _intent_id(self.paper_intent_id, "paper_intent_id")
        if self.live_intent_id == self.paper_intent_id:
            raise ValueError("a PAPER twin must not share its LIVE intent id")


def twin_pair(live_key: IntentKey) -> TwinPair:
    """The ids of a LIVE intent and of its PAPER twin, both from ``trade_intent_id``."""
    return TwinPair(
        live_intent_id=trade_intent_id(live_key),
        paper_intent_id=trade_intent_id(paper_twin_key(live_key)),
    )


def count_twin_collisions(pairs: Iterable[TwinPair]) -> int:
    """How many twin identities collide across ``pairs`` (the exit key ``twin_collisions``).

    A collision is counted for:

    * every pair whose PAPER id equals the LIVE id of ANY pair (the twin would share a live id);
    * every additional distinct LIVE id that shares one PAPER id with another LIVE id;
    * every additional distinct PAPER id paired with one LIVE id (the same rule the other way
      round): a LIVE intent has exactly one twin, and ``twin_pair`` derives it deterministically,
      so a second PAPER id for one LIVE id is corrupted or forged input, never a clean twin set.

    The same pair repeated is the same twin and is not a collision. Every pair is revalidated,
    including one forged outside its constructor.

    What this counter cannot see: it holds only ids, so it cannot check that a PAPER id was
    derived from its LIVE intent. One well-formed, unique PAPER id that is not the twin of its
    LIVE id counts 0 here. Derivation correctness belongs to ``twin_pair``: every pair must be
    built through ``twin_pair(IntentKey)`` from the LIVE intent key, never from stored id
    strings (a BT22 shell obligation).

    Raises:
        TypeError: an element is not a ``TwinPair``.
        ValueError: a pair fails its own validation.
    """
    unique: dict[tuple[str, str], TwinPair] = {}
    for pair in pairs:
        if type(pair) is not TwinPair:
            raise TypeError("pairs must hold TwinPair records")
        # Revalidate at the call boundary, including a record forged outside its constructor.
        TwinPair.__post_init__(pair)
        unique[(pair.live_intent_id, pair.paper_intent_id)] = pair
    live_ids = {live for live, _ in unique}
    cross = sum(1 for _, paper in unique if paper in live_ids)
    lives_by_paper: dict[str, set[str]] = {}
    papers_by_live: dict[str, set[str]] = {}
    for live, paper in unique:
        lives_by_paper.setdefault(paper, set()).add(live)
        papers_by_live.setdefault(live, set()).add(paper)
    shared_paper = sum(len(lives) - 1 for lives in lives_by_paper.values())
    shared_live = sum(len(papers) - 1 for papers in papers_by_live.values())
    return cross + shared_paper + shared_live
