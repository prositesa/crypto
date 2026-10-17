"""Cross-key rules: combinations of valid values that cannot hold together.

Owner document: DEPLOYMENT_DESKTOP.md section 6 (``runtime.harness.*``: empty at L1, set at L2/L3),
    SECURITY.md section 5 (isolation levels), GLOSSARY.md 2.7 and UD-03 (optional session filter).
Filled in: Phase 1 (AR-P-01, Step 1b). Later phases add the rules between keys they introduce.

Every rule is evaluated only when all the keys it reads are present, so a registry that lacks a
key (a test registry, or a later phase not yet merged) does not trip an unrelated rule.
"""

from collections.abc import Mapping

from trader.config import keys
from trader.config.errors import ConfigIssue, IssueKind
from trader.config.vocab import IsolationLevel


def check_consistency(values: Mapping[str, object]) -> list[ConfigIssue]:
    """Return one issue per violated cross-key rule; an empty list means consistent."""
    issues: list[ConfigIssue] = []
    issues += _isolation_vs_harness(values)
    issues += _session_filter(values)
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
