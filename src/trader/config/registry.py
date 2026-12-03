"""The key registry: classes, AI reach, strict value types, defaults, and the AI access checks.

Owner document: GLOSSARY.md 2.14 (namespaces, key classes, AI reach), DEPLOYMENT_DESKTOP.md
    section 6 and DP-05 (``config`` rows, unknown keys rejected), ARCHITECTURE.md AR-P-01.
Filled in: Phase 1 (AR-P-01, Step 1b) for the mechanism and the Step 1b keys (``keys.py``); every
    later phase adds the keys it owns, through its own entry in ``keys.py``. Phase 4 (AR-P-04,
    task R1) made the ``risk.limits.*`` row class H with AI reach NEVER and no tool; the early brain
    (brain plan task B0) did the same for ``promo.*``. Both rows take HUMAN rows only
    (``NamespaceRule.human_rows_only``, the one mechanism for that rule since the merge of
    2026-10-16).

Design rules (all fail closed):

* A key is known only if it is registered. A namespace of GL 2.14 whose concrete keys no phase has
  added yet (for example ``promo.*``) therefore refuses every key.
* One key has one class and one AI reach, both fixed by its namespace row. A key whose class
  differs from its namespace row, or an AI-owned key that carries a seed value (GL 0.1 rule 4), is
  a defect of the registry itself and the registry refuses to be built.
* Values are validated in strict mode from their JSON text: ``"NO"`` is not a bool, ``1.0`` is not
  an int, ``"13:00"`` stays a string, an enum member must match exactly.
* Messages never contain the offending value (see ``errors.py``).
"""

import json
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final, Never

from pydantic import PydanticUndefinedAnnotation, PydanticUserError, TypeAdapter, ValidationError
from pydantic_core import SchemaError

from trader.config.errors import (
    ConfigError,
    ConfigIssue,
    IssueKind,
    single_issue,
)
from trader.config.secret_scan import TreeTooDeepError, tree_has_secret
from trader.config.vocab import AiReach, KeyClass

# --- limits --------------------------------------------------------------------------------
# A config row value is a short JSON document. 64 KiB is far above any registered value and
# stops a pathological row from being parsed (fail closed). No document id fixes it: accepted
# engineering bound EB-01 (docs/evidence/step-1b/config-deferred-keys-and-bounds.md).
MAX_VALUE_JSON_CHARS: Final = 65_536

KEY_NAME_RE: Final = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+$")

# Names that must never be configuration, whatever namespace they hide in:
#  * authority state is memory, never a persisted flag (GL D-15, SECURITY.md SC-D09, SC-X01);
#  * margin type, position mode and asset mode are exchange account setup, not AI- or
#    config-reachable (INV-14, GL 2.14 last paragraph);
#  * no code path exists for withdrawals or transfers (INV-15, M§56).
FORBIDDEN_NAME_RE: Final = re.compile(
    r"(?:^|\.)(?:live_authorized|live_authorization|ceiling|margin_type|position_mode|asset_mode)"
    r"(?:\.|$)|withdraw|transfer"
)

# There is no second factor anywhere (RD-Q-19, SECURITY.md SC-14.2: "the names stay reserved
# (append-only) and no code reads them"). A key under these names is refused, not ignored.
RESERVED_NAME_RE: Final = re.compile(
    r"^sec\.stepup\.|(?:^|\.)(?:totp|passkey|second_factor|mfa|two_factor)(?:\.|$)"
)

# What building a pydantic schema from a bad type expression can raise.
_SCHEMA_BUILD_ERRORS: Final = (
    PydanticUserError,
    PydanticUndefinedAnnotation,
    SchemaError,
    TypeError,
    ValueError,
)

ValueCheck = Callable[[object], str | None]
"""Extra domain rule of a key: returns an error text (no value inside) or ``None``."""


class DefaultKind(StrEnum):
    """How a key behaves when no row supplies it."""

    VALUE = "VALUE"  # a documented default exists
    REQUIRED_NO_DEFAULT = "REQUIRED_NO_DEFAULT"  # the start is refused until it is supplied
    OPTIONAL_UNSET = "OPTIONAL_UNSET"  # absent is a legal state (class A keys carry no seed)


@dataclass(frozen=True, slots=True)
class DefaultSpec[T]:
    """The default of a key: a value, REQUIRED_NO_DEFAULT, or OPTIONAL_UNSET."""

    kind: DefaultKind
    value: T | None = None


