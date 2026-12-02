"""Read-only V2 account observations: native assets, explicit scope and verified page cut.

All account amounts are exact native decimal text. The read time and audit cut are local Store
metadata, never a new venue observation, key state, healthy flag or converted equity total.
The original same-Core framing and frame bound apply; no new socket/client/authority exists.
"""

from decimal import Decimal, InvalidOperation
from typing import Annotated, Final, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictStr,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.canonical_json import (
    CanonicalJsonError,
    canonical_bytes,
    canonical_sha256,
    loads_strict,
)
from trader_domain.contract_family import ContractVenue, decimal_text
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError, frame_length
from trader_domain.risk_records import GENESIS_HASH, Sha256Hex
from trader_domain.venues import VenueId, venue_of

ACCOUNT_PAGE_MAX: Final = 64
ACCOUNT_WIRE_VERSION: Final = 2
_Nat = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]
_Positive = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]
_Text = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=512)]
_RequestId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
]
AccountReadVerb = Literal[
    "account.balances", "account.income", "account.fills", "account.orders", "account.equity_series"
]


def _decimal_text(value: str) -> str:
    try:
        number = Decimal(value)
        if not number.is_finite() or decimal_text(number) != value:
            raise ValueError("native canonical decimal text is required")
    except InvalidOperation:
        raise ValueError("native canonical decimal text is required") from None
    return value


AmountText = Annotated[StrictStr, Field(max_length=1024), AfterValidator(_decimal_text)]


