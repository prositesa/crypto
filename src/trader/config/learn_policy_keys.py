"""Declared LE10 rollback keys and a DATA projection to the original policy.

Learning PLAN 5.7 and section 7 fix these eight defaults. The existing learn.*
namespace owns their HUMAN-only rows and AI NEVER reach. This module neither
registers them globally nor publishes a policy or supplies native authority.

The original factories are explicit inputs so keys.py can later consume this
module without an import cycle or a second decimal parser.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Final, Protocol

from trader.config.errors import ConfigIssue, IssueKind
from trader.config.vocab import KeyClass
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_rollback import RollbackPolicy

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader.config.registry import AnyKey, Key

SOURCE_PLAN: Final = "Learning PLAN 5.7 / section 7 learn.rb.*; approved HUMAN-owned defaults"
FREQ_THROTTLE_KEY: Final = "learn.rb.freq_throttle"
FREQ_ROLLBACK_KEY: Final = "learn.rb.freq_rollback"


class DecimalKeyFactory(Protocol):
    def __call__(
        self,
        name: str,
        *,
        default: Decimal,
        source: str,
        ge: Decimal | None = ...,
        gt: Decimal | None = ...,
        le: Decimal | None = ...,
        cls: KeyClass = ...,
    ) -> Key[Decimal]: ...


class IntKeyFactory(Protocol):
    def __call__(
        self,
        name: str,
        *,
        default: int,
        source: str,
        ge: int = ...,
        le: int = ...,
        cls: KeyClass = ...,
    ) -> Key[int]: ...


class SettingsValues(Protocol):
    """An original validated Settings snapshot; an absent value must raise."""

    def get[T](self, key: Key[T]) -> T: ...


@dataclass(frozen=True, slots=True)
class RollbackPolicyKeys:
    cost_ratio: Key[Decimal]
    cost_min_fills: Key[int]
    slip_cap_share_max: Key[Decimal]
    brier_min_n_eff: Key[Decimal]
    ece_max: Key[Decimal]
    freq_throttle: Key[Decimal]
    freq_rollback: Key[Decimal]
    flagged_share_max: Key[Decimal]

    @property
    def all(self) -> tuple[AnyKey, ...]:
        return (
            self.cost_ratio,
            self.cost_min_fills,
            self.slip_cap_share_max,
            self.brier_min_n_eff,
            self.ece_max,
            self.freq_throttle,
            self.freq_rollback,
            self.flagged_share_max,
        )

    def project(self, settings: SettingsValues, *, policy_hash: str) -> RollbackPolicy:
        """Decode validated values; no default, hash mint or publication lives here."""
        return RollbackPolicy(
            policy_hash=policy_hash,
            cost_ratio_max=settings.get(self.cost_ratio),
            cost_min_fills=settings.get(self.cost_min_fills),
            slip_cap_share_max=settings.get(self.slip_cap_share_max),
            brier_min_n_eff=settings.get(self.brier_min_n_eff),
            ece_max=settings.get(self.ece_max),
            freq_throttle=settings.get(self.freq_throttle),
            freq_rollback=settings.get(self.freq_rollback),
            flagged_share_max=settings.get(self.flagged_share_max),
        )


def _open_share(key: Key[Decimal]) -> Key[Decimal]:
    def check(value: object) -> str | None:
        if key.check is not None:
            previous = key.check(value)
            if previous is not None:
                return previous
        if isinstance(value, Decimal) and value >= 1:
            return "rollback share must be strictly below one"
        return None

    return replace(key, check=check)


def build_rollback_policy_keys(
    *, decimal_key: DecimalKeyFactory, int_key: IntKeyFactory
) -> RollbackPolicyKeys:
    """Compose the approved definitions with the caller's original public factories."""
    zero, one = Decimal(0), Decimal(1)
    return RollbackPolicyKeys(
        cost_ratio=decimal_key(
            "learn.rb.cost_ratio",
            default=Decimal("1.5"),
            source=SOURCE_PLAN,
            gt=zero,
            cls=KeyClass.H,
        ),
        cost_min_fills=int_key(
            "learn.rb.cost_min_fills",
            default=30,
            source=SOURCE_PLAN,
            ge=1,
            le=INT64_MAX,
            cls=KeyClass.H,
        ),
        slip_cap_share_max=_open_share(
            decimal_key(
                "learn.rb.slip_cap_share_max",
                default=Decimal("0.20"),
                source=SOURCE_PLAN,
                gt=zero,
                le=one,
                cls=KeyClass.H,
            )
        ),
        brier_min_n_eff=decimal_key(
            "learn.rb.brier_min_n_eff",
            default=Decimal(50),
            source=SOURCE_PLAN,
            gt=zero,
            cls=KeyClass.H,
        ),
        ece_max=_open_share(
            decimal_key(
                "learn.rb.ece_max",
                default=Decimal("0.10"),
                source=SOURCE_PLAN,
                gt=zero,
                le=one,
                cls=KeyClass.H,
            )
        ),
        freq_throttle=decimal_key(
            FREQ_THROTTLE_KEY, default=Decimal(2), source=SOURCE_PLAN, ge=one, cls=KeyClass.H
        ),
        freq_rollback=decimal_key(
            FREQ_ROLLBACK_KEY, default=Decimal(3), source=SOURCE_PLAN, gt=one, cls=KeyClass.H
        ),
        flagged_share_max=_open_share(
            decimal_key(
                "learn.rb.flagged_share_max",
                default=Decimal("0.30"),
                source=SOURCE_PLAN,
                gt=zero,
                le=one,
                cls=KeyClass.H,
            )
        ),
    )


def rollback_frequency_issues(values: Mapping[str, object]) -> list[ConfigIssue]:
    """Cross-key rule over individually validated values, like the original loader.

    Partial registries skip an unrelated rule. A projection still uses required
    Settings.get for every key and the original RollbackPolicy constructor.
    """
    throttle, rollback = values.get(FREQ_THROTTLE_KEY), values.get(FREQ_ROLLBACK_KEY)
    if (
        isinstance(throttle, Decimal)
        and isinstance(rollback, Decimal)
        and not 1 <= throttle < rollback
    ):
        return [
            ConfigIssue(
                IssueKind.CONTRADICTION,
                FREQ_ROLLBACK_KEY,
                "rollback frequencies require 1 <= throttle < rollback",
            )
        ]
    return []
