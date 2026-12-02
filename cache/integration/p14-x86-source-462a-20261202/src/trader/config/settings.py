"""The loader: bootstrap plus ``config`` rows plus defaults become one immutable ``Settings``.

Owner document: DEPLOYMENT_DESKTOP.md section 6 (Database: key, class, type, validated JSON value,
    version, ``ts_utc_ns``, actor, rationale and evidence; "unknown keys rejected; an AI write to
    H or C gives ``SYS.CLASS_VIOLATION``"), GLOSSARY.md 2.14, AR-DB-01 and SC-D09.
Filled in: Phase 1 (AR-P-01, Step 1b). Phase 5 (``Sys``/``Config``) wires it to ``core.db``, to
    the audit-before-effect rule (INV-20) and to ``AuthorityState``; none of that exists yet. The
    Linux port (task L5, 2026-10-15) added the rule that no bootstrap directory lies in
    ``runtime.harness.root``, the directory the AI tools can write. Phase 4 (AR-P-04, task R1)
    added the rule that a ``risk.limits.*`` row is written by a HUMAN actor only, and the early
    brain (brain plan task B0, 2026-10-15) the same rule for ``promo.*``; since the merge of the two
    (2026-10-16) ONE mechanism carries both: the ``human_rows_only`` flag of the namespace row
    (``trader.config.registry.NAMESPACE_RULES``). Kraken task KR1 gave ``build_settings`` and
    ``load_settings`` the safe box's ceilings (``ceilings``, ``basis_ceiling``): given, the values
    must lie within them (``trader.config.consistency.ceiling_issues``).

Fail closed: every problem found is collected and raised together as one ``ConfigError``; the
function returns settings only if there is none. Environment variables and files other than the
bootstrap file are never consulted, so nothing outside the rows can select a value.
"""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import cast

from trader.config.bootstrap import BootstrapConfig, directories_within, load_bootstrap
from trader.config.consistency import ceiling_issues, check_consistency
from trader.config.errors import ConfigError, ConfigIssue, IssueKind, single_issue
from trader.config.keys import RUNTIME_HARNESS_ROOT, default_registry
from trader.config.posture import CODE_CONSTANTS, START_POSTURE, CodeConstants, Posture
from trader.config.registry import AnyKey, DefaultKind, Key, NamespaceRule, Registry
from trader.config.rows import ConfigRow
from trader.config.vocab import ActorKind, KeyClass
from trader_domain.guard_wire import CeilingView

DEFAULT_VERSION = 0
"""Version reported for a value that comes from the registry default (no row exists)."""
HARNESS_ROOT_KEY = RUNTIME_HARNESS_ROOT.name
"""The directory the AI tools can write; no bootstrap directory may lie in it (a registry without
the key, a test registry, skips the rule, as the cross-key rules do)."""


@dataclass(frozen=True, slots=True)
class Settings:
    """An immutable snapshot of the whole configuration."""

    bootstrap: BootstrapConfig
    values: Mapping[str, object]
    versions: Mapping[str, int]

    def get[T](self, key: Key[T]) -> T:
        """The validated value of ``key``.

        Raises:
            ConfigError: the key has no value (an OPTIONAL_UNSET key nobody set); use
                ``get_optional`` for those.
        """
        if key.name not in self.values:
            raise single_issue(IssueKind.MISSING_REQUIRED, key.name, "the key is unset")
        return cast("T", self.values[key.name])

    def get_optional[T](self, key: Key[T]) -> T | None:
        """The value of ``key``, or ``None`` when it is legally unset."""
        if key.name not in self.values:
            return None
        return cast("T", self.values[key.name])

    @property
    def code_constants(self) -> CodeConstants:
        """The class C values: first-run stage OBSERVE, no withdrawals, no second factor, ..."""
        return CODE_CONSTANTS

    @property
    def start_posture(self) -> Posture:
        """What every start is: ``live_authorized`` false and ceiling SHADOW (D-14, D-15).

        Not a stored value and not configurable: no row or file can change it.
        """
        return START_POSTURE

    def version_of(self, key: AnyKey) -> int:
        """The version of the row in force, or ``DEFAULT_VERSION`` for a default."""
        return self.versions.get(key.name, DEFAULT_VERSION)