class _Closed(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", allow_inf_nan=False)


class AccountAuditCut(_Closed):
    sequence: _Nat
    row_hash: Sha256Hex

    @model_validator(mode="after")
    def empty_hash(self) -> Self:
        if self.sequence == 0 and self.row_hash != GENESIS_HASH:
            raise ValueError("an empty cut must carry the original genesis hash")
        return self


class AccountReadCursor(_Closed):
    cut: AccountAuditCut
    query_sha256: Sha256Hex
    after_audit_seq: _Positive
    after_key: Annotated[tuple[_Text, ...], Field(min_length=1, max_length=4)]

    @model_validator(mode="after")
    def inside_cut(self) -> Self:
        if self.after_audit_seq > self.cut.sequence:
            raise ValueError("the cursor must be inside its original audit cut")
        return self


class _Wire(_Closed):
    v: Literal[2]

    @field_validator("v", mode="before")
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value != ACCOUNT_WIRE_VERSION:
            raise ValueError("native account wire version two is required")
        return value


class AccountReadRequestV2(_Wire):
    request_id: _RequestId
    verb: AccountReadVerb
    book: Literal["LIVE"]
    venue_id: VenueId | None
    from_ms: _Nat | None
    to_ms: _Nat | None
    limit: Annotated[int, Field(strict=True, ge=1, le=ACCOUNT_PAGE_MAX)]
    cursor: AccountReadCursor | None

    def query_sha256(self) -> str:
        return canonical_sha256(self.model_dump(mode="json", exclude={"request_id", "cursor"}))

    @model_validator(mode="after")
    def page_context(self) -> Self:
        window = self.verb in {"account.income", "account.fills"}
        if window:
            if self.from_ms is None or self.to_ms is None or self.from_ms >= self.to_ms:
                raise ValueError("the half-open event-time window must be ordered")
        elif self.from_ms is not None or self.to_ms is not None:
            raise ValueError("this read does not define an event-time window")
        if self.cursor is not None:
            key_size = 4 if self.verb == "account.fills" else 1
            if (
                self.cursor.query_sha256 != self.query_sha256()
                or len(self.cursor.after_key) != key_size
            ):
                raise ValueError("the cursor belongs to another native query")
        return self


class _Observed(_Closed):
    book: Literal["LIVE"]
    venue_id: VenueId
    venue: ContractVenue
    observed_utc_ns: _Nat

    @model_validator(mode="after")
    def native_scope(self) -> Self:
        if venue_of(self.venue) is not self.venue_id:
            raise ValueError("native account and segment must agree")
        return self


class AccountBalanceV2(_Observed):
    row_kind: Literal["balance"]
    snapshot_id: _Text
    margin_asset: _Text
    wallet_balance: AmountText
    available_balance: AmountText | None
    unrealized_pnl: AmountText | None
    exchange_time_ms: _Nat | None
    maker_fee: AmountText | None
    taker_fee: AmountText | None
    fee_tier: _Nat | None


class AccountIncomeV2(_Observed):
    row_kind: Literal["income"]
    income_id: _Text
    symbol: _Text | None
    transaction_id: _Text
    income_type: _Text
    asset: _Text
    amount: AmountText
    event_time_ms: _Nat


class AccountFillV2(_Observed):
    row_kind: Literal["fill"]
    symbol: _Text
    trade_id: _Text
    order_id: _Text
    client_id: _Text | None
    side: _Text
    qty: AmountText
    price: AmountText
    commission: AmountText | None
    commission_asset: _Text | None
    realized_pnl: AmountText | None
    realized_pnl_asset: None
    event_time_ms: _Nat
    ownership: _Text


class AccountOrderV2(_Observed):
    row_kind: Literal["order"]
    client_id: _Text
    intent_id: _Text
    symbol: _Text
    order_id: _Text | None
    algo_id: _Text | None
    kind: _Text
    side: _Text | None
    order_type: _Text | None
    tif: _Text | None
    qty: AmountText | None
    price: AmountText | None
    trigger: AmountText | None
    reduce_only: bool
    close_position: bool | None
    state: _Text
    cum_qty: AmountText
    average_price: AmountText | None
    origin: _Text
    last_exchange_T: _Nat | None  # noqa: N815 -- Original source field, no invented observation time.


AccountObservationV2 = Annotated[
    AccountBalanceV2 | AccountIncomeV2 | AccountFillV2 | AccountOrderV2,
    Field(discriminator="row_kind"),
]


class AccountReadReplyV2(_Wire):
    request_id: _RequestId
    verb: AccountReadVerb
    query: AccountReadRequestV2
    as_of_utc_ns: _Nat
    cut: AccountAuditCut
    rows: Annotated[tuple[AccountObservationV2, ...], Field(max_length=ACCOUNT_PAGE_MAX)]
    missing_venues: tuple[VenueId, ...]
    next_cursor: AccountReadCursor | None

    @model_validator(mode="after")
    def exact_query(self) -> Self:
        kinds = {
            "account.balances": "balance",
            "account.income": "income",
            "account.fills": "fill",
            "account.orders": "order",
        }
        if (
            self.request_id != self.query.request_id
            or self.verb != self.query.verb
            or len(self.rows) > self.query.limit
            or self.verb not in kinds
            or any(row.row_kind != kinds[self.verb] for row in self.rows)
            or any(
                self.query.venue_id is not None and row.venue_id is not self.query.venue_id
                for row in self.rows
            )
            or len(set(self.missing_venues)) != len(self.missing_venues)
            or (self.verb != "account.balances" and self.missing_venues)
            or any(row.venue_id in self.missing_venues for row in self.rows)
            or (
                self.query.venue_id is not None
                and any(venue is not self.query.venue_id for venue in self.missing_venues)
            )
        ):
            raise ValueError("the account reply differs from the native query")
        if self.query.cursor is not None and self.cut != self.query.cursor.cut:
            raise ValueError("the reply must retain the requested audit cut")
        if self.next_cursor is not None and (
            not self.rows
            or self.next_cursor.cut != self.cut
            or self.next_cursor.query_sha256 != self.query.query_sha256()
            or len(self.next_cursor.after_key) != (4 if self.verb == "account.fills" else 1)
            or (
                self.query.cursor is not None
                and (self.next_cursor.after_audit_seq, self.next_cursor.after_key)
                >= (self.query.cursor.after_audit_seq, self.query.cursor.after_key)
            )
        ):
            raise ValueError("the continuation must retain its original query and cut")
        for row in self.rows:
            if isinstance(row, AccountIncomeV2 | AccountFillV2) and not (
                self.query.from_ms is not None
                and self.query.to_ms is not None
                and self.query.from_ms <= row.event_time_ms < self.query.to_ms
            ):
                raise ValueError("the native row lies outside the half-open event-time window")
        return self


class AccountReadRefusedV2(_Wire):
    request_id: _RequestId | None
    verb: Literal["refused"]
    code: PortalRefusalCode
    detail: Literal["PEER_REFUSED", "SOURCE_UNAVAILABLE", "CURSOR_CHANGED", "BAD_REQUEST", "LIMIT"]


AccountReadResponseV2 = AccountReadReplyV2 | AccountReadRefusedV2
_REQUEST: Final = TypeAdapter(AccountReadRequestV2)
_REPLY: Final[TypeAdapter[AccountReadResponseV2]] = TypeAdapter(
    Annotated[AccountReadResponseV2, Field(discriminator="verb")]
)


def _pack(value: _Wire) -> bytes:
    body = canonical_bytes(value.model_dump(mode="json"))
    if not 0 < len(body) <= MAX_FRAME_BYTES:
        raise WireError("account frame size refused")
    return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body


def _decode[T: _Wire](frame: bytes, adapter: TypeAdapter[T]) -> T:
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    body = frame[FRAME_HEADER_BYTES:]
    if len(body) != size:
        raise WireError("account frame length differs")
    try:
        if canonical_bytes(loads_strict(body)) != body:
            raise WireError("noncanonical account frame")
        parsed = adapter.validate_json(body, strict=True)
        if _pack(parsed) != frame:
            raise WireError("noncanonical account fields")
    except (CanonicalJsonError, ValidationError, ValueError, TypeError):
        raise WireError("invalid account read frame") from None
    else:
        return parsed


def encode_account_request(value: AccountReadRequestV2) -> bytes:
    return _pack(value)


def decode_account_request(frame: bytes) -> AccountReadRequestV2:
    return _decode(frame, _REQUEST)


def encode_account_reply(value: AccountReadResponseV2) -> bytes:
    return _pack(value)


def decode_account_reply(frame: bytes) -> AccountReadResponseV2:
    return _decode(frame, _REPLY)


def validate_account_response(request: AccountReadRequestV2, reply: AccountReadResponseV2) -> None:
    if reply.request_id != request.request_id or (
        isinstance(reply, AccountReadReplyV2) and reply.query != request
    ):
        raise WireError("the account response belongs to another request")
