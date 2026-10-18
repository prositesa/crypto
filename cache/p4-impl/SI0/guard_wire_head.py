"""The L0 mirror of the safe-box wire: the frame schemas v1 that core codes against (L0).

Owner document: .cache/si-design/PLAN.md conflict C28 ("nothing in trader* imports
    trader_safebox ... The wire schema is mirrored in L0 (trader_domain/guard_wire.py) and pinned
    by a parity test in tests/safebox"), sections 4.4, 4.5 and 4.7, section 6.A (P4 AMENDMENT 8
    section 2: the exact fields of CeilingView and GuardFacts that Phase 4 consumes) and task SI0.
Filled in: task SI0 of the SAFE BOX plan, before Phase 4 task R8 (P4 AMENDMENT 8: "R8 starts only
    after task SI0 of that plan has landed") and Phase 5 task E0.

This module is the MIRROR of ``trader_safebox.wire`` and ``trader_safebox.codes``; it never
imports them (contract AR-SB-02). tests/safebox/test_wire_parity.py keeps the two equal in both
directions: the same records with the same fields in the same order and the same types, the same
enum values, the same GUARD codes with the same kinds, and the same canonical bytes for the same
value. Where the safe box has a venue (``Venue``) or a contract family (``Family``) of its own,
this mirror uses the L0 enums ``venues.VenueId`` and ``contract_family.ContractFamily``, whose
values the parity test requires to be equal. Kraken (si-design C25 and 6.D) is not a member of
``VenueId`` yet; the per-venue maps are keyed by the existing ``VenueId``.

The codec writes with ``canonical_json.canonical_bytes`` and reads with
``canonical_json.loads_strict`` (one canonical encoder for the program, GL 4.1), and refuses
exactly what ``trader_safebox.wire`` refuses: a float, NaN, an infinity, an out-of-bounds Decimal,
a lone surrogate, a duplicate key, a missing or unknown field, a value of the wrong type, an
unknown enum value, a top-level type that is not a wire record, and bytes that are not exactly the
canonical form of the value they decode to.

Types and codecs only: no I/O, no clock, no rule of the guard.
"""

import types
import typing
from collections.abc import Callable, Mapping
from dataclasses import dataclass, is_dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum, StrEnum
from functools import cache
from typing import Final

from trader_domain.canonical_json import (
    MAX_NESTING,
    CanonicalJsonError,
    canonical_bytes,
    loads_strict,
)
from trader_domain.contract_family import ContractFamily, decimal_text
from trader_domain.venues import VenueId

__all__ = [
    "GUARD_CODE_KINDS",
    "MAX_ANSWER_BYTES",
    "MAX_NESTING",
    "RECORD_TYPES",
    "AttestFrame",
    "AuthorityKind",
    "AuthoritySide",
    "AuthorityStatementV1",
    "B3Steps",
    "CallKind",
    "CanaryFacts",
    "CeilingKey",
    "CeilingView",
    "ContractFamily",
    "FaultPhase",
    "GateEffect",
    "GateEnvelope",
    "GateOrigin",
    "GateOutcome",
    "GateOutcomeKind",
    "GateRefusal",
    "GlobalSteps",
    "GuardCode",
    "GuardFacts",
    "HumanResume",
    "HumanResumeKind",
    "Ladder",
    "LadderScope",
    "LadderStep",
    "LiquidityLimits",
    "MarginMode",
    "NotReadyReason",
    "PositionFact",
    "RefusalKind",
    "RegisteredAuthority",
    "ReleaseSuspect",
    "SentAnswer",
    "StepsPending",
    "VenueGuardFacts",
    "VenueId",
    "VenueSteps",
    "VenueSwitch",
    "VenueSwitchState",
    "WireError",
    "WithdrawalPermission",
    "WriteRequest",
    "decode",
    "encode",
    "kind_of",
]

MAX_ANSWER_BYTES: Final = 64 * 1024
"""si-design 4.7: the attest frame carries ``answer_bytes`` of at most 64 KiB."""

_NONE_TYPE: Final = type(None)


class WireError(ValueError):
    """A value has no wire form, or bytes are not one canonical wire record."""
