"""Fifty deterministic input sets of the pool, the gate, routing and the discussion (task B4).

Not a test module. ``digest`` runs every set through ``brain_ensemble`` and ``brain_records`` and
returns the SHA-256 of all their canonical bytes and journal lines: the golden value of
``test_ensemble_determinism.py``, computed in this process and in two child processes with
different hash seeds. Inputs are made by arithmetic on the set number (no random source).
"""

import hashlib
from decimal import Decimal
from typing import Final

from tests.unit.brain.discussion_builders import (
    ACCOUNT_2,
    CLIM,
    NO_COUNTERS,
    PACK_REF,
    SUBJECT,
    SYMBOL,
    P,
    advice,
    forecast,
    probs,
    role_answer,
    ruling,
)
from tests.unit.brain.pack_builders import CYCLE
from trader_domain.brain_catalog import Role, VendorPlan
from trader_domain.brain_ensemble import (
    DEFAULT_ROUTING,
    PoolForecast,
    RoleAnswer,
    SeatState,
    candidate_gate,
    discussion_outcome,
    pool,
)
from trader_domain.brain_pack import PackSession
from trader_domain.brain_records import (
    GENESIS_HASH,
    CandidateRecord,
    DecisionRecord,
    JournalEntry,
    PoolRecord,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.market_quality import VerdictStatus

SETS: Final = 50
AT_NS: Final = 1_792_001_200_000_000_000
PROVIDERS: Final = (P.CLAUDE_CLI, P.AGY_CLI, P.CODEX_CLI, P.GROK_CLI, P.COPILOT_CLI, P.OLLAMA)
W_CLIMS: Final = (Decimal(0), Decimal("0.1"), Decimal("0.25"), Decimal("0.5"))
STANCES: Final = ("LONG", "SHORT", "HOLD", "NO_TRADE", "ABSTAIN")
LEVELS: Final = ("NONE", "MINOR", "MATERIAL", "BLOCKING")
ACTIONS: Final = ("ENTER_LONG", "ENTER_SHORT", "NO_TRADE")
VERDICTS: Final = (VerdictStatus.PASS, VerdictStatus.WARN, VerdictStatus.FAIL)


def forecasts_of(number: int) -> list[PoolForecast]:
    """Forecasts tilted up (most sets) or down (every fourth); one provider only every seventh."""
    entries = []
    providers = PROVIDERS[:1] if number % 7 == 0 else PROVIDERS
    for index, provider in enumerate(providers):
        pick = (number * 7 + index * 3) % 11
        if pick == 0 and len(providers) > 1:
            continue
        up, flat, down = 1 + pick, 1 + (number + index) % 5, 1 + index
        if number % 4 == 3:
            up, down = down, up
        value = None if pick == 1 else probs(up, flat, down)
        entries.append(forecast(provider, value))
        if pick == 2:
            entries.append(forecast(provider, value, account=ACCOUNT_2))
    return entries


def weights_of(number: int) -> dict[P, Decimal]:
    return {
        provider: Decimal((number * 13 + index * 17) % 1000) / 1000
        for index, provider in enumerate(PROVIDERS)
    }


def states_of(number: int) -> dict[P, SeatState]:
    plans = (VendorPlan.COPILOT_FREE, VendorPlan.COPILOT_PRO, None)
    return {
        provider: SeatState(
            ready=bool((number >> index) & 1) or index == 0,
            plan=plans[number % 3] if provider is P.COPILOT_CLI else None,
        )
        for index, provider in enumerate(PROVIDERS)
    }


def answers_of(number: int) -> list[RoleAnswer]:
    answers = []
    for index, role in enumerate((Role.BULL, Role.BEAR, Role.RISK)):
        provider = PROVIDERS[(number + index) % 4]
        if (number + index) % 6 == 0:
            answers.append(role_answer(role, provider, None))
            continue
        stance = STANCES[(number * 3 + index) % len(STANCES)]
        level = LEVELS[(number + index * 5) % len(LEVELS)]
        answers.append(role_answer(role, provider, advice(role.value, stance, level)))
    if number % 5:
        answers.append(role_answer(Role.FINAL, P.CLAUDE_CLI, ruling(ACTIONS[number % 3])))
    return answers


def lines_of(number: int, previous: str) -> tuple[list[bytes], str]:
    """The canonical bytes of set ``number`` and its journal lines after ``previous``."""
    result = pool(forecasts_of(number), weights_of(number), CLIM, W_CLIMS[number % 4],
                  subject=SUBJECT)  # fmt: skip
    session = PackSession.NO_TRADING if number % 9 == 0 else PackSession.CONTINUOUS
    verdict = candidate_gate(result, VERDICTS[number % 3], session, NO_COUNTERS)
    chains = DEFAULT_ROUTING.seats(states_of(number))
    outcome = discussion_outcome(answers_of(number), pack_ref=PACK_REF, symbol=SYMBOL)
    parts = [
        canonical_bytes(result.view()),
        canonical_bytes({role.value: [p.value for p in chain] for role, chain in chains.items()}),
        canonical_bytes(outcome.view()),
    ]
    records = (
        PoolRecord.of(result, cycle_id=CYCLE, at_utc_ns=AT_NS + number),
        CandidateRecord.of(result, verdict, cycle_id=CYCLE, at_utc_ns=AT_NS + number),
        DecisionRecord.of(outcome, cycle_id=CYCLE, at_utc_ns=AT_NS + number),
    )
    for record in records:
        entry = JournalEntry.seal(previous, record)
        parts.append(entry.line())
        previous = entry.record_hash
    return parts, previous


def digest() -> str:
    """The SHA-256 of the canonical bytes and journal lines of all fifty sets, in order."""
    hasher = hashlib.sha256()
    previous = GENESIS_HASH
    for number in range(SETS):
        parts, previous = lines_of(number, previous)
        for part in parts:
            hasher.update(part)
            hasher.update(b"\n")
    return hasher.hexdigest()