def with_default[T](value: T) -> DefaultSpec[T]:
    """A documented default value."""
    return DefaultSpec(DefaultKind.VALUE, value)


def required_no_default() -> DefaultSpec[Never]:
    """No default: the configuration is refused until the key is supplied."""
    return DefaultSpec(DefaultKind.REQUIRED_NO_DEFAULT)


def unset() -> DefaultSpec[Never]:
    """No value and no seed: absent is a legal state (GL 0.1 rule 4, class A)."""
    return DefaultSpec(DefaultKind.OPTIONAL_UNSET)


@dataclass(frozen=True, slots=True)
class Key[T]:
    """One registered key: name, class, strict value type, default and the document that owns it.

    ``annotation`` is a pydantic type expression validated in strict mode. ``type_name`` is the
    short type label stored in the ``type`` column of a ``config`` row and compared on load.
    ``restrictable`` marks a class C key that a human may only narrow (GL 2.14
    ``universe.eligible.*``: "C with H restriction"). ``secret_reference`` marks a key whose
    value is the NAME of a vault entry (SECURITY.md section 4).
    """

    name: str
    cls: KeyClass
    annotation: object
    type_name: str
    default: DefaultSpec[T]
    source: str
    check: ValueCheck | None = None
    restrictable: bool = False
    secret_reference: bool = False


AnyKey = Key[object]


@dataclass(frozen=True, slots=True)
class KeyFamily:
    """An open-ended family of keys such as ``sec.target.<name>``."""

    prefix: str
    name_re: re.Pattern[str]
    build: Callable[[str], AnyKey]


@dataclass(frozen=True, slots=True)
class NamespaceRule:
    """One row of GL 2.14. A ``prefix`` ending in a dot covers a namespace, otherwise one key.

    ``human_rows_only`` marks a class H namespace that only the user may set: a ``config`` row of
    any other actor, SYSTEM included, is a ``CLASS_VIOLATION`` (the loader, ``settings.py``).
    """

    prefix: str
    cls: KeyClass
    ai_reach: AiReach
    owner: str
    write_tool: str | None = None
    write_roles: frozenset[str] = field(default_factory=frozenset)
    read_tools: frozenset[str] = field(default_factory=frozenset)
    note: str = ""
    human_rows_only: bool = False

    def matches(self, name: str) -> bool:
        """True when ``name`` falls under this row."""
        if self.prefix.endswith("."):
            return name.startswith(self.prefix)
        return name == self.prefix


_RISK_GOVERNOR: Final = frozenset({"RISK_GOVERNOR"})


def _h_never(owner: str, *prefixes: str, note: str = "") -> tuple[NamespaceRule, ...]:
    return tuple(
        NamespaceRule(prefix, KeyClass.H, AiReach.NEVER, owner, note=note) for prefix in prefixes
    )


