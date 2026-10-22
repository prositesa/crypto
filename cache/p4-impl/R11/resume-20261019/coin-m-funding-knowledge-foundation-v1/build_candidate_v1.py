"""Author CACHE9 only from byte-pinned current preimages; never import product code."""
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
OUT = HERE / 'candidates-v1'
PRE = HERE / 'preimages'
assert not OUT.exists() and not PRE.exists()
paths = [
    'src/trader/adapters/base/transport/model.py',
    'src/trader/adapters/base/transport/httpx2_transport.py',
    'src/trader/adapters/base/transport/stdlib_transport.py',
    'src/trader/adapters/binance/client.py',
    'src/trader/adapters/binance/market_client.py',
    'src/trader_domain/funding_history.py',
    'tests/unit/binance_market/test_market_client.py',
]
pins = {}
for relative in paths:
    raw = (ROOT / relative).read_bytes()
    target = PRE / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    pins[relative] = hashlib.sha256(raw).hexdigest()

def source(relative):
    return (PRE / relative).read_text(encoding='utf-8')

def save(relative, text):
    target = OUT / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.encode('utf-8'))

def replace_one(text, old, new):
    assert text.count(old) == 1, old[:100]
    return text.replace(old, new)

p = paths[0]
s = replace_one(source(p), '    elapsed_ms: int = Field(ge=0)\n',
    '    elapsed_ms: int = Field(ge=0)\n'
    '    body_available_mono_ns: int | None = Field(\n'
    '        default=None, exclude_if=lambda value: value is None\n'
    '    )\n')
save(p, s)
for p, start in [(paths[1], 'start_ns'), (paths[2], 'job.start_ns')]:
    s = source(p)
    marker = '        check_body_length(declared, len(body), prepared.description)\n        return HttpResponse('
    s = replace_one(s, marker, '        check_body_length(declared, len(body), prepared.description)\n'
                    '        frozen_body = bytes(body)\n'
                    '        body_available_mono_ns = self._clock.monotonic_ns()\n'
                    '        return HttpResponse(')
    s = replace_one(s, '            body=bytes(body),\n'
                    f'            elapsed_ms=(self._clock.monotonic_ns() - {start}) // NS_PER_MS,',
                    '            body=frozen_body,\n'
                    f'            elapsed_ms=(body_available_mono_ns - {start}) // NS_PER_MS,\n'
                    '            body_available_mono_ns=body_available_mono_ns,')
    save(p, s)

p = paths[3]
s = replace_one(source(p), 'from dataclasses import replace\n',
                'from dataclasses import dataclass, replace\nfrom hashlib import sha256\n')
s = replace_one(s, '_UNDECODABLE: Final = object()\n',
                '_UNDECODABLE: Final = object()\n'
                'RULE_OBSERVATION_MISSING: Final = "local:body_observation_unavailable"\n'
                'RULE_OBSERVATION_SIGNED: Final = "local:observed_read_must_be_unsigned"\n')
carrier = '''@dataclass(frozen=True, slots=True, repr=False)
class _ObservedJson:
    """Accepted payload plus supplied unqualified facts, never a provenance capability."""

    payload: object
    body_available_mono_ns: int
    body_sha256: str

    def __repr__(self) -> str:
        """Keep payload, request values and hash out of incidental descriptions."""
        return "_ObservedJson()"


'''
s = replace_one(s, 'class ReadClient:\n', carrier + 'class ReadClient:\n')
observed = '''    async def get_observed(
        self, endpoint: ReadEndpoint, params: Sequence[tuple[str, str]] = ()
    ) -> _ObservedJson:
        """Read once, retaining supplied body facts without native or Clock authority.

        The private shallow snapshot precedes interpretation's budget callbacks. Its body is
        immutable bytes, so mutation of the donated response cannot change decoder/hash binding.
        Status/ban/header effects precede refusal of missing or malformed optional metadata.
        """
        operation = endpoint.name
        if endpoint.signed:
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.REJECTED, RULE_OBSERVATION_SIGNED)
            )
        request = self._request(operation, endpoint, params)
        budget = self._budgets[endpoint.host]
        symbol_given = any(name == SYMBOL_PARAM for name, _ in params)
        ticket = self._admit(operation, budget, endpoint, symbol_given=symbol_given)
        response = await self._send(operation, budget, ticket, request, None)
        snapshot = HttpResponse.model_copy(response)
        body = snapshot.body
        mono = snapshot.body_available_mono_ns
        payload = self._interpret(operation, budget, ticket, snapshot, endpoint)
        if type(mono) is not int:
            raise ExchangeReadError(
                operation, local_outcome(OutcomeClass.INDETERMINATE, RULE_OBSERVATION_MISSING)
            )
        return _ObservedJson(payload, mono, sha256(body).hexdigest())

'''
s = replace_one(s, '    # -- steps ', observed + '    # -- steps ')
save(p, s)

