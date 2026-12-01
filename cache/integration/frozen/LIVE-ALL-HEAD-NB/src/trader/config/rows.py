"""The ``config`` row: one key version as stored in ``core.db`` (AR-S-11).

Owner document: DEPLOYMENT_DESKTOP.md section 6 (columns: key, class, type, validated JSON value,
    integer version, ``ts_utc_ns``, actor, rationale and evidence references), ARCHITECTURE.md
    AR-S-11 and AR-DB-03 (``config`` is an insert-only [A] table).
Filled in: Phase 1 (AR-P-01, Step 1b) for the row model and its validation. Reading rows from
    ``core.db`` is the ``Store``'s job and needs the ``config`` table, which no Step 1b migration
    creates; the loader takes rows from any source.

Time is an integer ``ts_utc_ns`` (GL 0.5); this module never reads a clock.
"""

from collections.abc import Mapping
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from trader.config.errors import IssueKind, single_issue
from trader.config.vocab import ActorKind, KeyClass

_ROW = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=False)


class ActorRef(BaseModel):
    """Who wrote the row: a human, the system, or an AI role inside an episode (GL 2.14)."""

    model_config = _ROW

    kind: ActorKind
    role: Annotated[str, Field(strict=True, min_length=1)] | None = None
    episode_id: Annotated[str, Field(strict=True, min_length=1)] | None = None

    @model_validator(mode="after")
    def _ai_has_role_and_episode(self) -> "ActorRef":
        if self.kind is ActorKind.AI and (self.role is None or self.episode_id is None):
            raise ValueError("an AI actor needs a role and an episode id")
        if self.kind is not ActorKind.AI and (self.role is not None or self.episode_id is not None):
            raise ValueError("only an AI actor carries a role and an episode id")
        return self


class ConfigRow(BaseModel):
    """One version of one key. The value is JSON text and is validated per key by the registry."""

    model_config = _ROW

    key: Annotated[str, Field(strict=True, min_length=1)]
    key_class: KeyClass
    type_name: Annotated[str, Field(strict=True, min_length=1)]
    value_json: Annotated[str, Field(strict=True)]
    version: Annotated[int, Field(strict=True, ge=1)]
    ts_utc_ns: Annotated[int, Field(strict=True, ge=0)]
    actor: ActorRef
    rationale: Annotated[str, Field(strict=True)] | None = None
    evidence_refs: tuple[Annotated[str, Field(strict=True, min_length=1)], ...] = ()


def parse_row(raw: Mapping[str, object]) -> ConfigRow:
    """Build a row from a mapping (a database record, say) or refuse with ``MALFORMED_ROW``."""
    try:
        return ConfigRow.model_validate(raw)
    except ValidationError as exc:
        raise single_issue(
            IssueKind.MALFORMED_ROW,
            str(raw.get("key", "<row>")),
            f"row structure is invalid ({exc.error_count()} problem(s))",
        ) from exc
