"""One closed LAB financial episode's original DATA, without result or trade authority.

P12 supplies the actual job, lifecycle closure, native rows and registration references.
The cash change and net R are the existing closure's ExactRatio outputs. This codec neither
recomputes them nor turns consistent caller DATA into a CoreRunSeal or CoreTradeRecord.
BASE/STRESS identifies the execution profile; it is never an incumbent/variant role.
"""

from enum import StrEnum
from typing import Annotated, Final, Literal, Self

from pydantic import Field, StrictBool, StrictStr, field_validator, model_validator

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import Asset
from trader_domain.lab_risk_unit import FilledOriginalRiskUnitCandidate
from trader_domain.lab_spec import JobSpec, RegistrationSource
from trader_domain.lab_vocab import LabModel, Nanoseconds, RawDecimal, Ref
from trader_domain.latency_model import Profile
from trader_domain.learn_records import ExactRatio
from trader_domain.risk_intent import NEW_TRADE, RiskBook, TradeRef
from trader_domain.risk_records import Sha256Hex

Positive = Annotated[RawDecimal, Field(gt=0)]


class FinancialEpisodeFill(LabModel):
    """Original engine.fills index and posted amounts; a fee has no invented fee ID.

    source_fill_index is global within the original engine snapshot. The ordinal in
    original_risk.entry_fills is separately local to the entry order and stays unchanged.
    """

    source_fill_index: Nanoseconds
    fill_sha256: Sha256Hex
    order_id: Ref
    exchange_ns: Nanoseconds
    quantity: Positive
    price: Positive
    maker: StrictBool
    commission: RawDecimal
    realized_pnl: RawDecimal


class FinancialEpisodeFunding(LabModel):
    source_income_index: Nanoseconds
    income_sha256: Sha256Hex
    transaction_id: Ref
    exchange_ns: Nanoseconds
    amount: RawDecimal
    income_type: Ref


class FinancialEpisodeMissing(StrEnum):
    REGISTRATION_SOURCE = "REGISTRATION_SOURCE_UNAVAILABLE"
    TRADE_REFERENCE = "TRADE_REFERENCE_UNAVAILABLE"
    PAIRED_RESULT_REFERENCE = "PAIRED_RESULT_REFERENCE_UNAVAILABLE"
    REGISTERED_PAIR_REFERENCE = "REGISTERED_PAIR_REFERENCE_UNAVAILABLE"
    REGISTERED_PAIR_ROLE_REFERENCE = "REGISTERED_PAIR_ROLE_REFERENCE_UNAVAILABLE"
    MATCHED_STRATUM_REFERENCE = "MATCHED_STRATUM_REFERENCE_UNAVAILABLE"
    CLUSTER_REFERENCE = "CLUSTER_REFERENCE_UNAVAILABLE"
    DEPENDENCE_LAGS = "DEPENDENCE_LAGS_UNAVAILABLE"
    FEE_SOURCE_REFERENCE = "FEE_SOURCE_REFERENCE_UNAVAILABLE"
    FUNDING_SOURCE_REFERENCE = "FUNDING_SOURCE_REFERENCE_UNAVAILABLE"
    COST_POLICY_REFERENCE = "COST_POLICY_REFERENCE_UNAVAILABLE"
    SOURCE_REFERENCE = "SOURCE_REFERENCE_UNAVAILABLE"
    SOURCE_SHA256 = "SOURCE_SHA256_UNAVAILABLE"


_OPTIONAL_FACTS: Final = (
    (FinancialEpisodeMissing.REGISTRATION_SOURCE, "registration_source"),
    (FinancialEpisodeMissing.TRADE_REFERENCE, "trade_ref"),
    (FinancialEpisodeMissing.PAIRED_RESULT_REFERENCE, "paired_result_ref"),
    (FinancialEpisodeMissing.REGISTERED_PAIR_REFERENCE, "registered_pair_ref"),
    (FinancialEpisodeMissing.REGISTERED_PAIR_ROLE_REFERENCE, "registered_pair_role_ref"),
    (FinancialEpisodeMissing.MATCHED_STRATUM_REFERENCE, "matched_stratum_ref"),
    (FinancialEpisodeMissing.CLUSTER_REFERENCE, "cluster_ref"),
    (FinancialEpisodeMissing.DEPENDENCE_LAGS, "dependence_lags"),
    (FinancialEpisodeMissing.FEE_SOURCE_REFERENCE, "fee_source_ref"),
    (FinancialEpisodeMissing.FUNDING_SOURCE_REFERENCE, "funding_source_ref"),
    (FinancialEpisodeMissing.COST_POLICY_REFERENCE, "cost_policy_ref"),
    (FinancialEpisodeMissing.SOURCE_REFERENCE, "source_ref"),
    (FinancialEpisodeMissing.SOURCE_SHA256, "source_sha256"),
)