# GL 2.14, row by row. The last two rows (phase., setup.) were reported as vocabulary additions in
# the Step 1b result and are rows of GL 2.14 since the review round of 2026-10-09 (finding F4):
# AR-P-00 says the exit keys are "class H, never AI-reachable" and DP section 6 calls the
# ``setup.*`` keys class H. ``test_documented_names.py`` compares this table with GL 2.14.
NAMESPACE_RULES: Final[tuple[NamespaceRule, ...]] = (
    NamespaceRule(
        "exec.manual.symbol_lock",
        KeyClass.H,
        AiReach.NEVER,
        "EXECUTION",
        human_rows_only=True,
    ),
    NamespaceRule(
        "exec.gate.",
        KeyClass.H,
        AiReach.NEVER,
        "EXECUTION",
        human_rows_only=True,
    ),
    *_h_never("SECURITY", "sec.", "privacy."),
    *_h_never(
        "EXECUTION",
        "exchange.",
        note="a non-sensitive projection (venue, environment, symbol rules) exists as a tool",
    ),
    *_h_never(
        "EXECUTION, RECONCILIATION, MARKET_INTELLIGENCE",
        "exec.",
        "stream.",
        "recon.",
        "protect.",
        "deadman.",
        "rate.",
        "book.",
        "time.",
        "data.",
    ),
    *_h_never("ARCHITECTURE, MARKET_INTELLIGENCE", "trigger.", "intel."),
    NamespaceRule(
        "universe.eligible.",
        KeyClass.C,
        AiReach.READ,
        "MARKET_INTELLIGENCE",
        note="C with H restriction: a human may only narrow it; the AI cannot loosen the gates",
    ),
    NamespaceRule(
        "universe.active_set",
        KeyClass.A,
        AiReach.WRITE,
        "MARKET_INTELLIGENCE",
        write_tool="set_active_universe",
        write_roles=_RISK_GOVERNOR,
    ),
    # Phase 4 (task R1, 2026-10-15): the hard limits are the user's, not the AI's (the AI-owned
    # limits of UD-17, RD-Q-06 and RD-Q-10 are void, RULES-PRECEDENCE). No tool reads or writes
    # them, and the loader accepts their rows from a HUMAN actor only (``settings.py``, plan
    # decision D-23, through ``human_rows_only``).
    NamespaceRule(
        "risk.limits.",
        KeyClass.H,
        AiReach.NEVER,
        "RISK_PORTFOLIO",
        note="user-owned hard limits: M§10, M§25, M§38; RULES-PRECEDENCE resolved 2",
        human_rows_only=True,
    ),
    NamespaceRule("risk.inv.", KeyClass.C, AiReach.READ, "RISK_PORTFOLIO"),
    # The Kraken build (.cache/kr-design/PLAN.md, task KR1): the settlement method constants are
    # code constants that no AI path reads (the plan's law 5: no learning layer or AI path reads or
    # writes a settlement threshold), unlike the other ``risk.inv.*`` keys.
    NamespaceRule(
        "risk.inv.settlement.",
        KeyClass.C,
        AiReach.NEVER,
        "RISK_PORTFOLIO",
        note="settlement method constants: Kraken plan task KR1, law 5",
    ),
    NamespaceRule(
        "risk.guard.",
        KeyClass.H,
        AiReach.NEVER,
        "RISK_PORTFOLIO",
        note="user-owned guard fence policy: Phase 4 plan amendment 8",
        human_rows_only=True,
    ),
    NamespaceRule("inv.", KeyClass.C, AiReach.NEVER, "any", note="never writable"),
    # The AI-approved promotion policy is void (spec/RULES-PRECEDENCE.md, void rows 1 and 4): the
    # validation criteria of a promotion are the user's (M§53), so no AI path reads or writes them
    # and no write tool exists (brain plan task B0, 2026-10-15).
    NamespaceRule(
        "adapt.",
        KeyClass.S,
        AiReach.NEVER,
        "LEARNING_RESEARCH",
        note="pointer to an immutable AdaptationSet; never a limit",
    ),
    NamespaceRule(
        "promo.",
        KeyClass.H,
        AiReach.NEVER,
        "LEARNING_RESEARCH",
        note="user-owned promotion criteria: M§38, M§53; RULES-PRECEDENCE void rows 1 and 4",
        human_rows_only=True,
    ),
    NamespaceRule(
        "strategy.",
        KeyClass.A,
        AiReach.READ,
        "LEARNING_RESEARCH",
        read_tools=frozenset({"get_playbook", "get_strategy_report"}),
        note="class A data; the AI proposes versions (propose_strategy_version), Promo promotes",
    ),
    *(
        NamespaceRule(prefix, KeyClass.H, AiReach.NEVER, "LEARNING_RESEARCH", human_rows_only=True)
        for prefix in ("learn.", "lab.")
    ),
    *_h_never("EXECUTION", "paper.", "sim."),
    *_h_never("AI_AGENT, AI_PROVIDERS", "ai.", "ai_outage.", "episode.", "ensemble.", "debate."),
    *_h_never("AI_PROVIDERS", "routing.", "router.", "budget.", "provider."),
    *_h_never("DEPLOYMENT_DESKTOP", "runtime.", "notify.", "ui."),
    *_h_never("RISK_PORTFOLIO", "bench.", note="INV-17: benchmarks never reach an AI"),
    *_h_never("ARCHITECTURE", "phase.", note="AR-P-00 exit keys, AR-D-04 live lock"),
    *_h_never("DEPLOYMENT_DESKTOP", "setup.", note="DP section 6 setup context"),
    # The multi-venue build (.cache/mv-design/PLAN.md, task MV2): the coin map's numbers are code
    # constants that no AI path reads or writes (the plan's section 5.1, law 3).
    NamespaceRule(
        "map.", KeyClass.C, AiReach.NEVER, "MARKET_INTELLIGENCE", note="multi-venue coin map"
    ),
    # The multi-venue build (.cache/mv-design/PLAN.md, task MV14): the user's switch of each venue
    # (``venue.<venue>.trading_enabled``); no AI path and no learning layer reads or writes a venue
    # switch (the plan's section 5.1, law 3).
    NamespaceRule(
        "venue.", KeyClass.H, AiReach.NEVER, "EXECUTION", note="the user's switch of each venue"
    ),
    NamespaceRule(
        "venue.kraken.ws_ping_s",
        KeyClass.C,
        AiReach.NEVER,
        "MARKET_INTELLIGENCE",
        note="Kraken plan KR4: the WebSocket protocol ping interval",
    ),
    # The Kraken build (task KR1): four Kraken venue constants are class C, never AI-reachable (the
    # plan's law 5), one exact row each beside the class H ``venue.*`` row.
    *(
        NamespaceRule(
            name, KeyClass.C, AiReach.NEVER, "EXECUTION", note="Kraken venue constant: task KR1"
        )
        for name in (
            "venue.kraken.funding_reserve_h",
            "venue.kraken.funding_risk_h",
            "venue.kraken.collar_margin",
            "venue.kraken.trailing_max",
        )
    ),
)