# --- row policy ------------------------------------------------------------------------------
def _check_row(key: AnyKey, rule: NamespaceRule | None, row: ConfigRow) -> list[ConfigIssue]:
    """Class tag, type label and actor rules of one row (GL 2.14, SECURITY.md 6.1)."""
    at = f"v{row.version}: "
    issues: list[ConfigIssue] = []
    if row.key_class is not key.cls:
        issues.append(
            ConfigIssue(
                IssueKind.CLASS_MISMATCH, key.name, at + "row class differs from the registry class"
            )
        )
    if row.type_name != key.type_name:
        issues.append(
            ConfigIssue(
                IssueKind.MALFORMED_ROW, key.name, at + "type column differs from the registry type"
            )
        )
    if key.cls is KeyClass.A:
        issues += _check_class_a_row(key.name, at, rule, row)
    elif key.cls is KeyClass.S:
        issues += _check_class_s_row(key.name, at, row)
    elif key.cls is KeyClass.C and not key.restrictable:
        issues.append(
            ConfigIssue(
                IssueKind.CONSTANT_ROW,
                key.name,
                at + "class C is a code constant, changed only by a software release",
            )
        )
    elif row.actor.kind is ActorKind.AI:
        issues.append(
            ConfigIssue(
                IssueKind.CLASS_VIOLATION,
                key.name,
                at + "an AI write to a class H or C key is refused",
            )
        )
    elif rule is not None and rule.human_rows_only and row.actor.kind is not ActorKind.HUMAN:
        # The namespaces only the user sets (the flag of their GL 2.14 row): the hard limits
        # ``risk.limits.*`` (Phase 4 plan decision D-23) and the promotion criteria ``promo.*``
        # (brain plan B0). An AI row is refused above like for every class H key; a SYSTEM row,
        # which other class H keys accept, is refused here too.
        issues.append(
            ConfigIssue(
                IssueKind.CLASS_VIOLATION,
                key.name,
                at + "only the user sets this key; a row of another actor is refused",
            )
        )
    return issues


def _check_class_s_row(name: str, at: str, row: ConfigRow) -> list[ConfigIssue]:
    """Validate stored lineage; native Store publication authenticates the caller."""
    issues: list[ConfigIssue] = []
    if row.actor.kind is ActorKind.AI:
        issues.append(
            ConfigIssue(IssueKind.CLASS_VIOLATION, name, at + "an AI cannot write class S")
        )
    if not (row.rationale and row.rationale.strip()):
        issues.append(
            ConfigIssue(IssueKind.EVIDENCE_REQUIRED, name, at + "class S needs a rationale")
        )
    if row.actor.kind is ActorKind.SYSTEM and not any(
        ref.startswith(("prp_", "evs_", "chg_")) for ref in row.evidence_refs
    ):
        issues.append(
            ConfigIssue(
                IssueKind.EVIDENCE_REQUIRED,
                name,
                at + "a SYSTEM class S row needs proposal, evaluation or change evidence",
            )
        )
    return issues


def _check_class_a_row(
    name: str, at: str, rule: NamespaceRule | None, row: ConfigRow
) -> list[ConfigIssue]:
    issues: list[ConfigIssue] = []
    actor = row.actor
    if actor.kind is not ActorKind.AI:
        issues.append(
            ConfigIssue(
                IssueKind.ACTOR_NOT_ALLOWED,
                name,
                at + "class A is written only through its audited governance tool by an AI role",
            )
        )
    elif rule is None or actor.role not in rule.write_roles:
        issues.append(
            ConfigIssue(
                IssueKind.ACTOR_NOT_ALLOWED, name, at + "this AI role may not write the key"
            )
        )
    if not (row.rationale and row.rationale.strip()) or not row.evidence_refs:
        issues.append(
            ConfigIssue(
                IssueKind.EVIDENCE_REQUIRED,
                name,
                at + "class A needs a rationale and at least one evidence reference",
            )
        )
    return issues


