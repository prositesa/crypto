"""Context routing evidence never grants a new native financial book owner."""

from dataclasses import replace
from types import MappingProxyType

import pytest
from pydantic import TypeAdapter

from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.risk.test_engine_evaluate import _clock_config
from trader.risk.durable_state import (
    FinancialBook,
    NativeFinancialState,
    decode_state,
    encode_root,
    restore_root,
)
from trader.risk.memory_store import InvalidCommit, MemoryRiskRepository
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_state import RiskState


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_context_decoder_does_not_extend_live_native_publication(book: RiskBook) -> None:
    """Coherent typed virtual books still fail each original LIVE owner boundary."""
    case = on_book(entry_case(), RiskBook.LIVE)
    state = RiskState.start(
        book=RiskBook.LIVE,
        scope=case[3].scope,
        equity=case[3].ledger.equity,
        durable=True,
        now_ns=case[1].now_utc_ns,
    )
    repository = MemoryRiskRepository(
        states=(state,), ledgers=(empty_ledger(RiskBook.LIVE),), clock_config=_clock_config()
    )
    initial = repository._root  # Inspect the actual configured owner root.
    live_bytes = encode_root(initial)
    assert decode_state(live_bytes).books[0].book is RiskBook.LIVE
    assert encode_root(restore_root(initial, live_bytes)) == live_bytes
    original_book = initial.books[RiskBook.LIVE]
    other_state = RiskState.start(
        book=book,
        scope=state.scope,
        equity=state.ledger.equity,
        durable=True,
        now_ns=case[1].now_utc_ns,
    )
    other_book = replace(original_book, states=(other_state,), ledger=empty_ledger(book))
    other_root = replace(initial, books=MappingProxyType({book: other_book}))
    with pytest.raises(InvalidCommit, match="publication is LIVE only"):
        encode_root(other_root)
    candidate = NativeFinancialState(
        1,
        initial.head,
        (FinancialBook(book, 0, (other_state,), empty_ledger(book), ()),),
        (),
        (),
        (),
    )
    encoded = canonical_bytes(loads_strict(TypeAdapter(NativeFinancialState).dump_json(candidate)))
    with pytest.raises(InvalidCommit, match="exactly its LIVE book"):
        decode_state(encoded)
    with pytest.raises(InvalidCommit, match="another native book owner"):
        restore_root(other_root, live_bytes)
    assert repository._root is initial  # Refusal cannot publish a replacement.
    assert encode_root(initial) == live_bytes