def pydantic_issues(exc: ValidationError, key: str) -> list[ConfigIssue]:
    """Convert a pydantic error to issues. The input value is never copied into a message.

    The error location can hold a NAME the caller supplied (an unknown TOML key); a name that looks
    like a secret is redacted by ``ConfigIssue`` itself (``errors.py``), so ``where`` is safe.
    """
    issues: list[ConfigIssue] = []
    for err in exc.errors(include_input=False, include_context=False, include_url=False):
        location = ".".join(str(part) for part in err["loc"])
        where = f"{key}.{location}" if location and key else (location or key)
        kind_text = err["type"]
        if kind_text == "missing":
            kind = IssueKind.MISSING_REQUIRED
        elif kind_text == "extra_forbidden":
            kind = IssueKind.UNKNOWN_KEY
        elif kind_text in DOMAIN_ERROR_TYPES:
            kind = IssueKind.INVALID_VALUE
        else:
            kind = IssueKind.WRONG_TYPE
        issues.append(ConfigIssue(kind, where, f"{err['msg']} ({kind_text})"))
    return issues


# pydantic error types that mean "right type, outside the documented domain".
DOMAIN_ERROR_TYPES: Final = frozenset(
    {
        "value_error",
        "assertion_error",
        "literal_error",
        "enum",
        "greater_than",
        "greater_than_equal",
        "less_than",
        "less_than_equal",
        "multiple_of",
        "finite_number",
        "string_too_short",
        "string_too_long",
        "string_pattern_mismatch",
        "too_short",
        "too_long",
    }
)


def _refuse_constant(_name: str) -> Never:
    raise ValueError("NaN and Infinity are not JSON")


def _refuse_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate object key")
        result[name] = value
    return result


def load_json_strict(text: str, key: str) -> object:
    """Parse JSON text; refuse NaN, Infinity, duplicate object keys, over-long text, bad syntax."""
    if len(text) > MAX_VALUE_JSON_CHARS:
        raise single_issue(IssueKind.MALFORMED_ROW, key, "value text is too long")
    try:
        return json.loads(
            text, parse_constant=_refuse_constant, object_pairs_hook=_refuse_duplicates
        )
    except (ValueError, RecursionError) as exc:
        raise single_issue(IssueKind.MALFORMED_ROW, key, "value is not valid strict JSON") from exc


def _round_trip(adapter: TypeAdapter[object], value: object) -> object:
    """Send a value through the same strict JSON path a row takes."""
    return adapter.validate_json(adapter.dump_json(value), strict=True)


