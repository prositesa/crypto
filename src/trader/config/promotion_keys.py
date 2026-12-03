"""One lowercase HUMAN promotion catalog and an explicit historical-name projection.

The original key factories own JSON/type parsing. This leaf defines no namespace,
config row, policy publisher, money calculation or admission authority. Missing
values stay missing, including the undecided single relative strategy cap. A caller
must bind that coefficient to the actual P4 account rung through its original owner.
Old records and pins are never renamed or rewritten.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, Literal, Protocol, cast

from trader.config.registry import AnyKey, Key, ValueCheck, unset, with_default
from trader.config.vocab import KeyClass
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_rollback import DAY_NS, HOUR_NS
from trader_domain.promo_criteria import TEMPLATE_PLAN59, Gate, required_keys
from trader_domain.promo_pin import (
    MEMBER_REQUIRED,
    NOT_REQUIRED,
    REGISTER,
    LoosenWhen,
    PolicyValue,
    RegisterRow,
)
from trader_domain.promo_stage import ProbationPolicy

if TYPE_CHECKING:
    from collections.abc import Mapping


class DecimalKeyFactory(Protocol):
    def __call__(
        self,
        name: str,
        *,
        default: Decimal,
        source: str,
        ge: Decimal | None = None,
        gt: Decimal | None = None,
        le: Decimal | None = None,
        cls: KeyClass = KeyClass.H,
    ) -> Key[Decimal]: ...


class IntKeyFactory(Protocol):
    def __call__(
        self,
        name: str,
        *,
        default: int,
        source: str,
        ge: int = 1,
        le: int = ...,
        cls: KeyClass = KeyClass.H,
    ) -> Key[int]: ...


class BoolKeyFactory(Protocol):
    def __call__(
        self,
        name: str,
        *,
        default: bool,
        source: str,
        check: ValueCheck | None = None,
    ) -> Key[bool]: ...


_LR: Final = "LEARNING_RESEARCH LR8.3/25/32/44; learning PLAN5.9/LE13; documented seed, calibrate"
_BT21: Final = "P12 PLAN BT21 keys; P13 paper_gate.PaperGateThresholds cba435951c; calibrate"
_LIVE: Final = "learning PLAN5.9/Q5/LE13; closing SIMPLIFY-LEARNING-20261126; one LIVE probation"
_MAJOR_DURATION_SOURCE: Final = (
    "learning PLAN5.9/LE13, SIMPLIFY-LEARNING-20261126 LE13-DEMOTE; "
    "LEARNING_RESEARCH8.5; approved HUMAN seed"
)
_MAJOR_DURATION_SEEDS: Final = MappingProxyType(
    {
        "promo.demote.exec_incidents.window_days": Decimal(30),
        "promo.demote.aal.max_hours": Decimal(72),
        "promo.demote.dq.max_hours": Decimal(12),
    }
)
_MAJOR_DURATION_LIMITS: Final = MappingProxyType(
    {
        "promo.demote.exec_incidents.window_days": Decimal(INT64_MAX // DAY_NS),
        "promo.demote.aal.max_hours": Decimal(INT64_MAX // HOUR_NS),
        "promo.demote.dq.max_hours": Decimal(INT64_MAX // HOUR_NS),
    }
)
RELATIVE_LIVE_CAP: Final = "promo.alloc.live.cap_fraction"
MIN_N_FLOOR: Final = "inv.evidence.min_n_floor"
PROBATION_TRADES: Final = "promo.probation.min_trades"
PROBATION_DAYS: Final = "promo.probation.min_days"
ACTIVE_GATES: Final = (
    Gate.LAB_TO_PAPER,
    Gate.OBSERVE_TO_PAPER,
    Gate.PAPER_TO_SHADOW,
    Gate.SHADOW_TO_CONTROLLED_LIVE,
)
_NATIVE_REQUIRED: Final = tuple(
    sorted({key for gate in ACTIVE_GATES for key in required_keys(gate)})
)
_CONTROL_SEEDS: Final = MappingProxyType(
    {
        "promo.eval_interval_s": Decimal(86400),
        "promo.handover.champion_share": Decimal("0.5"),
        "promo.gate.vs_champion.noworse_metrics": Decimal("0.10"),
        "promo.gate.vs_champion.min_improvement": Decimal(0),
        "promo.tail_q": Decimal("0.05"),
        **_MAJOR_DURATION_SEEDS,
    }
)
_MEMBERS: Final = (
    "drawdown",
    "tail_cvar",
    "fee_slippage_drag",
    "stability",
    "regime_robustness",
)
_MEMBER_NAMES: Final = tuple(f"promo.gate.vs_champion.noworse_metrics.{name}" for name in _MEMBERS)
_NATIVE_NAMES: Final = tuple(
    sorted(set(_NATIVE_REQUIRED) | set(_CONTROL_SEEDS) | set(_MEMBER_NAMES))
)
# This is a closed declaration, not normalization of arbitrary input or stored records.
LEGACY_NAMES: Final = MappingProxyType({native.lower(): native for native in _NATIVE_NAMES})
_PAPER_INT_SEEDS: Final = MappingProxyType(
    {
        "promo.paper.min_trades": 100,
        "promo.paper.min_days": 14,
        "promo.paper.min_regimes": 2,
    }
)
_PAPER_DECIMAL_SEEDS: Final = MappingProxyType(
    {
        "promo.paper.min_n_eff": Decimal(80),
        "promo.paper.eprocess_alpha": Decimal("0.05"),
        "promo.paper.slip_ratio_max": Decimal("1.5"),
        "promo.paper.backtest_consistency_z": Decimal("-2.33"),
    }
)
_EXTRA_NAMES: Final = (
    "promo.max_concurrent_challengers",
    "promo.require_user_approval",
    PROBATION_TRADES,
    PROBATION_DAYS,
    RELATIVE_LIVE_CAP,
    "promo.paper.elond",
    MIN_N_FLOOR,
)
CATALOG_NAMES: Final = tuple(
    sorted(
        set(LEGACY_NAMES) | set(_PAPER_INT_SEEDS) | set(_PAPER_DECIMAL_SEEDS) | set(_EXTRA_NAMES)
    )
)
POLICY_DIRECTIONS: Final = MappingProxyType(
    {
        **{canonical: REGISTER[native] for canonical, native in LEGACY_NAMES.items()},
        "promo.max_concurrent_challengers": REGISTER["promo.max_concurrent_challengers"],
        "promo.require_user_approval": REGISTER["promo.require_user_approval"],
        PROBATION_TRADES: RegisterRow(LoosenWhen.FALLS),
        PROBATION_DAYS: RegisterRow(LoosenWhen.FALLS),
        RELATIVE_LIVE_CAP: RegisterRow(LoosenWhen.RISES),
        **{name: RegisterRow(LoosenWhen.FALLS) for name in _PAPER_INT_SEEDS},
        "promo.paper.min_n_eff": RegisterRow(LoosenWhen.FALLS),
        "promo.paper.eprocess_alpha": RegisterRow(LoosenWhen.RISES),
        "promo.paper.slip_ratio_max": RegisterRow(LoosenWhen.RISES),
        "promo.paper.backtest_consistency_z": RegisterRow(LoosenWhen.FALLS),
        "promo.paper.elond": RegisterRow(LoosenWhen.ORDERED, order=(True, False)),
    }
)
_FRACTIONS: Final = frozenset(
    {
        "max_drawdown_fraction",
        "wf_positive_window_fraction",
        "mc_drawdown_pctl_fraction",
        "baseline_p",
        "dsr_min",
        "pbo_max",
    }
)
_COUNTS: Final = frozenset(
    {
        "min_trades",
        "min_days",
        "min_distinct_regimes",
        "max_unresolved_incidents",
        "leakage_flags",
    }
)
_MANDATORY: Final = frozenset({"min_trades", "min_days", "min_distinct_regimes"})


def _whole(value: object) -> str | None:
    if type(value) is str and value == NOT_REQUIRED:
        return None
    if (
        type(value) is not Decimal
        or not value.is_finite()
        or value < 0
        or value != value.to_integral_value()
    ):
        return "expected a whole nonnegative Decimal"
    return None


def _open_unit(value: object) -> str | None:
    if type(value) is not Decimal or not Decimal(0) < value < Decimal(1):
        return "expected a Decimal strictly between zero and one"
    return None


def _number_key(factory: DecimalKeyFactory, native: str, seed: Decimal | str) -> AnyKey:
    suffix = native.rsplit(".", 1)[-1]
    whole = (
        suffix in _COUNTS
        or native
        in {
            "promo.persistence_windows",
            "promo.eval_interval_s",
            "promo.cooldown_s.after_demotion",
            *_MAJOR_DURATION_SEEDS,
        }
        or native.startswith("promo.min_dwell_s.")
    )
    nonnegative = (
        whole
        or suffix in _FRACTIONS
        or suffix == "max_slippage_model_error"
        or native == "promo.gate.vs_champion.noworse_metrics"
    )
    key = factory(
        native.lower(),
        default=seed if type(seed) is Decimal else Decimal(0),
        source=_MAJOR_DURATION_SOURCE if native in _MAJOR_DURATION_SEEDS else _LR,
        ge=Decimal(1)
        if native == "promo.persistence_windows"
        else Decimal(0)
        if nonnegative
        else None,
        gt=Decimal(0)
        if native
        in {
            "promo.ci_level",
            "promo.tail_q",
            "promo.handover.champion_share",
            "promo.demote.exec_incidents.window_days",
        }
        else None,
        le=Decimal(1)
        if suffix in _FRACTIONS or native == "promo.handover.champion_share"
        else _MAJOR_DURATION_LIMITS.get(native),
    )
    waiver = (
        native.startswith("promo.gate.")
        and ".vs_champion." not in native
        and suffix not in _MANDATORY
    )
    annotation = (
        (cast("Any", key.annotation) | Literal["NOT_REQUIRED"]) if waiver else key.annotation
    )
    return Key(
        name=key.name,
        cls=key.cls,
        annotation=annotation,
        type_name=key.type_name,
        default=with_default(seed),
        source=key.source,
        check=_whole
        if whole
        else _open_unit
        if native in {"promo.ci_level", "promo.tail_q"}
        else None,
    )


def build_promotion_keys(
    *,
    decimal_key: DecimalKeyFactory,
    int_key: IntKeyFactory,
    bool_key: BoolKeyFactory,
) -> tuple[AnyKey, ...]:
    """Use original factories after their declaration; no import cycle or second number codec."""
    keys: list[AnyKey] = []
    for canonical, native in LEGACY_NAMES.items():
        if native in _MEMBER_NAMES:
            keys.append(
                Key(
                    canonical,
                    KeyClass.H,
                    Literal["REQUIRED"],
                    "str",
                    with_default(MEMBER_REQUIRED),
                    _LR,
                )
            )
        else:
            seed = _CONTROL_SEEDS[native] if native in _CONTROL_SEEDS else TEMPLATE_PLAN59[native]
            keys.append(_number_key(decimal_key, native, seed))
    keys.extend(
        (
            int_key(
                "promo.max_concurrent_challengers",
                default=3,
                source="learning PLAN5.9/section7 (supersedes LR8.3 seed2)",
            ),
            bool_key(
                "promo.require_user_approval", default=False, source="learning PLANsection7/LE13"
            ),
            int_key(PROBATION_TRADES, default=100, source=_LIVE),
            int_key(PROBATION_DAYS, default=14, source=_LIVE),
            replace(
                decimal_key(
                    RELATIVE_LIVE_CAP,
                    default=Decimal(1),
                    gt=Decimal(0),
                    le=Decimal(1),
                    source=(
                        "LIVE-CAPITAL-LADDER-AUTO-20261126: relative policy coefficient only; "
                        "numeric seed undecided"
                    ),
                ),
                default=unset(),
            ),
            int_key(
                MIN_N_FLOOR,
                default=30,
                source="LEARNING_RESEARCH LR16/section14: independent observations; code-only",
                cls=KeyClass.C,
            ),
            bool_key("promo.paper.elond", default=True, source=_BT21),
        )
    )
    keys.extend(
        int_key(name, default=seed, ge=0, source=_BT21) for name, seed in _PAPER_INT_SEEDS.items()
    )
    for name, seed in _PAPER_DECIMAL_SEEDS.items():
        key = decimal_key(
            name,
            default=seed,
            source=_BT21,
            ge=Decimal(0) if name.endswith("min_n_eff") else None,
            gt=Decimal(0) if name.endswith(("eprocess_alpha", "slip_ratio_max")) else None,
        )
        keys.append(replace(key, check=_open_unit) if name.endswith("eprocess_alpha") else key)
    return tuple(sorted(keys, key=lambda key: key.name))


class PromotionPolicyIncompleteError(ValueError):
    def __init__(self, missing_keys: tuple[str, ...]) -> None:
        super().__init__("SYS.POLICY_INCOMPLETE")
        self.missing_keys = missing_keys


@dataclass(frozen=True, slots=True)
class PromotionPolicyProjection:
    """Policy DATA only. relative_live_cap never means an absolute account capital share."""

    values: Mapping[str, PolicyValue]
    min_n_floor: int | None
    probation: ProbationPolicy | None
    relative_live_cap: Decimal | None
    missing_keys: tuple[str, ...]

    def legacy_values(self, *, actual_live_cap: Decimal) -> Mapping[str, PolicyValue]:
        """Bind the original owner's already-calculated cap; perform no account/rung arithmetic.

        The caller must validate its original P4 source, policy coefficient and current
        rung. Both historical fields receive this single real bound, never two authorities.
        """
        if self.missing_keys:
            raise PromotionPolicyIncompleteError(self.missing_keys)
        if (
            type(actual_live_cap) is not Decimal
            or not actual_live_cap.is_finite()
            or not 0 < actual_live_cap <= 1
        ):
            raise ValueError("PROMOTION_ORIGINAL_ALLOCATION_BOUND_REQUIRED")
        return MappingProxyType(
            {
                **self.values,
                "promo.alloc.CONTROLLED_LIVE.cap_fraction": actual_live_cap,
                "promo.alloc.FULL_LIVE.cap_fraction": actual_live_cap,
            }
        )


def project_promotion_policy(values: Mapping[str, object]) -> PromotionPolicyProjection:
    """Project validated Settings values, without seeds, input case folding or missing fallback."""
    missing = {name for name in CATALOG_NAMES if name not in values}
    native: dict[str, PolicyValue] = {}
    for canonical, historical in LEGACY_NAMES.items():
        value = values.get(canonical)
        if type(value) in (Decimal, int, bool, str):
            native[historical] = cast("PolicyValue", value)
        else:
            missing.add(canonical)
    for name in (
        *_PAPER_INT_SEEDS,
        *_PAPER_DECIMAL_SEEDS,
        "promo.paper.elond",
        "promo.max_concurrent_challengers",
        "promo.require_user_approval",
        PROBATION_TRADES,
        PROBATION_DAYS,
    ):
        value = values.get(name)
        if type(value) in (Decimal, int, bool, str):
            native[name] = cast("PolicyValue", value)
        else:
            missing.add(name)
    floor, trades, days, cap = (
        values.get(name)
        for name in (MIN_N_FLOOR, PROBATION_TRADES, PROBATION_DAYS, RELATIVE_LIVE_CAP)
    )
    if type(floor) is not int or floor < 1:
        missing.add(MIN_N_FLOOR)
    probation = None
    if type(trades) is int and trades >= 1 and type(days) is int and days >= 1:
        probation = ProbationPolicy(trades, days)
        # Historical consumers get the SAME probation duration, not a second 21-day wait.
        native["promo.min_dwell_s.CONTROLLED_LIVE"] = Decimal(days * 86400)
    else:
        missing.update((PROBATION_TRADES, PROBATION_DAYS))
    if type(cap) is not Decimal or not cap.is_finite() or not 0 < cap <= 1:
        missing.add(RELATIVE_LIVE_CAP)
        cap = None
    return PromotionPolicyProjection(
        MappingProxyType(native),
        floor if type(floor) is int else None,
        probation,
        cap,
        tuple(sorted(missing)),
    )
