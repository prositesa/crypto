"""Explicit keyless Paper composition data; no business constants guessed here."""

from decimal import Decimal
from typing import Annotated, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator

from trader_domain.contract_family import ContractVenue
from trader_domain.paper_native_flat import NativeFlatCapital
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import AckSemantics, ConditionalStore, MarginModeScope, VenueScope
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey

_RTT_HOSTS: Final = {ContractVenue.USD_M: "fapi", ContractVenue.COIN_M: "dapi"}
"""The measured REST round-trip host of each Binance segment (P5 PLAN section 8 latency)."""


class PaperCapital(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always"
    )
    key: InstrumentKey
    wallet: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
    isolated_collateral: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
    leverage: Annotated[StrictInt, Field(ge=1)]

    @model_validator(mode="after")
    def funded(self) -> Self:
        if self.isolated_collateral > self.wallet:
            raise ValueError("explicit isolated allocation exceeds its funded wallet")
        return self


def _absent_financial(value: object) -> bool:
    return value is None


class PaperSettings(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always"
    )
    scope: VenueScope
    profiles: Annotated[tuple[VenueProfile, ...], Field(min_length=1)]
    capital: Annotated[tuple[PaperCapital | NativeFlatCapital, ...], Field(min_length=1)]
    dual_side_position: StrictBool
    multi_assets_margin: StrictBool
    latency_source: Literal["MEASURED_REST_RTT"]
    rest_host: Literal["fapi", "dapi"]
    rtt_max_age_ns: Annotated[StrictInt, Field(gt=0)]
    market_max_age_ns: Annotated[StrictInt, Field(gt=0)]
    impact_bps: Decimal
    queue_factor: Decimal
    fault_rate: Annotated[Decimal, Field(ge=0, le=1, allow_inf_nan=False)]
    seed: Annotated[StrictInt, Field(ge=0)]
    fill_model_version: Literal[1, 2]
    calibration: Literal["UNCALIBRATED"]
    financial_policy_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = Field(
        default=None, exclude_if=_absent_financial
    )

    @model_validator(mode="after")
    def configured(self) -> Self:
        if (
            self.scope.book is not RiskBook.PAPER
            or self.dual_side_position
            or self.multi_assets_margin
        ):
            raise ValueError("only an explicit isolated one-way PAPER scope is implemented")
        native = [type(row) is NativeFlatCapital for row in self.capital]
        if any(native) and (not all(native) or self.financial_policy_sha256 is None):
            raise ValueError("native flat settings require one complete original financial policy")
        expected_host = _RTT_HOSTS.get(self.scope.segment)
        if expected_host != self.rest_host:
            raise ValueError("RTT host must match the actual supported Phase3 listing segment")
        keys = {row.key for row in self.profiles}
        if (
            len(keys) != len(self.profiles)
            or keys != {row.key for row in self.capital}
            or len(keys) != len(self.capital)
        ):
            raise ValueError("every distinct profile has exactly one explicit capital allocation")
        if self.impact_bps != 0:
            raise ValueError("only declared zero impact is implemented")
        if self.fill_model_version == 1:
            if self.queue_factor != 1 or any(p.maker_queue is not None for p in self.profiles):
                raise ValueError("model v1 implements unit queue factor without FM2 policy")
        elif any(
            p.maker_queue is None or p.maker_queue.ahead_factor != self.queue_factor
            for p in self.profiles
        ):
            raise ValueError("model v2 requires each explicit queue policy and its declared factor")
        for profile in self.profiles:
            caps = profile.capabilities
            if (
                caps.scope != self.scope
                or caps.ack_semantics is not AckSemantics.SYNC_STATE
                or caps.margin_mode_scope is not MarginModeScope.PER_SYMBOL
                or caps.conditional_store is not ConditionalStore.SEPARATE_ALGO
                or caps.attached_stop
                or caps.dead_man
            ):
                raise ValueError(
                    "profile capabilities must match the actual keyless Paper implementation"
                )
        return self
