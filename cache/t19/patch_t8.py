from pathlib import Path


def patch(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, s.count(old), old[:80])
        s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8", newline="\n")


# F3: premiumIndex fields: '' is absent, like everywhere else in the package
patch(
    "src/trader/adapters/binance/parse_market_rest.py",
    [
        (
            '''    settle = obj.get("estimatedSettlePrice")
    rate = obj.get("lastFundingRate")
''',
            '''    # A missing, null or EMPTY text is absent (``parsing.optional``): a delivery contract on the
    # dapi host sends '' here (T8 review F3); any other text that is not a number rejects the row.
    settle = optional(obj, "estimatedSettlePrice")
    rate = optional(obj, "lastFundingRate")
''',
        )
    ],
)

# F1: a request that never left the machine is not charged
patch(
    "src/trader/adapters/binance/client.py",
    [
        (
            '''    TransportFault,
    extract_rate_limit_headers,''',
            '''    TransportClosedError,
    TransportFault,
    extract_rate_limit_headers,''',
        ),
        (
            '''        except RequestRefusedError:
            budget.refund(ticket)
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.REJECTED, RULE_REQUEST_REFUSED)
            ) from None
''',
            '''        except RequestRefusedError:
            budget.refund(ticket)
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.REJECTED, RULE_REQUEST_REFUSED)
            ) from None
        except TransportClosedError:
            # The transport (or the session) was closed: nothing was sent, so nothing is charged
            # (T8 review F1). The error is the caller's to handle; it is not an exchange answer.
            budget.refund(ticket)
            raise
''',
        ),
    ],
)

# F2: the closed set is a runtime fact
patch(
    "src/trader/adapters/binance/market_client.py",
    [
        (
            '''from trader.adapters.binance.market_endpoints import (
    END_TIME_PARAM,
    INTERVAL_PARAM,
    LIMIT_PARAM,
    SYMBOL_PARAM,''',
            '''from trader.adapters.binance.market_endpoints import (
    END_TIME_PARAM,
    INTERVAL_PARAM,
    LIMIT_PARAM,
    MARKET_ENDPOINTS,
    SYMBOL_PARAM,''',
        ),
        (
            '''RULE_TRANSPORT_CLOSED: Final = "transport:closed"
''',
            '''RULE_TRANSPORT_CLOSED: Final = "transport:closed"
RULE_NOT_IN_TABLE: Final = "local:endpoint_not_in_table"
''',
        ),
        (
            '''Counters (G13): ``diagnostics()`` reports''',
            '''The closed set is a runtime fact (T8 review F2): ``_get`` sends only a row that is, by IDENTITY,
a member of ``MARKET_ENDPOINTS``, and refuses any other (``RULE_NOT_IN_TABLE``) before the budget is
touched. A static scan for the paths of ``historicalTrades``, ``aggTrades`` and the like can be
dodged by a split string or an f-string; a row that is not in the table cannot be dodged.

Counters (G13): ``diagnostics()`` reports''',
        ),
        (
            '''        symbol_given = any(name == SYMBOL_PARAM for name, _ in params)
        try:
            return await self._client.get(endpoint, params)''',
            '''        if not any(endpoint is row for row in MARKET_ENDPOINTS.values()):
            raise self._fail(
                MarketRestFault.REJECTED, "unlisted_endpoint", RULE_NOT_IN_TABLE
            ) from None
        symbol_given = any(name == SYMBOL_PARAM for name, _ in params)
        try:
            return await self._client.get(endpoint, params)''',
        ),
    ],
)

# F5: the market client and its read client must hold the same budget objects
patch(
    "src/trader/adapters/binance/client.py",
    [
        (
            '''    async def get(
        self,
        endpoint: ReadEndpoint,
        params: Sequence[tuple[str, str]] = (),
        *,
        via: HttpSession | None = None,
    ) -> object:''',
            '''    @property
    def budgets(self) -> Mapping[HostKind, WeightBudget]:
        """The budgets this client charges: one per host, the objects of the shared pool."""
        return self._budgets

    async def get(
        self,
        endpoint: ReadEndpoint,
        params: Sequence[tuple[str, str]] = (),
        *,
        via: HttpSession | None = None,
    ) -> object:''',
        )
    ],
)
patch(
    "src/trader/adapters/binance/market_client.py",
    [
        (
            '''        """Create the client. It makes no request until a method is called."""
        self._client = read_client
        self._budgets = budgets''',
            '''        """Create the client. It makes no request until a method is called.

        Raises:
            ValueError: ``budgets`` are not the very budget objects of ``read_client`` (T8 review
                F5): with different objects a 429 would be seen by one and not by the other, and a
                ban that follows a local refusal would be reported as a throttle.
        """
        if set(budgets) != set(read_client.budgets) or any(
            budgets[host] is not read_client.budgets[host] for host in budgets
        ):
            raise ValueError("budgets must be the budget objects of the read client")
        self._client = read_client
        self._budgets = budgets''',
        )
    ],
)