def _current_value(
    registry: Registry, key: AnyKey, group: list[ConfigRow], issues: list[ConfigIssue]
) -> tuple[object, int] | None:
    """Validate the version sequence and the rows of one key; return the value in force."""
    ordered = sorted(group, key=lambda row: row.version)
    versions = [row.version for row in ordered]
    if len(set(versions)) != len(versions):
        issues.append(
            ConfigIssue(IssueKind.DUPLICATE_VERSION, key.name, "two rows share a version")
        )
        return None
    if versions != list(range(1, len(versions) + 1)):
        issues.append(
            ConfigIssue(
                IssueKind.VERSION_GAP,
                key.name,
                "versions must run 1..n without gaps (insert-only table)",
            )
        )
        return None
    rule = registry.rule_for(key.name)
    row_issues = [issue for row in ordered for issue in _check_row(key, rule, row)]
    issues.extend(row_issues)
    current = ordered[-1]
    try:
        value = registry.parse_value(key, current.value_json)
    except ConfigError as exc:
        issues.extend(exc.issues)
        return None
    if row_issues:
        return None
    return value, current.version


def _apply_defaults(
    registry: Registry,
    values: dict[str, object],
    versions: dict[str, int],
    issues: list[ConfigIssue],
    supplied: Collection[str],
) -> None:
    """Fill what no row supplies. A key that has rows is never defaulted: an invalid row is an
    error of its own, and falling back to the default would hide it."""
    for key in registry.keys:
        if key.name in values or key.name in supplied:
            continue
        if key.default.kind is DefaultKind.VALUE:
            values[key.name] = key.default.value
            versions[key.name] = DEFAULT_VERSION
        elif key.default.kind is DefaultKind.REQUIRED_NO_DEFAULT:
            issues.append(
                ConfigIssue(
                    IssueKind.MISSING_REQUIRED,
                    key.name,
                    "REQUIRED_NO_DEFAULT: the key must be supplied",
                )
            )


def build_settings(
    bootstrap: BootstrapConfig,
    rows: Iterable[ConfigRow] = (),
    *,
    registry: Registry | None = None,
    ceilings: CeilingView | None = None,
    basis_ceiling: Decimal | None = None,
) -> Settings:
    """Merge defaults and rows, validate everything, and return the settings or refuse.

    ``ceilings`` is the safe box's view of his ceilings and ``basis_ceiling`` its basis ceiling
    ``b`` (Kraken task KR1); given, a value above them is refused (``ceiling_issues``). Without
    them nothing is compared (the start-up check ``require_within_ceilings`` compares later).

    Raises:
        ConfigError: any problem; ``issues`` lists all of them.
    """
    reg = registry if registry is not None else default_registry()
    issues: list[ConfigIssue] = []
    groups: dict[str, list[ConfigRow]] = {}
    for row in rows:
        groups.setdefault(row.key, []).append(row)
    values: dict[str, object] = {}
    versions: dict[str, int] = {}
    for name in sorted(groups):
        try:
            key = reg.resolve(name)
        except ConfigError as exc:
            issues.extend(exc.issues)
            continue
        found = _current_value(reg, key, groups[name], issues)
        if found is not None:
            values[name], versions[name] = found
    _apply_defaults(reg, values, versions, issues, groups.keys())
    if not issues:
        issues.extend(check_consistency(values))
        issues.extend(ceiling_issues(values, ceilings, basis_ceiling=basis_ceiling))
        # The bootstrap directories against the AI tools' directory as configured (Linux port,
        # task L5): the bootstrap rule names /home/trader, the key may name another directory.
        issues.extend(directories_within(bootstrap, values.get(HARNESS_ROOT_KEY)))
    if issues:
        raise ConfigError(issues)
    return Settings(bootstrap, MappingProxyType(dict(values)), MappingProxyType(dict(versions)))


def load_settings(
    bootstrap_path: Path,
    rows: Iterable[ConfigRow] = (),
    *,
    registry: Registry | None = None,
    ceilings: CeilingView | None = None,
    basis_ceiling: Decimal | None = None,
) -> Settings:
    """Read ``bootstrap.toml`` and build the settings; any refusal means "do not start"."""
    return build_settings(
        load_bootstrap(bootstrap_path),
        rows,
        registry=registry,
        ceilings=ceilings,
        basis_ceiling=basis_ceiling,
    )
