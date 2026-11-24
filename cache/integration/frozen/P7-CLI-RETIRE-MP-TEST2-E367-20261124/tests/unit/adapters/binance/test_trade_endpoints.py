"""Pinned Core builder subset; retained vocabulary is not a runtime SafeBox registry."""

from typing import cast

import pytest

from trader.adapters.binance.trade_endpoints import (
    STREAM_SESSION_TABLE,
    WRITE_TABLE,
    row_for,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.venue_write_binding import WriteOperation


def test_exact_core_fourteen_builder_rows_and_no_stream_session_route() -> None:
    expected = {
        (f"BN-{prefix}-{suffix}", segment, method, f"/{api}/v1/{path}")
        for prefix, segment, api in [
            ("UM", ContractVenue.USD_M, "fapi"),
            ("CM", ContractVenue.COIN_M, "dapi"),
        ]
        for suffix, method, path in [
            ("ORDER-NEW", "POST", "order"),
            ("ORDER-CANCEL", "DELETE", "order"),
            ("ORDER-AMEND", "PUT", "order"),
            ("ALGO-NEW", "POST", "algoOrder"),
            ("ALGO-CANCEL", "DELETE", "algoOrder"),
            ("LEVERAGE", "POST", "leverage"),
            ("MARGIN-TYPE", "POST", "marginType"),
        ]
    }
    assert {(r.endpoint_id, r.segment, r.method, r.path) for r in WRITE_TABLE} == expected
    assert len(WRITE_TABLE) == len({row.endpoint_id for row in WRITE_TABLE}) == 14
    assert STREAM_SESSION_TABLE == ()


@pytest.mark.parametrize("segment", [ContractVenue.USD_M, ContractVenue.COIN_M])
@pytest.mark.parametrize("operation", list(WriteOperation))
def test_lookup_is_the_exact_existing_row(
    segment: ContractVenue, operation: WriteOperation
) -> None:
    row = row_for(segment, operation)
    assert row in WRITE_TABLE
    assert row.segment is segment
    assert row.operation is operation
    assert not hasattr(row, "enabled")
    assert not hasattr(row, "authority")


@pytest.mark.parametrize(
    "segment",
    [ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP, ContractVenue.KRAKEN_PF, "USD_M"],
)
def test_non_native_or_other_venue_segment_never_falls_through_to_coin_m(segment: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        row_for(cast("ContractVenue", segment), WriteOperation.ORDER_NEW)


def test_coin_m_algo_unknown_parameters_never_become_verified_by_candidate_enabled_flag() -> None:
    assert row_for(ContractVenue.COIN_M, WriteOperation.ALGO_NEW).algo_params_verified is False
    assert row_for(ContractVenue.COIN_M, WriteOperation.ALGO_CANCEL).algo_params_verified is False