p = paths[4]
s = replace_one(source(p), 'from trader.adapters.binance.client import RULE_BUDGET_PREFIX, ReadClient\n',
                'from trader.adapters.binance.client import RULE_BUDGET_PREFIX, ReadClient, _ObservedJson\n')
s = replace_one(s, 'from trader_domain.funding_history import FundingHistoryPage, FundingHistoryRequest\n',
                'from trader_domain.funding_history import (\n'
                '    FundingHistoryObservation, FundingHistoryPage, FundingHistoryRequest,\n)\n')
method = '''    async def fetch_coin_m_funding_history_observed(
        self,
        *,
        symbol: str,
        limit: int,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> FundingHistoryObservation:
        """Read historical facts with supplied, unqualified body/page monotonic samples.

        Numeric order does not prove shared Clock coordinates or original transport execution.
        Neither sample is UTC, currentness, prediction or native source/risk authority.
        """
        endpoint = COIN_M_FUNDING_HISTORY
        request = self._local(
            endpoint.name,
            lambda: FundingHistoryRequest(
                venue=ContractVenue.COIN_M,
                symbol=symbol,
                limit=limit,
                start_ms=start_ms,
                end_ms=end_ms,
            ),
        )
        name = self._local(endpoint.name, lambda: _checked_symbol(request.symbol))
        params = [(SYMBOL_PARAM, name), (LIMIT_PARAM, str(request.limit))]
        if request.start_ms is not None:
            params.append((START_TIME_PARAM, str(request.start_ms)))
        if request.end_ms is not None:
            params.append((END_TIME_PARAM, str(request.end_ms)))
        observed = await self._get_observed(endpoint, tuple(params))
        page = self._whole(
            endpoint, lambda: parse_coin_m_funding_history(observed.payload, request=request)
        )
        page_mono = self._clock.monotonic_ns()
        return self._whole(
            endpoint,
            lambda: FundingHistoryObservation(
                page=page,
                body_available_mono_ns=observed.body_available_mono_ns,
                page_accepted_mono_ns=page_mono,
                body_sha256=observed.body_sha256,
            ),
        )

    async def _get_observed(
        self, endpoint: ReadEndpoint, params: tuple[tuple[str, str], ...]
    ) -> _ObservedJson:
        """Map original pipeline failures without another request or interpretation."""
        if not any(endpoint is row for row in MARKET_ENDPOINTS.values()):
            raise self._fail(
                MarketRestFault.REJECTED, "unlisted_endpoint", RULE_NOT_IN_TABLE
            ) from None
        symbol_given = any(name == SYMBOL_PARAM for name, _ in params)
        try:
            return await self._client.get_observed(endpoint, params)
        except ExchangeReadError as error:
            raise self._translate(endpoint, error, symbol_given=symbol_given) from None
        except TransportClosedError:
            raise self._fail(
                MarketRestFault.UNREACHABLE, endpoint.name, RULE_TRANSPORT_CLOSED
            ) from None

'''
s = replace_one(s, '    def _live_risk_terminal(', method + '    def _live_risk_terminal(')
save(p, s)

p = paths[5]
s = source(p) + '''


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class FundingHistoryObservation:
    """Supplied unqualified historical-page/body facts; no provenance or Clock authority.

    A numeric order check does not prove that the two samples use the same Clock coordinate.
    The record does not authorize currentness, UTC, prediction, publication or risk ingestion.
    """

    page: FundingHistoryPage
    body_available_mono_ns: int
    page_accepted_mono_ns: int
    body_sha256: str

    def __post_init__(self) -> None:
        """Refuse foreign fields before their protocols; keep fixed, payload-free errors."""
        if type(self.page) is not FundingHistoryPage:
            raise ValueError("history observation requires a native page")
        if any(
            type(value) is not int
            for value in (self.body_available_mono_ns, self.page_accepted_mono_ns)
        ):
            raise ValueError("history observation requires native integer samples")
        if self.body_available_mono_ns > self.page_accepted_mono_ns:
            raise ValueError("history observation samples are reversed")
        if (
            type(self.body_sha256) is not str
            or len(self.body_sha256) != 64
            or any(char not in "0123456789abcdef" for char in self.body_sha256)
        ):
            raise ValueError("history observation requires a lowercase SHA256 digest")

    def __repr__(self) -> str:
        """Omit page, request, rates, digest and samples from incidental descriptions."""
        return "FundingHistoryObservation()"
'''
save(p, s)
p = paths[6]
s = replace_one(source(p), '        "fetch_coin_m_funding_history",\n',
                '        "fetch_coin_m_funding_history",\n        "fetch_coin_m_funding_history_observed",\n')
save(p, s)
(HERE/'preimage-pins.json').write_bytes((json.dumps(pins,indent=2)+'\n').encode())
print(json.dumps({'production':6,'old_surface_test':1,'preimages':pins}))
