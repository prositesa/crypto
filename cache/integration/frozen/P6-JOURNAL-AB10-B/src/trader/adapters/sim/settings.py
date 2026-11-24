"""Explicit deterministic simulation settings; sim.* remains opt-in (P5 E10)."""

from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator

from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import AckSemantics, ConditionalStore, MarginModeScope, VenueScope
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey


class SimCapital(BaseModel):
    """Explicit per-instrument isolated capital allocation, in its margin asset."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always"
    )
    key: InstrumentKey
    wallet: Annotated[Decimal, Field(strict=True, allow_inf_nan=False, gt=0)]
    isolated_collateral: Annotated[Decimal, Field(strict=True, allow_inf_nan=False, gt=0)]
    leverage: Annotated[StrictInt, Field(ge=1)]

    @model_validator(mode="after")
    def _funded(self) -> Self:
        if self.isolated_collateral > self.wallet:
            raise ValueError("isolated capital must be funded by its explicit wallet allocation")
        return self


class SimSettings(BaseModel):
    """No venue, profile, clock, wallet, mode or financial constant is guessed."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always"
    )
    scope: VenueScope
    profiles: Annotated[tuple[VenueProfile, ...], Field(min_length=1)]
    capital: Annotated[tuple[SimCapital, ...], Field(min_length=1)]
    dual_side_position: StrictBool
    multi_assets_margin: StrictBool
    # FakeBinance's RV switch of the same name: whether a client id of a terminal order may be
    # sent again (then it executes again); a working order's id is always refused with -4116.
    closed_client_id_reusable: StrictBool

    @model_validator(mode="after")
    def _supported(self) -> Self:
        if self.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST}:
            raise ValueError("SimExchange serves only explicit virtual books")
        keys = tuple(row.key for row in self.profiles)
        if (
            len(set(keys)) != len(keys)
            or set(keys) != {row.key for row in self.capital}
            or len(self.capital) != len(keys)
        ):
            raise ValueError(
                "every distinct instrument has exactly one explicit capital allocation"
            )
        if self.dual_side_position or self.multi_assets_margin:
            raise ValueError("the specified isolated model is one-way and single-asset")
        for row in self.profiles:
            caps = row.capabilities
            if (
                caps.scope != self.scope
                or caps.ack_semantics is not AckSemantics.SYNC_STATE
                or caps.margin_mode_scope is not MarginModeScope.PER_SYMBOL
                or caps.conditional_store is not ConditionalStore.SEPARATE_ALGO
            ):
                raise ValueError(
                    "profile must explicitly declare the implemented Sim port semantics"
                )
            if caps.attached_stop or caps.dead_man:
                raise ValueError("Sim does not claim an attached-stop or dead-man facility")
        return self
