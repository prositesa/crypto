"""Configuration schema and fail-closed loader (Step 1b).

Owner document: DEPLOYMENT_DESKTOP.md section 6 (DP-05, M§81) and GLOSSARY.md 2.14 (D-30, key
    classes, AI reach). ARCHITECTURE.md AR-R-02 records that ``Config`` lives in this package and
    not under ``sys/``: the schema and the loader have a package of their own.
Filled in: Phase 1 (AR-P-01, Step 1b); keys owned by other documents are added by the phase that
    owns them, in ``keys.py``.

What exists: the class-tagged key registry with AI reach (``registry``, ``keys``); the strict,
collect-all, fail-closed loader (``settings``); ``bootstrap.toml`` (``bootstrap``); the ``config``
row model (``rows``); the start posture and the code constants (``posture``); the phase exit checks
and the software live lock predicate (``phase_gate``; gate results are never configuration); the
table of documented keys that no phase has registered yet (``deferred``); the defaults export
(``export``).

What does not exist yet: reading rows from ``core.db`` and the audit-before-effect rule (Phase 5),
the AdminApi write path and the step-up confirmations (Phase 5, 17), and the keys of every other
phase. There is no YAML anywhere (DP-05).
"""

from trader.config.bootstrap import BootstrapConfig, load_bootstrap, parse_bootstrap
from trader.config.errors import ConfigError, ConfigIssue, IssueKind
from trader.config.keys import default_registry
from trader.config.registry import Key, Registry
from trader.config.rows import ActorRef, ConfigRow, parse_row
from trader.config.settings import Settings, build_settings, load_settings

__all__ = (
    "ActorRef",
    "BootstrapConfig",
    "ConfigError",
    "ConfigIssue",
    "ConfigRow",
    "IssueKind",
    "Key",
    "Registry",
    "Settings",
    "build_settings",
    "default_registry",
    "load_bootstrap",
    "load_settings",
    "parse_bootstrap",
    "parse_row",
)
