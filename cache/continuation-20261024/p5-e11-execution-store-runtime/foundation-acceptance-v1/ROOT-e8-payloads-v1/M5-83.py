"""Core request-builder vocabulary, P5 E8 effective AMENDMENT 5.

Only ID/method/path vocabulary is retained from SI2 candidate 3cc3059f. This table
is not an active/approved SafeBox registry, an HTTP route or a vendor-parameter
proof. The actual pinned registry producer remains required before any RPC.
Core has no stream-session rows (AMEND5 E9: stream.attach, no listenKey custody).
"""

from trader_domain.contract_family import ContractVenue
from trader_domain.venue_write_binding import WriteOperation, WriteRow
from trader_domain.venues import require_binance_segment

WRITE_TABLE: tuple[WriteRow, ...] = (
    WriteRow(
        "BN-UM-ORDER-NEW",
        ContractVenue.USD_M,
        WriteOperation.ORDER_NEW,
        "POST",
        "/fapi/v1/order",
        None,
    ),
    WriteRow(
        "BN-UM-ORDER-CANCEL",
        ContractVenue.USD_M,
        WriteOperation.ORDER_CANCEL,
        "DELETE",
        "/fapi/v1/order",
        None,
    ),
    WriteRow(
        "BN-UM-ORDER-AMEND",
        ContractVenue.USD_M,
        WriteOperation.ORDER_AMEND,
        "PUT",
        "/fapi/v1/order",
        None,
    ),
    WriteRow(
        "BN-UM-ALGO-NEW",
        ContractVenue.USD_M,
        WriteOperation.ALGO_NEW,
        "POST",
        "/fapi/v1/algoOrder",
        None,
    ),
    WriteRow(
        "BN-UM-ALGO-CANCEL",
        ContractVenue.USD_M,
        WriteOperation.ALGO_CANCEL,
        "DELETE",
        "/fapi/v1/algoOrder",
        None,
    ),
    WriteRow(
        "BN-UM-LEVERAGE",
        ContractVenue.USD_M,
        WriteOperation.LEVERAGE,
        "POST",
        "/fapi/v1/leverage",
        None,
    ),
    WriteRow(
        "BN-UM-MARGIN-TYPE",
        ContractVenue.USD_M,
        WriteOperation.MARGIN_TYPE,
        "POST",
        "/fapi/v1/marginType",
        None,
    ),
    WriteRow(
        "BN-CM-ORDER-NEW",
        ContractVenue.COIN_M,
        WriteOperation.ORDER_NEW,
        "POST",
        "/dapi/v1/order",
        None,
    ),
    WriteRow(
        "BN-CM-ORDER-CANCEL",
        ContractVenue.COIN_M,
        WriteOperation.ORDER_CANCEL,
        "DELETE",
        "/dapi/v1/order",
        None,
    ),
    WriteRow(
        "BN-CM-ORDER-AMEND",
        ContractVenue.COIN_M,
        WriteOperation.ORDER_AMEND,
        "PUT",
        "/dapi/v1/order",
        None,
    ),
    WriteRow(
        "BN-CM-ALGO-NEW",
        ContractVenue.COIN_M,
        WriteOperation.ALGO_NEW,
        "POST",
        "/dapi/v1/algoOrder",
        algo_params_verified=False,
    ),
    WriteRow(
        "BN-CM-ALGO-CANCEL",
        ContractVenue.COIN_M,
        WriteOperation.ALGO_CANCEL,
        "DELETE",
        "/dapi/v1/algoOrder",
        algo_params_verified=False,
    ),
    WriteRow(
        "BN-CM-LEVERAGE",
        ContractVenue.COIN_M,
        WriteOperation.LEVERAGE,
        "POST",
        "/dapi/v1/leverage",
        None,
    ),
    WriteRow(
        "BN-CM-MARGIN-TYPE",
        ContractVenue.COIN_M,
        WriteOperation.MARGIN_TYPE,
        "POST",
        "/dapi/v1/marginType",
        None,
    ),
) + (
    WriteRow("BN-UM-BATCH-ORDERS", ContractVenue.USD_M, WriteOperation.ORDER_NEW,
             "POST", "/fapi/v1/batchOrders", None),
)
STREAM_SESSION_TABLE: tuple[WriteRow, ...] = ()


def row_for(segment: ContractVenue, operation: WriteOperation) -> WriteRow:
    require_binance_segment(segment)
    if type(operation) is not WriteOperation:
        raise ValueError("TRADE_OPERATION_REFUSED")
    return next(row for row in WRITE_TABLE if row.segment is segment and row.operation is operation)
