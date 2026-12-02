"""Closed private brain display DATA; unhooked from native wire and HTTP.

Selectors, hashes and views authenticate no caller and grant no inference/sign-in
authority. Unknown identity has no invented context or refresh generation. The
page/field bounds limit display encoding, never account creation or retention.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Final, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictStr,
    field_validator,
    model_validator,
)

from trader_domain.brain_catalog import ProviderId, TermsStatus, VendorPlan
from trader_domain.brain_identity import EmailState, IdentityReason
from trader_domain.brain_ids import (
    MAX_INT64,
    AccountId,
    CycleId,
    DecisionId,
    EpisodeId,
    ModelId,
    PackRef,
    Sha256Hex,
    SignInSessionId,
)
from trader_domain.brain_pack import PackSymbol
from trader_domain.brain_records import (
    DecisionMode,
    DisabledReason,
    ExchangeTimingV1,
    FinalDecisionOrigin,
    OriginalDeadlineV1,
    OutcomeView,
    ProviderBookState,
    SwitchReason,
)
from trader_domain.brain_status import ProviderDisplay
from trader_domain.brain_wire import (
    SIGNIN_FINAL_STATES,
    BrainReason,
    DeviceCode,
    SignInState,
    SignInUrl,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import MAX_FRAME_BYTES

MAX_PRIVATE_PAGE_ROWS: Final = 128
DEFAULT_PRIVATE_PAGE_ROWS: Final = 64
_TIMED_DISCUSSION_VERSION: Final = 3
_UInt = Annotated[int, Field(strict=True, ge=0, le=MAX_INT64)]
_Text = Annotated[StrictStr, Field(max_length=4096)]


class PrivateProjectionRefusedError(ValueError):
    """Data-free refusal; never includes a selector, challenge or native object."""

    def __init__(self) -> None:
        super().__init__("PRIVATE_BRAIN_PROJECTION_REFUSED")


class _Closed(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        strict=True,
        extra="forbid",
        revalidate_instances="always",
        hide_input_in_errors=True,
        allow_inf_nan=False,
    )

    @field_validator("schema_version", "storage_revision", mode="before", check_fields=False)
    @classmethod
    def native_revision(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("PRIVATE_NATIVE_REVISION_REQUIRED")
        return value


class PortalRead(_Closed):
    """Deny-only selection; native/HTTP caller authentication belongs elsewhere."""

    provider_id: ProviderId
    account_id: AccountId | None = Field(default=None, repr=False)
    session_id: SignInSessionId | None = Field(default=None, repr=False)
    after_account_id: AccountId | None = Field(default=None, repr=False)
    expected_journal_tip: Sha256Hex | None = None
    expected_settings_generation: _UInt | None = None
    page_size: Annotated[int, Field(strict=True, ge=1, le=MAX_PRIVATE_PAGE_ROWS)] = (
        DEFAULT_PRIVATE_PAGE_ROWS
    )

    @model_validator(mode="after")
    def scoped(self) -> Self:
        if self.session_id is not None and self.account_id is None:
            raise ValueError("PRIVATE_SCOPE_REQUIRED")
        if self.after_account_id is not None and (
            self.expected_journal_tip is None or self.account_id is not None
        ):
            raise ValueError("PRIVATE_CURSOR_PROVENANCE_REQUIRED")
        return self


class PortalSettingsIdentity(_Closed):
    generation: _UInt
    sha256: Sha256Hex
    record_hash: Sha256Hex
    storage_revision: Literal[1, 2]


class PortalTerms(_Closed):
    register_version: _UInt
    status: TermsStatus | None
    reason: _Text | None
    source: _Text | None
    checked_utc: date | None
    warn: StrictBool | None
    recheck_note: _Text | None


class PortalActivation(_Closed):
    account_id: AccountId = Field(repr=False)
    reason: SwitchReason
    recorded_utc_ns: _UInt
    activation_generation: Annotated[int, Field(strict=True, ge=1, le=MAX_INT64)]
    effective_utc_ns: _UInt | None


class PortalLastState(_Closed):
    """Historical durable transition, explicitly not current readiness."""

    state: ProviderBookState
    display: ProviderDisplay
    at_utc_ns: _UInt
    cause: BrainReason | None
    until_utc_ns: _UInt | None
    disabled_reason: DisabledReason | None


class PortalIdentityUnavailable(_Closed):
    """No native metadata collector/binding exists in this component."""

    email_state: Literal[EmailState.UNKNOWN] = EmailState.UNKNOWN
    reason: Literal[IdentityReason.NO_OBSERVATION] = IdentityReason.NO_OBSERVATION
    source: None = None
    observed_utc_ns: None = None
    email: None = Field(default=None, repr=False)


class PortalAccount(_Closed):
    provider_id: ProviderId
    account_id: AccountId = Field(repr=False)
    plan: VendorPlan | None
    added_utc_ns: _UInt
    removed_utc_ns: _UInt | None
    terms: PortalTerms
    last_state: PortalLastState | None
    identity: PortalIdentityUnavailable = Field(default_factory=PortalIdentityUnavailable)


class PortalModels(_Closed):
    forecaster: ModelId | None
    advisor: ModelId | None
    final: ModelId | None
    available_models: Literal["UNKNOWN"] = "UNKNOWN"


class PortalSignIn(_Closed):
    provider_id: ProviderId
    account_id: AccountId = Field(repr=False)
    session_id: SignInSessionId = Field(repr=False)
    state: SignInState
    url: SignInUrl | None = Field(repr=False)
    user_code: DeviceCode | None = Field(repr=False)
    needs_paste: StrictBool
    expires_utc_ns: _UInt | None
    challenge_expired: StrictBool

    @model_validator(mode="after")
    def no_final_material(self) -> Self:
        if (self.state in SIGNIN_FINAL_STATES or self.challenge_expired) and (
            self.url is not None or self.user_code is not None or self.needs_paste
        ):
            raise ValueError("PRIVATE_FINAL_CHALLENGE_MATERIAL_REFUSED")
        return self


class BrainPortalView(_Closed):
    """Private response only; never broadcast as generic SSE or write to logs."""

    schema_version: Literal[1] = 1
    as_of_utc_ns: _UInt
    provider_id: ProviderId
    settings: PortalSettingsIdentity
    journal_tip: Sha256Hex
    accounts_sha256: Sha256Hex
    active: PortalActivation | None
    pending: PortalActivation | None
    models: PortalModels
    accounts: Annotated[tuple[PortalAccount, ...], Field(max_length=MAX_PRIVATE_PAGE_ROWS)] = Field(
        repr=False
    )
    total_accounts: _UInt
    next_after_account_id: AccountId | None = Field(repr=False)
    signin: PortalSignIn | None = Field(repr=False)
    dispatch_capability: Literal["UNVERIFIED"] = "UNVERIFIED"

    @model_validator(mode="after")
    def coherent(self) -> Self:
        ids = tuple(row.account_id for row in self.accounts)
        if (
            len(ids) != len(set(ids))
            or len(ids) > self.total_accounts
            or any(row.provider_id is not self.provider_id for row in self.accounts)
            or (
                self.next_after_account_id is not None
                and (not ids or self.next_after_account_id != ids[-1])
            )
            or (
                self.signin is not None
                and (
                    self.signin.provider_id is not self.provider_id
                    or self.signin.account_id not in ids
                    or self.signin.challenge_expired
                    != (
                        self.signin.expires_utc_ns is not None
                        and self.as_of_utc_ns >= self.signin.expires_utc_ns
                    )
                )
            )
        ):
            raise ValueError("PRIVATE_VIEW_SCOPE_REFUSED")
        return self


def private_view_bytes(view: BrainPortalView) -> bytes:
    """Bound a private payload; future wire envelope must apply its own cap too."""
    if type(view) is not BrainPortalView:
        raise PrivateProjectionRefusedError
    try:
        native = BrainPortalView.model_validate(
            {name: getattr(view, name) for name in BrainPortalView.model_fields}, strict=True
        )
        raw = canonical_bytes(native.model_dump(mode="json", warnings="error"))
    except (ValueError, TypeError):
        raise PrivateProjectionRefusedError from None
    if not raw or len(raw) > MAX_FRAME_BYTES:
        raise PrivateProjectionRefusedError
    return raw


type PortalAiBook = Literal["PREDICT_ONLY", "PAPER"]


class PortalAiBookState(_Closed):
    book: PortalAiBook
    settings_sha256: Sha256Hex


class PortalAiBookWrite(_Closed):
    book: PortalAiBook
    if_settings_sha256: Sha256Hex


class DiscussionRead(_Closed):
    """One bounded history read; source selection stays with the original owner."""

    limit: Annotated[int, Field(strict=True, ge=1, le=MAX_PRIVATE_PAGE_ROWS)] = (
        DEFAULT_PRIVATE_PAGE_ROWS
    )


class PortalDiscussionOpening(_Closed):
    source_record_hash: Sha256Hex
    at_utc_ns: _UInt
    opened: ExchangeTimingV1
    deadline: OriginalDeadlineV1
    started_record_hash: Sha256Hex
    candidate_record_hash: Sha256Hex
    final_origin: FinalDecisionOrigin | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class PortalDiscussionDecision(_Closed):
    """Structured legacy and timed decision facts with their actual references."""

    source_record_hash: Sha256Hex
    at_utc_ns: _UInt
    version: Literal[1, 2, 3]
    decision_id: DecisionId
    mode: DecisionMode | None
    book: Literal["PAPER", "SIMULATION"] | None
    outcome: OutcomeView = Field(repr=False)
    published: ExchangeTimingV1 | None
    episode_opened_record_hash: Sha256Hex | None
    final_call_record_hash: Sha256Hex | None
    final_origin: FinalDecisionOrigin | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @field_validator("version", mode="before")
    @classmethod
    def native_decision_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("PRIVATE_NATIVE_REVISION_REQUIRED")
        return value

    @model_validator(mode="after")
    def versioned_facts(self) -> Self:
        if self.version == _TIMED_DISCUSSION_VERSION:
            if (
                self.mode is not DecisionMode.EARLY
                or self.book is not None
                or self.published is None
                or self.episode_opened_record_hash is None
                or (self.outcome.final is not None and self.final_call_record_hash is None)
            ):
                raise ValueError("PRIVATE_DISCUSSION_VERSION_REFUSED")
            return self
        if any(
            value is not None
            for value in (
                self.published,
                self.episode_opened_record_hash,
                self.final_call_record_hash,
                self.final_origin,
            )
        ):
            raise ValueError("PRIVATE_DISCUSSION_VERSION_REFUSED")
        valid = (
            self.mode is DecisionMode.EARLY and self.book is None
            if self.version == 1
            else self.mode is None and self.book is not None
        )
        if not valid:
            raise ValueError("PRIVATE_DISCUSSION_VERSION_REFUSED")
        return self


class PortalDiscussionRow(_Closed):
    episode_id: EpisodeId
    cycle_id: CycleId
    symbol: PackSymbol
    pack_ref: PackRef
    opening: PortalDiscussionOpening | None
    decision: PortalDiscussionDecision | None = Field(repr=False)

    @model_validator(mode="after")
    def same_outcome(self) -> Self:
        if self.decision is not None and (
            self.decision.outcome.pack_ref != self.pack_ref
            or self.decision.outcome.symbol != self.symbol
        ):
            raise ValueError("PRIVATE_DISCUSSION_SCOPE_REFUSED")
        if self.decision is not None:
            source = None if self.opening is None else self.opening.source_record_hash
            origin = None if self.opening is None else self.opening.final_origin
            if (
                self.decision.episode_opened_record_hash != source
                or self.decision.final_origin != origin
            ):
                raise ValueError("PRIVATE_DISCUSSION_SCOPE_REFUSED")
        return self


class PortalDiscussionView(_Closed):
    source_entry_count: _UInt
    source_tip_hash: Sha256Hex
    rows: Annotated[tuple[PortalDiscussionRow, ...], Field(max_length=MAX_PRIVATE_PAGE_ROWS)] = (
        Field(repr=False)
    )
    total: _UInt

    @model_validator(mode="after")
    def bounded_source(self) -> Self:
        if (not self.rows and self.total != 0) or not (
            len(self.rows) <= self.total <= self.source_entry_count
        ):
            raise ValueError("PRIVATE_DISCUSSION_COUNT_REFUSED")
        return self
