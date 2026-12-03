"""Connect-time account-mode proof through the original signed GUARD reader.

No account mode is written here. Bybit's settleCoin read omits flat symbols;
the original accepted instrument scope therefore supplies the per-symbol reads.
The existing account/position read prefixes already admit these GETs.
"""

from collections.abc import Mapping
from typing import cast

from trader_safebox.guard.shell import GuardReader, ReadAnswer, ReadRow
from trader_safebox.guard.view import ViewError, _document, _walk
from trader_safebox.vault.clock import Clock
from trader_safebox.wire import Venue

_HTTP_SUCCESS = range(200, 300)


def _decoded(answer: ReadAnswer | None) -> dict[str, object] | None:
    if answer is None or answer.status not in _HTTP_SUCCESS:
        return None
    try:
        document = _document(answer.body)
    except ViewError:
        return None
    return cast("dict[str, object]", document) if isinstance(document, dict) else None


class _Reads:
    def __init__(self, reader: GuardReader, clock: Clock, deadline_ns: int) -> None:
        self.reader = reader
        self.clock = clock
        self.deadline_ns = deadline_ns
        self.expired = False

    def read(
        self, venue: Venue, segment: str, path: str, params: Mapping[str, str]
    ) -> ReadAnswer | None:
        if self.clock.monotonic_ns() >= self.deadline_ns:
            self.expired = True
            return None
        answer = self.reader.read(venue, ReadRow(segment, path, params))
        if self.clock.monotonic_ns() >= self.deadline_ns:
            self.expired = True
            return None
        return answer


def _binance(reads: _Reads) -> tuple[str, ...]:
    problems: list[str] = []
    for path, field, problem in (
        ("/fapi/v1/positionSide/dual", "dualSidePosition", "BN_ONE_WAY_REQUIRED"),
        ("/fapi/v1/multiAssetsMargin", "multiAssetsMargin", "BN_SINGLE_ASSET_REQUIRED"),
    ):
        document = _decoded(reads.read(Venue.BINANCE, "USD_M", path, {}))
        value = None if document is None else document.get(field)
        if type(value) is not bool:
            problems.append("ACCOUNT_MODE_UNPROVEN")
        elif value:
            problems.append(problem)
    return tuple(problems)


def _bybit_result(answer: ReadAnswer | None) -> dict[str, object] | None:
    document = _decoded(answer)
    if document is None or type(document.get("retCode")) is not int or document["retCode"] != 0:
        return None
    result = document.get("result")
    return cast("dict[str, object]", result) if isinstance(result, dict) else None


def _bybit_position(answer: ReadAnswer | None, symbol: str) -> str | None:
    """None means the complete read contains no observation of this symbol."""
    result = _bybit_result(answer)
    if result is None or result.get("nextPageCursor") != "":
        return None
    rows = result.get("list")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        return None
    matched = [row for row in rows if row.get("symbol") == symbol]
    if not matched:
        return None
    if len(matched) != 1:
        return "POSITION_MODE_UNPROVEN"
    index = matched[0].get("positionIdx")
    if type(index) is not int or index not in (0, 1, 2):
        return "POSITION_MODE_UNPROVEN"
    return "" if index == 0 else "BY_ONE_WAY_REQUIRED"


def _bybit(
    reads: _Reads, positions_answer: ReadAnswer | None, symbols: tuple[str, ...]
) -> tuple[str, ...]:
    problems: list[str] = []
    result = _bybit_result(reads.read(Venue.BYBIT, "BYBIT_LINEAR", "/v5/account/info", {}))
    margin = None if result is None else result.get("marginMode")
    if margin not in ("ISOLATED_MARGIN", "REGULAR_MARGIN", "PORTFOLIO_MARGIN"):
        problems.append("ACCOUNT_MODE_UNPROVEN")
    elif margin != "ISOLATED_MARGIN":
        problems.append("BY_ISOLATED_MARGIN_REQUIRED")
    if not symbols or any(not symbol for symbol in symbols):
        problems.append("POSITION_MODE_UNPROVEN")
        return tuple(problems)
    for symbol in dict.fromkeys(symbols):
        problem = _bybit_position(positions_answer, symbol)
        if problem is None:
            answer = reads.read(
                Venue.BYBIT,
                "BYBIT_LINEAR",
                "/v5/position/list",
                {"category": "linear", "symbol": symbol},
            )
            result = _bybit_result(answer)
            # A symbol query must actually describe the requested symbol, including
            # its flat position. Never infer a mode from an empty response.
            if result is not None:
                rows = result.get("list")
                if isinstance(rows, list) and any(
                    not isinstance(row, dict) or row.get("symbol") != symbol for row in rows
                ):
                    problems.append("POSITION_MODE_UNPROVEN")
                    continue
            problem = _bybit_position(answer, symbol)
        if problem is None:
            problems.append("POSITION_MODE_UNPROVEN")
        elif problem:
            problems.append(problem)
    return tuple(problems)


def _okx(answer: ReadAnswer | None) -> tuple[str, ...]:
    document = _decoded(answer)
    if document is None or document.get("code") != "0":
        return ("ACCOUNT_MODE_UNPROVEN",)
    try:
        rows = _walk(document, ("data",))
    except ViewError:
        return ("ACCOUNT_MODE_UNPROVEN",)
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        return ("ACCOUNT_MODE_UNPROVEN",)
    problems: list[str] = []
    level, position_mode = rows[0].get("acctLv"), rows[0].get("posMode")
    if level not in ("1", "2", "3", "4"):
        problems.append("ACCOUNT_MODE_UNPROVEN")
    elif level != "2":
        problems.append("OKX_FUTURES_REQUIRED")
    if position_mode not in ("net_mode", "long_short_mode"):
        problems.append("POSITION_MODE_UNPROVEN")
    elif position_mode != "net_mode":
        problems.append("OKX_NET_MODE_REQUIRED")
    return tuple(problems)


def check_account_modes(
    venue: Venue,
    reader: GuardReader,
    *,
    permission_answer: ReadAnswer | None,
    positions_answer: ReadAnswer | None,
    clock: Clock,
    deadline_ns: int,
    symbols: tuple[str, ...] = (),
) -> tuple[str, ...]:
    """Check actual mode facts within the original immutable operation deadline."""
    if type(deadline_ns) is not int or clock.monotonic_ns() >= deadline_ns:
        return ("MODE_READ_DEADLINE",)
    reads = _Reads(reader, clock, deadline_ns)
    if venue is Venue.BINANCE:
        problems = _binance(reads)
    elif venue is Venue.BYBIT:
        problems = _bybit(reads, positions_answer, symbols)
    elif venue is Venue.OKX:
        problems = _okx(permission_answer)
    else:
        # Kraken has no additional account/position-mode switch in this contract.
        # The original shell still checks its own positions, leverage and guard facts.
        problems = ()
    if reads.expired or clock.monotonic_ns() >= deadline_ns:
        problems = (*problems, "MODE_READ_DEADLINE")
    return tuple(dict.fromkeys(problems))
