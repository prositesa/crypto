"""P5 E12 protection keys: class H, AI reach NEVER, one definition, the plan's defaults.

protect.working_type and protect.price_protect are frozen mirrors of the safe-box pin (si-design
E12): no row can change them. deadman.* stays deferred and inert (BX-DC-15). The desk's key table
(ProtectionKeys) is built from these settings, never from a second copy of the defaults.
"""

import json
from decimal import Decimal
from typing import Final

import pytest

from tests.unit.config.support import HUMAN, row, valid_bootstrap
from trader.config import ConfigError, IssueKind, build_settings, default_registry
from trader.config.deferred import DEFERRED_KEYS
from trader.config.keys import (
    PHASE_5_PROTECTION_KEYS,
    PROTECT_REPLACE_MAX_GAP_MS,
    PROTECT_VERIFY_DEADLINE_MS,
)
from trader.config.vocab import AiReach, KeyClass
from trader.execution.protection import (
    LoosenPolicy,
    ProtectionError,
    ProtectionKeys,
    TakeProfitKind,
)

DEFAULTS: Final[dict[str, object]] = {
    "protect.verify_deadline_ms": 10000,
    "protect.working_type": "MARK_PRICE",
    "protect.price_protect": False,
    "protect.trigger_stall_ms": 3000,
    "protect.backstop.enabled": True,
    "protect.backstop.breach_hold_s": 5,
    "protect.replace.max_gap_ms": 2000,
    "exec.stop.loosen_policy": "REFUSE",
    "exec.tp.kind": "REDUCE_ONLY_LIMIT",
    "exec.close.method_default": "MARKET",
    "exec.close.limit_ttl_s": 30,
    "protect.liq.reduce_fraction": Decimal("0.5"),
    "recon.poll_s.coinm_algo": 10,
}


@pytest.mark.parametrize("name", sorted(DEFAULTS))
def test_protection_keys_are_registered_once_class_h_never_and_not_deferred(name: str) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    assert {row.name for row in PHASE_5_PROTECTION_KEYS} == set(DEFAULTS)
    assert [row.name for row in registry.keys].count(name) == 1
    assert name not in {row.name for row in DEFERRED_KEYS}
    assert key.default.value == DEFAULTS[name]
    assert type(key.default.value) is type(DEFAULTS[name])
    assert key.cls is KeyClass.H
    rule = registry.rule_for(name)
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    with pytest.raises(ConfigError) as read:
        registry.check_ai_read(name)
    assert read.value.kinds == {IssueKind.CLASS_VIOLATION}


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("protect.working_type", "CONTRACT_PRICE"),
        ("protect.price_protect", True),
        ("protect.verify_deadline_ms", 0),
        ("protect.verify_deadline_ms", "5000"),
        ("protect.liq.reduce_fraction", "0"),
        ("protect.liq.reduce_fraction", "1.5"),
        ("exec.stop.loosen_policy", "LOOSEN"),
        ("exec.tp.kind", "MARKET"),
        ("exec.close.method_default", "STOP"),
    ],
)
def test_frozen_mirrors_and_bounds_refuse_every_other_value(name: str, value: object) -> None:
    key = default_registry().resolve(name)
    with pytest.raises(ConfigError):
        build_settings(valid_bootstrap(), [row(key, json.dumps(value), actor=HUMAN)])


def test_desk_keys_are_built_from_the_settings_snapshot() -> None:
    settings = build_settings(
        valid_bootstrap(),
        [
            row(PROTECT_VERIFY_DEADLINE_MS, "4000", actor=HUMAN),
            row(default_registry().resolve("exec.settle_window_ms"), "4000", actor=HUMAN),
            row(PROTECT_REPLACE_MAX_GAP_MS, "1500", actor=HUMAN),
        ],
    )
    keys = ProtectionKeys.from_settings(settings, settle_window_ms=4000, handoff_ms=1000)
    assert keys.verify_deadline_ms == 4000
    assert keys.replace_max_gap_ms == 1500
    assert keys.trigger_stall_ms == 3000
    assert keys.loosen_policy is LoosenPolicy.REFUSE
    assert keys.tp_kind is TakeProfitKind.REDUCE_ONLY_LIMIT
    assert keys.liq_reduce_fraction == Decimal("0.5")
    assert keys.coinm_algo_poll_s == 10
    defaults = ProtectionKeys.from_settings(
        build_settings(valid_bootstrap(), []), settle_window_ms=5000, handoff_ms=1000
    )
    assert defaults.verify_deadline_ms == 10000
    with pytest.raises(ProtectionError):
        ProtectionKeys.from_settings(
            build_settings(valid_bootstrap(), []), settle_window_ms=5000, handoff_ms=0
        )
