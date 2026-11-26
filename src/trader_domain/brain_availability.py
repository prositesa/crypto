"""The AI Availability Level (AAL) table: what a set of counted brain families allows (L0).

"How much AI can the system lean on right now?" GLOSSARY D-13 and 2.4 answer with four levels.
This module is only that table: it maps a set of counted brain families to its level, to whether
a new entry is allowed and to the management that remains. It reads no journal, no clock and no
setting, and it judges no brain.

ONE SOURCE OF AI AVAILABILITY (brain plan AMENDMENT SIMPLIFY-P9-20261126; readme-answers
AI-HEALTH-PRODUCER-20261121, AI-HEALTH-QUORUM-ONE-20261121, AI-HEALTH-LOCAL-NOT-COUNTED-20261122):
``OperatingFacts.ai_available`` and ``malformed_ai_response`` come from the Phase 5 AI-health
producer (``BrainJournalHealth``) alone. It judges each brain from core's journal, holds
``ai.aal.recover_hold_s`` after a recovery, needs fresh evidence and counts external brains only
(quorum one, never the local model). This table produces no ``ai_available`` and holds no hold of
its own. When Phase 9 wires the AAL levels it derives the counted families from that producer's
per-brain verdict (the local family included, for AI_LOCAL_ONLY); that wiring is not here.

THE LEVELS (GLOSSARY 2.4, AI_PROVIDERS 5):

* AI_FULL: at least two distinct external families counted. Entries allowed, full management.
* AI_SINGLE: exactly one external family counted, with or without the local model. Entries
  allowed, full management (a ``RiskLimitSet`` may carry an AAL multiplier; not here).
* AI_LOCAL_ONLY: only the LOCAL family counted (``ollama``, whatever local model it serves: Qwen
  or Llama). No entry, reduce-only management (O-03, PRV-13, PRV-16).
* AI_NONE: no family counted. No entry, ``Guard`` only (O-04); no decision is invented (M§54).

An external family is any ``ProviderFamily`` other than LOCAL (M§5: every brain counts). Providers
count by family (``FAMILY_OF``), so two providers of one family are one family.

REFUSALS. A family set that is not a frozenset of ``ProviderFamily``, or a view whose fields are
not consistent with its level, is a typed refusal (``AvailabilityRefusedError`` with its
``code``), never a level.

Owner document: GLOSSARY.md D-13, 1.11 O-01..O-05 and 2.4 (the AAL table); AI_PROVIDERS.md 5
    (provider states and the AAL) and 12 (provider-layer behaviour by AAL); ARCHITECTURE.md
    AR-P-09 (``aal_scenarios_pass`` = all, ``invented_decisions`` = 0); .cache/p5-design/PLAN.md
    HO9-05 (the AAL itself is Phase 9); master prompt M§5, M§54, M§55.
Filled in: Phase 9 (brain lane, HO9-05), the table.

Pure L0: no I/O, no clock read, no setting read, no randomness.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Self

from trader_domain.brain_catalog import ProviderFamily
from trader_domain.brain_ids import MAX_INT64


class AalLevel(StrEnum):
    """GLOSSARY 2.4: the AI Availability Level."""

    AI_FULL = "AI_FULL"
    AI_SINGLE = "AI_SINGLE"
    AI_LOCAL_ONLY = "AI_LOCAL_ONLY"
    AI_NONE = "AI_NONE"


class AalManagement(StrEnum):
    """GLOSSARY 2.4, column Management: what may still be done for open positions."""

    FULL = "FULL"
    REDUCE_ONLY = "REDUCE_ONLY"
    GUARD_ONLY = "GUARD_ONLY"


class AvailabilityRefusedError(ValueError):
    """A typed refusal: the input is malformed or inconsistent; ``code`` names the cause."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


ENTRY_LEVELS: Final[frozenset[AalLevel]] = frozenset({AalLevel.AI_FULL, AalLevel.AI_SINGLE})
"""GLOSSARY 2.4 and the entry gate: a new entry needs AI_SINGLE or AI_FULL."""

MANAGEMENT_OF: Final[Mapping[AalLevel, AalManagement]] = MappingProxyType(
    {
        AalLevel.AI_FULL: AalManagement.FULL,
        AalLevel.AI_SINGLE: AalManagement.FULL,
        AalLevel.AI_LOCAL_ONLY: AalManagement.REDUCE_ONLY,
        AalLevel.AI_NONE: AalManagement.GUARD_ONLY,
    }
)
"""GLOSSARY 2.4, column Management, for every level."""

FULL_FAMILIES: Final = 2
"""GLOSSARY 2.4: AI_FULL is at least two distinct external families counted."""


def _whole(value: object, high: int, code: str) -> int:
    if type(value) is not int or not 0 <= value <= high:
        raise AvailabilityRefusedError(code)
    return value


def _families(value: object) -> frozenset[ProviderFamily]:
    if type(value) is not frozenset or any(type(item) is not ProviderFamily for item in value):
        raise AvailabilityRefusedError("AAL_VIEW_REFUSED")
    return value


def level_of(families: frozenset[ProviderFamily]) -> AalLevel:
    """The level of a set of counted families (GLOSSARY 2.4).

    Raises:
        AvailabilityRefusedError: ``families`` is not a frozenset of ``ProviderFamily``.
    """
    external = _families(families) - {ProviderFamily.LOCAL}
    if len(external) >= FULL_FAMILIES:
        return AalLevel.AI_FULL
    if external:
        return AalLevel.AI_SINGLE
    if ProviderFamily.LOCAL in families:
        return AalLevel.AI_LOCAL_ONLY
    return AalLevel.AI_NONE


@dataclass(frozen=True, slots=True)
class AalView:
    """The AAL at ``as_of_utc_ns``: the level, the families that count, and what they allow.

    Raises:
        AvailabilityRefusedError: the fields are not of their types or not consistent (the level
            is not the level of the families, or entries/management are not the level's).
    """

    level: AalLevel
    ready_families: frozenset[ProviderFamily]
    entries_allowed: bool
    management: AalManagement
    as_of_utc_ns: int

    def __post_init__(self) -> None:
        _check_view(self)

    @classmethod
    def of(cls, ready_families: frozenset[ProviderFamily], *, as_of_utc_ns: int) -> Self:
        """The consistent view of ``ready_families`` at ``as_of_utc_ns``."""
        level = level_of(ready_families)
        return cls(level, ready_families, level in ENTRY_LEVELS, MANAGEMENT_OF[level], as_of_utc_ns)


def _check_view(view: object) -> AalView:
    code = "AAL_VIEW_REFUSED"
    if type(view) is not AalView or type(view.level) is not AalLevel:
        raise AvailabilityRefusedError(code)
    if view.level is not level_of(view.ready_families):
        raise AvailabilityRefusedError(code)
    if view.entries_allowed is not (view.level in ENTRY_LEVELS):
        raise AvailabilityRefusedError(code)
    if view.management is not MANAGEMENT_OF[view.level]:
        raise AvailabilityRefusedError(code)
    _whole(view.as_of_utc_ns, MAX_INT64, code)
    return view
