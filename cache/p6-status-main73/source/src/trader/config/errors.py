"""Configuration errors: every refusal carries issue kinds and the GL 2.12 reason code.

Owner document: GLOSSARY.md 2.12 (reason codes ``SYS.CONFIG_INVALID``, ``SYS.CLASS_VIOLATION``,
    ``SYS.EVIDENCE_REQUIRED``), DEPLOYMENT_DESKTOP.md section 6 ("unknown keys rejected; an AI
    write to H or C gives ``SYS.CLASS_VIOLATION``").
Filled in: Phase 1 (AR-P-01, Step 1b).

Rule: a message names the key and the rule that failed and NEVER the offending value. A value
that was meant to be a number may be a pasted secret, and SECURITY.md section 12 requires that a
secret renders as ``***`` everywhere. The same holds for the NAME: a pasted secret used as a TOML
key or as a config row key is a name that looks like a secret, so ``ConfigIssue`` redacts a key
that matches a secret pattern when it is built (one choke point: no raiser has to remember).
The reason-code strings are GL-owned and belong in ``trader_domain`` once that package has a
reason-code vocabulary.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader.config.secret_scan import redact_name

REASON_CONFIG_INVALID: Final = "SYS.CONFIG_INVALID"
REASON_CLASS_VIOLATION: Final = "SYS.CLASS_VIOLATION"
REASON_EVIDENCE_REQUIRED: Final = "SYS.EVIDENCE_REQUIRED"


class IssueKind(StrEnum):
    """What went wrong. One configuration refusal may carry several issues."""

    UNKNOWN_KEY = "UNKNOWN_KEY"  # DP section 6: unknown keys rejected
    FORBIDDEN_KEY = (
        "FORBIDDEN_KEY"  # a name that must never be configuration (INV-14, INV-15, D-15)
    )
    RESERVED_KEY = "RESERVED_KEY"  # NOT_APPLICABLE name kept reserved (no second factor, RD-Q-19)
    WRONG_TYPE = "WRONG_TYPE"  # strict types: no coercion of "NO", "13:00", "1" or 1.0
    INVALID_VALUE = "INVALID_VALUE"  # right type, outside the documented domain
    MISSING_REQUIRED = "MISSING_REQUIRED"  # REQUIRED_NO_DEFAULT key not supplied
    CONTRADICTION = "CONTRADICTION"  # two keys that cannot both hold
    CONTRADICTORY_MODE = "CONTRADICTORY_MODE"  # authority posture that D-14/D-15 forbid
    CLASS_VIOLATION = "CLASS_VIOLATION"  # an AI path touched a class H or C key (GL 2.14)
    CLASS_MISMATCH = "CLASS_MISMATCH"  # row class tag differs from the registry class
    CONSTANT_ROW = "CONSTANT_ROW"  # a row for a class C key that no actor may change
    ACTOR_NOT_ALLOWED = "ACTOR_NOT_ALLOWED"  # actor kind or role not allowed for the key class
    EVIDENCE_REQUIRED = "EVIDENCE_REQUIRED"  # class A write without rationale or evidence refs
    CREDENTIAL_SHAPED = "CREDENTIAL_SHAPED"  # a value that looks like a secret (SC 4, SC 12)
    MALFORMED_ROW = "MALFORMED_ROW"  # row structure, JSON, version sequence
    DUPLICATE_VERSION = "DUPLICATE_VERSION"
    VERSION_GAP = "VERSION_GAP"
    UNREADABLE = "UNREADABLE"  # the bootstrap file cannot be read
    PARSE = "PARSE"  # the text is not valid TOML or UTF-8
    REGISTRY_INVALID = "REGISTRY_INVALID"  # the schema itself is inconsistent (a code defect)


_REASON_BY_KIND: Final = MappingProxyType(
    {
        IssueKind.CLASS_VIOLATION: REASON_CLASS_VIOLATION,
        IssueKind.EVIDENCE_REQUIRED: REASON_EVIDENCE_REQUIRED,
    }
)


@dataclass(frozen=True, slots=True)
class ConfigIssue:
    """One refused item: the kind, the key (or ``<bootstrap>`` path) and the rule that failed.

    ``key`` is stored redacted when it looks like a secret (``redact_name``): the stored field,
    the message and ``repr`` therefore never carry a pasted secret that was used as a name.
    """

    kind: IssueKind
    key: str
    detail: str

    def __post_init__(self) -> None:
        """Redact a key that looks like a secret (frozen dataclass: set through ``object``)."""
        safe = redact_name(self.key)
        if safe != self.key:
            object.__setattr__(self, "key", safe)

    @property
    def reason_code(self) -> str:
        """The GL 2.12 reason code of this issue."""
        return _REASON_BY_KIND.get(self.kind, REASON_CONFIG_INVALID)

    def __str__(self) -> str:
        """Render as ``KIND key: detail``; the detail never contains an input value."""
        return f"{self.kind.value} {self.key}: {self.detail}"


class ConfigError(Exception):
    """The configuration is refused. The program must not start (fail closed)."""

    issues: tuple[ConfigIssue, ...]

    def __init__(self, issues: Sequence[ConfigIssue]) -> None:
        """Create the error from at least one issue."""
        if not issues:
            raise ValueError("a ConfigError needs at least one issue")
        self.issues = tuple(issues)
        super().__init__("; ".join(str(issue) for issue in self.issues))

    @property
    def kinds(self) -> frozenset[IssueKind]:
        """The distinct issue kinds."""
        return frozenset(issue.kind for issue in self.issues)

    @property
    def reason_codes(self) -> tuple[str, ...]:
        """Distinct GL 2.12 reason codes, in order of first appearance."""
        seen: dict[str, None] = {}
        for issue in self.issues:
            seen.setdefault(issue.reason_code, None)
        return tuple(seen)


def single_issue(kind: IssueKind, key: str, detail: str) -> ConfigError:
    """Build a ``ConfigError`` that carries exactly one issue."""
    return ConfigError([ConfigIssue(kind, key, detail)])