def _check_adapt_definition(key: AnyKey, rule: NamespaceRule, bad: Callable[[str], None]) -> None:
    if key.name.startswith("adapt.") and key.name != "adapt.active_set":
        bad("adapt.active_set is the only registered adapt key (learning LE0)")
    if key.cls is KeyClass.S:
        if key.name != "adapt.active_set":
            bad("class S is reserved for adapt.active_set (learning LE0)")
        if key.default.kind is not DefaultKind.VALUE or key.default.value != "genesis":
            bad("class S needs its genesis default (learning LE0)")
        if (
            rule.ai_reach is not AiReach.NEVER
            or rule.write_tool is not None
            or rule.write_roles
            or rule.read_tools
        ):
            bad("class S has no AI read or write path (learning LE0)")


class Registry:
    """The immutable set of known keys. Build one with ``default_registry()``."""

    def __init__(
        self,
        keys: Iterable[AnyKey],
        *,
        families: Iterable[KeyFamily] = (),
        rules: Sequence[NamespaceRule] | None = None,
    ) -> None:
        """Validate every definition; a defective registry raises ``REGISTRY_INVALID``."""
        self._rules = tuple(rules) if rules is not None else NAMESPACE_RULES
        self._families = tuple(families)
        issues: list[ConfigIssue] = []
        by_name: dict[str, AnyKey] = {}
        adapters: dict[str, TypeAdapter[object]] = {}
        for key in keys:
            if key.name in by_name:
                issues.append(ConfigIssue(IssueKind.REGISTRY_INVALID, key.name, "defined twice"))
                continue
            by_name[key.name] = key
            adapter = self._adapter_of(key, issues)
            if adapter is not None:
                adapters[key.name] = adapter
        if issues:
            raise ConfigError(issues)
        self._by_name = by_name
        self._adapters = adapters

    # --- definition checks -------------------------------------------------------------
    def _adapter_of(self, key: AnyKey, issues: list[ConfigIssue]) -> TypeAdapter[object] | None:
        before = len(issues)
        self._check_definition(key, issues)
        if len(issues) != before:
            return None
        try:
            annotation: Any = key.annotation
            adapter: TypeAdapter[object] = TypeAdapter(annotation)
            adapter.rebuild(force=True, raise_errors=True)  # a dangling forward reference fails now
        except _SCHEMA_BUILD_ERRORS as exc:
            issues.append(
                ConfigIssue(
                    IssueKind.REGISTRY_INVALID,
                    key.name,
                    f"annotation rejected: {type(exc).__name__}",
                )
            )
            return None
        self._check_default(key, adapter, issues)
        return adapter

    def _check_definition(self, key: AnyKey, issues: list[ConfigIssue]) -> None:
        def bad(detail: str) -> None:
            issues.append(ConfigIssue(IssueKind.REGISTRY_INVALID, key.name, detail))

        if not KEY_NAME_RE.match(key.name):
            bad("key name is not lower-case dotted snake_case")
        if FORBIDDEN_NAME_RE.search(key.name):
            bad("name is forbidden as configuration (INV-14, INV-15, D-15)")
        if RESERVED_NAME_RE.search(key.name):
            bad("name is reserved: no second factor exists (RD-Q-19)")
        rule = self.rule_for(key.name)
        if rule is None:
            bad("no GL 2.14 namespace row covers the key")
            return
        if rule.cls is not key.cls:
            bad(f"class {key.cls.value} differs from the namespace row class {rule.cls.value}")
        _check_adapt_definition(key, rule, bad)
        if key.cls is KeyClass.A and key.default.kind is not DefaultKind.OPTIONAL_UNSET:
            bad("a class A key carries no seed value (GL 0.1 rule 4)")
        if key.cls is KeyClass.C and key.default.kind is not DefaultKind.VALUE:
            bad("a class C key is a code constant and needs its value")
        if key.restrictable and key.cls is not KeyClass.C:
            bad("only a class C key can be restrictable")
        if key.restrictable and key.check is None:
            bad("a restrictable key needs a check that enforces the narrowing")
        if key.default.kind is DefaultKind.VALUE and key.default.value is None:
            bad("default kind VALUE without a value")

    def _check_default(
        self, key: AnyKey, adapter: TypeAdapter[object], issues: list[ConfigIssue]
    ) -> None:
        if key.default.kind is not DefaultKind.VALUE:
            return
        try:
            checked = _round_trip(adapter, key.default.value)
        except (ValidationError, PydanticUserError):
            issues.append(
                ConfigIssue(IssueKind.REGISTRY_INVALID, key.name, "default fails its own type")
            )
            return
        if tree_has_secret(checked):
            issues.append(
                ConfigIssue(IssueKind.REGISTRY_INVALID, key.name, "default looks like a secret")
            )
        if key.check is not None and key.check(checked) is not None:
            issues.append(
                ConfigIssue(IssueKind.REGISTRY_INVALID, key.name, "default fails its own check")
            )

    # --- lookup ------------------------------------------------------------------------
    def rule_for(self, name: str) -> NamespaceRule | None:
        """The GL 2.14 row for ``name``: an exact row first, else the longest namespace prefix."""
        best: NamespaceRule | None = None
        for rule in self._rules:
            if not rule.matches(name):
                continue
            if rule.prefix == name:
                return rule
            if best is None or len(rule.prefix) > len(best.prefix):
                best = rule
        return best

    @property
    def keys(self) -> tuple[AnyKey, ...]:
        """The concrete keys, in definition order. Family instances are not listed."""
        return tuple(self._by_name.values())

    def resolve(self, name: str) -> AnyKey:
        """Return the key called ``name`` or refuse with the most specific issue kind."""
        if FORBIDDEN_NAME_RE.search(name):
            raise single_issue(
                IssueKind.FORBIDDEN_KEY,
                name,
                "never configuration (authority state, exchange setup)",
            )
        if RESERVED_NAME_RE.search(name):
            raise single_issue(
                IssueKind.RESERVED_KEY,
                name,
                "reserved and not applicable: there is no second factor",
            )
        key = self._by_name.get(name)
        if key is not None:
            return key
        for family in self._families:
            if name.startswith(family.prefix) and family.name_re.fullmatch(name):
                return family.build(name)
        raise single_issue(IssueKind.UNKNOWN_KEY, name, "not a registered key")

    def adapter(self, key: AnyKey) -> TypeAdapter[object]:
        """The strict adapter of ``key`` (built on demand for a family instance)."""
        known = self._adapters.get(key.name)
        if known is not None:
            return known
        issues: list[ConfigIssue] = []
        adapter = self._adapter_of(key, issues)
        if adapter is None:
            raise ConfigError(issues)
        return adapter

    # --- values ------------------------------------------------------------------------
    def parse_value(self, key: AnyKey, value_json: str) -> object:
        """Validate the JSON text of a value for ``key`` in strict mode and return the value."""
        raw = load_json_strict(value_json, key.name)
        try:
            has_secret = tree_has_secret(raw)
        except TreeTooDeepError as exc:
            raise single_issue(
                IssueKind.MALFORMED_ROW, key.name, "value nests containers too deeply"
            ) from exc
        if has_secret:
            raise single_issue(
                IssueKind.CREDENTIAL_SHAPED,
                key.name,
                "value looks like a secret; configuration holds target names only",
            )
        try:
            value = self.adapter(key).validate_json(value_json, strict=True)
        except ValidationError as exc:
            raise ConfigError(pydantic_issues(exc, key.name)) from exc
        if key.check is not None:
            problem = key.check(value)
            if problem is not None:
                raise single_issue(IssueKind.INVALID_VALUE, key.name, problem)
        return value

    # --- AI access (GL 2.14) -------------------------------------------------------------
    def check_ai_read(self, name: str, *, tool: str | None = None) -> None:
        """Refuse an AI read of a key it may not reach (GL 2.14: NEVER)."""
        key = self.resolve(name)
        rule = self.rule_for(key.name)
        if rule is None or rule.ai_reach is AiReach.NEVER:
            raise single_issue(IssueKind.CLASS_VIOLATION, name, "no AI path may read this key")
        if rule.read_tools and tool not in rule.read_tools:
            raise single_issue(
                IssueKind.CLASS_VIOLATION, name, "this key is readable only through its named tool"
            )

    def check_ai_write(self, name: str, *, tool: str, role: str) -> None:
        """Refuse an AI write unless it is class A, through the named tool, by the named role."""
        key = self.resolve(name)
        rule = self.rule_for(key.name)
        if rule is None or key.cls is not KeyClass.A or rule.ai_reach is not AiReach.WRITE:
            raise single_issue(
                IssueKind.CLASS_VIOLATION, name, "an AI write to a class H, C or S key is refused"
            )
        if rule.write_tool != tool or role not in rule.write_roles:
            raise single_issue(
                IssueKind.CLASS_VIOLATION,
                name,
                "writable only through the named governance tool by the named role",
            )
