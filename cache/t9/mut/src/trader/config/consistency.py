"""Cross-key rules: combinations of valid values that cannot hold together.

Owner document: DEPLOYMENT_DESKTOP.md section 6 (``runtime.harness.*``: empty at L1, set at L2/L3),
    SECURITY.md section 5 (isolation levels), GLOSSARY.md 2.7 and UD-03 (optional session filter),
    MARKET_INTELLIGENCE.md section 11 (the ``data.*`` thresholds of the data-quality model).
Filled in: Phase 1 (AR-P-01, Step 1b); Phase 3 (AR-P-03, task T9) added the rules between the
    ``data.*`` keys. Later phases add the rules between keys they introduce.

Every rule is evaluated only when all the keys it reads are present, so a registry that lacks a
key (a test registry, or a later phase not yet merged) does not trip an unrelated rule.
"""

from collections.abc import Mapping
from typing import Final

from trader.config import keys
from trader.config.errors import ConfigIssue, IssueKind
from trader.config.vocab import IsolationLevel
from trader_domain.market_quality import (
    MARK_AGE_MIN_FOR_3S_PUSH_MS,
    POLICY_KEYS,
    SLOW_PUSH_MIN_SILENCE_MS,
    policy_contradictions,
)

# The key of the mark price push speed arrives with the stream settings (Phase 3, task T11). Its
# name is spelled here until then so that the rule below is already in force the day the key
# exists; a registry without the key does not trip it.
MARKPRICE_SPEED_KEY: Final = "stream.markprice_speed_s"
SLOW_PUSH_SPEED: Final = "3"


def check_consistency(values: Mapping[str, object]) -> list[ConfigIssue]:
    """Return one issue per violated cross-key rule; an empty list means consistent."""
    issues: list[ConfigIssue] = []
    issues += _isolation_vs_harness(values)
    issues += _session_filter(values)
    issues += _market_data_thresholds(values)
    issues += _slow_mark_push(values)
    return issues


def _isolation_vs_harness(values: Mapping[str, object]) -> list[ConfigIssue]:
    level = values.get(keys.SEC_ISOLATION_LEVEL.name)
    identity = values.get(keys.RUNTIME_HARNESS_IDENTITY.name)
    root = values.get(keys.RUNTIME_HARNESS_ROOT.name)
    if level is None or identity is None or root is None:
        return []
    name = keys.SEC_ISOLATION_LEVEL.name
    if level == IsolationLevel.L1:
        if identity != "" or root != "":
            return [
                ConfigIssue(
                    IssueKind.CONTRADICTION,
                    name,
                    "L1 runs the harness as the same Windows account: runtime.harness.identity "
                    "and runtime.harness.root must stay empty (DP section 6)",
                )
            ]
        return []
    if identity == "" or root == "":
        return [
            ConfigIssue(
                IssueKind.CONTRADICTION,
                name,
                "L2 and L3 need runtime.harness.identity and runtime.harness.root (DP section 6)",
            )
        ]
    return []


def _session_filter(values: Mapping[str, object]) -> list[ConfigIssue]:
    enabled = values.get(keys.TRIGGER_SESSION_FILTER_ENABLED.name)
    windows = values.get(keys.TRIGGER_SESSION_FILTER_WINDOWS.name)
    if enabled is True and windows == ():
        return [
            ConfigIssue(
                IssueKind.CONTRADICTION,
                keys.TRIGGER_SESSION_FILTER_ENABLED.name,
                "the session filter is on but no window is configured (UD-03: OFF by default)",
            )
        ]
    return []


def _market_data_thresholds(values: Mapping[str, object]) -> list[ConfigIssue]:
    """The orderings between the ``data.*`` thresholds (one definition, in ``market_quality``)."""
    numbers = {
        POLICY_KEYS[name]: value
        for name, value in values.items()
        if name in POLICY_KEYS and isinstance(value, int | float) and not isinstance(value, bool)
    }
    return [
        ConfigIssue(IssueKind.CONTRADICTION, found.key, found.message)
        for found in policy_contradictions(numbers)
    ]


def _slow_mark_push(values: Mapping[str, object]) -> list[ConfigIssue]:
    """A 3 s mark price push needs a mark age of 7000 and a connection silence limit of 3500.

    ``data.max_age_ms.mark`` is documented as 7000 for the 3 s push (MI-Q01, decision D9; the
    default 4000 is for the 1 s push). The canary of the COIN-M mark connection pushes every 3 s at
    that speed (LIVE: maximum gap 3.29 s), so ``data.conn_silence_ms`` below 3500 would read the
    link as dead all the time (wire finding W1 of the chunk A review). Each rule is evaluated only
    when its keys exist: until the stream settings register the speed key nothing fires.
    """
    speed = values.get(MARKPRICE_SPEED_KEY)
    if speed is None or str(getattr(speed, "value", speed)) != SLOW_PUSH_SPEED:
        return []
    issues: list[ConfigIssue] = []
    age = values.get(keys.DATA_MAX_AGE_MARK_MS.name)
    if isinstance(age, int) and age < MARK_AGE_MIN_FOR_3S_PUSH_MS:
        issues.append(
            ConfigIssue(
                IssueKind.CONTRADICTION,
                keys.DATA_MAX_AGE_MARK_MS.name,
                "a mark price push every 3 s needs data.max_age_ms.mark of at least "
                f"{MARK_AGE_MIN_FOR_3S_PUSH_MS} (MI-Q01); the default 4000 is for the 1 s push",
            )
        )
    silence = values.get(keys.DATA_CONN_SILENCE_MS.name)
    if isinstance(silence, int) and silence < SLOW_PUSH_MIN_SILENCE_MS:
        issues.append(
            ConfigIssue(
                IssueKind.CONTRADICTION,
                keys.DATA_CONN_SILENCE_MS.name,
                "a mark price push every 3 s needs data.conn_silence_ms of at least "
                f"{SLOW_PUSH_MIN_SILENCE_MS}: its canary is silent up to 3.3 s between frames",
            )
        )
    return issues