class LabFinancialEpisodeDocument(LabModel):
    schema_version: Literal[1]
    kind: Literal["LAB_CLOSED_FINANCIAL_EPISODE"]
    job: JobSpec
    batch_id: Sha256Hex
    profile: Profile
    registration_source: RegistrationSource | None
    original_risk: FilledOriginalRiskUnitCandidate
    entry_quantity: ExactRatio
    exit_quantity: ExactRatio
    native_cash_change: ExactRatio
    net_r: ExactRatio
    cash_settlement_currency: Asset
    commission_asset: Asset
    trade_ref: TradeRef | None
    first_boundary: Nanoseconds
    last_boundary: Nanoseconds
    entry_fill_indices: Annotated[tuple[Nanoseconds, ...], Field(min_length=1)]
    exit_fill_indices: Annotated[tuple[Nanoseconds, ...], Field(min_length=1)]
    funding_indices: tuple[Nanoseconds, ...]
    fills: tuple[FinancialEpisodeFill, ...]
    funding: tuple[FinancialEpisodeFunding, ...]
    opening_wallet: ExactRatio
    ending_wallet: ExactRatio
    paired_result_ref: Ref | None
    registered_pair_ref: Ref | None
    registered_pair_role_ref: Ref | None
    matched_stratum_ref: Ref | None
    cluster_ref: Ref | None
    dependence_lags: Nanoseconds | None
    fee_source_ref: Ref | None
    funding_source_ref: Ref | None
    cost_policy_ref: Ref | None
    source_ref: Ref | None
    source_sha256: Sha256Hex | None
    missing_bindings: tuple[Ref, ...]
    missing_facts: tuple[FinancialEpisodeMissing, ...]
    management_source_wire: Annotated[
        StrictStr | None, Field(exclude_if=lambda value: value is None)
    ] = None
<<<<<<< HEAD
    episode_source_wire: Annotated[
        StrictStr | None, Field(exclude_if=lambda value: value is None)
    ] = None

    @field_validator("management_source_wire", "episode_source_wire")
=======

    @field_validator("management_source_wire")
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    @classmethod
    def _canonical_management_source(cls, value: str | None) -> str | None:
        if value is None:
            return None
        raw = value.encode("utf-8")
        if canonical_bytes(loads_strict(raw)) != raw:
<<<<<<< HEAD
            raise ValueError("original source uses its canonical native wire bytes")
=======
            raise ValueError("original management source uses its canonical native wire bytes")
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        return value

    @model_validator(mode="after")
    def _original_join(self) -> Self:
        risk = self.original_risk.original
        if (
            self.job.context.book is not RiskBook.BACKTEST
            or self.job.digest() != risk.job_sha256
            or self.batch_id != risk.batch_id
            or self.profile is not risk.profile
            or self.cash_settlement_currency != risk.settlement_asset
            or self.entry_quantity != self.original_risk.actual_entry_quantity
            or self.exit_quantity != self.entry_quantity
            or not self.job.experiment.window.start_ns
            <= risk.decision_ns
            < self.job.experiment.window.end_ns
        ):
            raise ValueError(
                "financial document names the original BACKTEST job/risk/profile/currency"
            )
        if self.trade_ref == NEW_TRADE:
            raise ValueError("NEW is an absent native trade reference, never a closed trade ID")
        if self.first_boundary > self.last_boundary:
            raise ValueError("original closure boundaries are ordered")
        expected = tuple(
            reason for reason, field in _OPTIONAL_FACTS if getattr(self, field) is None
        )
        if self.missing_facts != expected:
            raise ValueError(
                "nullable facts retain their explicit missing reasons in declared order"
            )
        self._fill_join()
        return self

    def _fill_join(self) -> None:
        for indices in (self.entry_fill_indices, self.exit_fill_indices, self.funding_indices):
            if indices != tuple(sorted(set(indices))):
                raise ValueError("original global ledger indices are distinct and ordered")
        if set(self.entry_fill_indices) & set(self.exit_fill_indices):
            raise ValueError("one original fill is entry or exit, never both")
        if (
            tuple(row.source_fill_index for row in self.fills)
            != tuple(sorted((*self.entry_fill_indices, *self.exit_fill_indices)))
            or tuple(row.source_income_index for row in self.funding) != self.funding_indices
        ):
            raise ValueError("typed native rows match exactly the original closure ledger indices")
        by_index = {row.source_fill_index: row for row in self.fills}
        entries = tuple(by_index[index] for index in self.entry_fill_indices)
        original_entries = self.original_risk.entry_fills
        if len(entries) != len(original_entries) or any(
            row.order_id != self.original_risk.order_id
            or (row.fill_sha256, row.exchange_ns, row.quantity, row.price)
            != (original.fill_sha256, original.exchange_ns, original.quantity, original.price)
            for row, original in zip(entries, original_entries, strict=True)
        ):
            raise ValueError("entry global indices join the original order-local fill content")


def parse_financial_episode_document(raw: bytes) -> LabFinancialEpisodeDocument:
    """Validate one external canonical document. The resulting object is DATA only."""
    if type(raw) is not bytes:
        raise TypeError("financial episode parser requires original canonical bytes")
    if canonical_bytes(loads_strict(raw)) != raw:
        raise ValueError("financial episode document requires canonical JSON bytes")
    return LabFinancialEpisodeDocument.model_validate_json(raw, strict=True)
