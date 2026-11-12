"""HO9-05 AAL scenarios (``aal_scenarios``): the pure kernel and its journal owner.

Every value is SYNTHETIC: accounts, models, canary answers and times are typed in here, and no
provider is called. The kernel controls run ``trader_domain.brain_availability`` on concrete
readiness rows; the owner controls write real records into a real ``BrainJournal`` (Linux only: it
needs ``fcntl``) and read them back through ``trader.agent.brain.availability``.

Each control runs its subject on concrete inputs and has at least one NAMED MUTANT: the subject's
source with one exact text replaced, compiled as a module of its own. The control holds on the
real module and is RED on each of its mutants (lesson 81; ``KERNEL_MUTANTS``, ``OWNER_MUTANTS``).

The scenarios: every level and what it allows; each downgrade cause (QUOTA, SIGN_IN_NEEDED, ERROR,
DISABLED, NOT_INSTALLED) applied at once; the user's ``brain.provider.disable`` (a BRAIN_ADMIN
record and no book row) applied at once, a provider never enabled left out and a re-enable that
waits for its own canary and hold; the required routable set; a rise refused before the hold and
without the canary of its span; a canary bound to the activation in effect (the C13 switch to an
account canaried at generation 0 in its own context, a switch C13 defers, an account switched
away and back: each needs a canary of the new activation); a provider-wide reopen that needs its
own canary; a canary whose verdict is journaled on the next UTC day, after the journal's
CHECKPOINT and DAY_ANCHOR; the local model alone with a Qwen and with a Llama model id; two
accounts of one provider as one family; the API-key adapters ignored; the order of the rows; every
ProviderId and ProviderFamily (Claude, Codex, Gemini/agy, Grok, Copilot, Kimi, Mistral/vibe and
the local model); and the discussion engine (``debate.step``) ending NO_DECISION AI_UNAVAILABLE
under AI_NONE and AI_LOCAL_ONLY with seat states taken from the same view.
"""

from __future__ import annotations

import ast
import hashlib
import itertools
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import TYPE_CHECKING, Any, Final

import pytest

from tests.unit.brain.discussion_builders import (
    CLIM,
    SUBJECT,
    W_CLIM,
    equal_weights,
    forecast,
    probs,
)
from tests.unit.brain.pack_builders import AS_OF_MS, CYCLE
from trader.agent.brain import availability
from trader.agent.brain.debate import Ended, Episode, Marks, Pending, step
from trader_domain import brain_availability
from trader_domain.brain_availability import AalLevel, AalManagement, AvailabilityRefusedError
from trader_domain.brain_canary import CANARY_SCHEMA_ID
from trader_domain.brain_catalog import (
    API_KEY_PROVIDERS,
    FAMILY_OF,
    ProviderFamily,
    ProviderId,
    Role,
    TermsStatus,
)
from trader_domain.brain_ensemble import (
    DEFAULT_ROUTING,
    SECOND_MS,
    Candidate,
    DebateCounters,
    NoDecisionReason,
    OutcomeKind,
    SeatState,
    candidate_gate,
    pool,
)
from trader_domain.brain_ids import cycle_id_of, request_id_of
from trader_domain.brain_pack import PackSession
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    BrainAdminRecord,
    CheckStatus,
    DisabledReason,
    ProviderBookState,
    ProviderStateRecord,
    RecordKind,
    SwitchReason,
)
from trader_domain.brain_status import BOOK_DISPLAY, ProviderDisplay
from trader_domain.brain_wire import BrainCallResult, CallOutcome, CallPurpose, CallUsage
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.market_quality import VerdictStatus

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping

    from trader.agent.brain.journal import BrainJournal

P = ProviderId
F = ProviderFamily
S = ProviderBookState
NS: Final = NS_PER_S
DAY_NS: Final = 86_400 * NS
T0: Final = 20_000 * DAY_NS + 3_600 * NS
"""An hour into a UTC day. A scenario that crosses a day says so; the journal then writes its
CHECKPOINT and DAY_ANCHOR before the first record of the new day."""
HOLD_NS: Final = 300 * NS
"""The default ``ai.aal.recover_hold_s`` (AI_AGENT 13), in nanoseconds."""
ACCOUNT_A: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
ACCOUNT_B: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"
QWEN: Final = "qwen3.5:2b-q4_K_M"
LLAMA: Final = "llama3.2:3b-instruct-q4_K_M"
MODEL_OF: Final[Mapping[ProviderId, str]] = MappingProxyType(
    {
        P.CLAUDE_CLI: "claude-sonnet-4-5",
        P.CODEX_CLI: "gpt-5.1-codex",
        P.AGY_CLI: "gemini-2.5-pro",
        P.OLLAMA: QWEN,
        P.GROK_CLI: "grok-code-fast-1",
        P.COPILOT_CLI: "gpt-5",
        P.KIMI_CLI: "kimi-k2",
        P.VIBE_CLI: "devstral-medium",
    }
)
EXTERNAL_CLIS: Final = (
    P.CLAUDE_CLI,
    P.CODEX_CLI,
    P.AGY_CLI,
    P.GROK_CLI,
    P.COPILOT_CLI,
    P.KIMI_CLI,
    P.VIBE_CLI,
)
"""Every external brain, by name: Claude, Codex, Gemini (agy), Grok, Copilot, Kimi, Mistral."""
CAUSES: Final = (S.QUOTA, S.SIGN_IN_NEEDED, S.ERROR, S.DISABLED, S.NOT_INSTALLED)
ECHO: Final = '{"echo":"aal-echo","ok":true}'
ECHO_SHA: Final = hashlib.sha256(ECHO.encode("utf-8")).hexdigest()
PROMPT_SHA: Final = hashlib.sha256(b"aal canary prompt").hexdigest()
ZERO_SHA: Final = "0" * 64
ONE_SHA: Final = "1" * 64
ALL: Final = frozenset(ProviderId)
"""The caller's claim that every provider is routable: the journal alone then decides."""

type Ready = Mapping[ProviderId, tuple[int, int | None]]


# --- the kernel: rows, views and refusals ---------------------------------------------------------


def held(*providers: ProviderId, at: int = T0) -> dict[ProviderId, tuple[int, int | None]]:
    """Each provider READY for exactly the hold at ``at``, its span opened by a canary."""
    return dict.fromkeys(providers, (at - HOLD_NS, at - HOLD_NS - NS))


def rows(k: ModuleType, ready: Ready) -> tuple[Any, ...]:
    """One row per ProviderId, in its order: READY as ``ready`` says, every other one not."""
    return tuple(
        k.ProviderReadiness(
            provider,
            ready=True,
            ready_since_utc_ns=ready[provider][0],
            canary_ok_utc_ns=ready[provider][1],
        )
        if provider in ready
        else k.ProviderReadiness(provider, ready=False)
        for provider in ProviderId
    )


def view(k: ModuleType, ready: Ready, *, at: int = T0, previous: Any = None) -> Any:
    return k.aal_view(rows(k, ready), previous=previous, as_of_utc_ns=at)


def refused(call: Callable[[], object]) -> str | None:
    """The code of the typed AAL refusal ``call`` raised (of any module's class), else None."""
    try:
        call()
    except ValueError as error:
        code = getattr(error, "code", None)
        if type(error).__name__ != "AvailabilityRefusedError" or not isinstance(code, str):
            raise
        return code
    return None


def refused_view(k: ModuleType, given: Any) -> str | None:
    return refused(lambda: k.aal_view(given, previous=None, as_of_utc_ns=T0))


# --- kernel controls, each with its named mutants -------------------------------------------------


def every_level_and_what_it_allows(k: ModuleType) -> bool:
    """GLOSSARY 2.4 row by row: the level, entries, management and the counted families."""
    expected = (
        ((), "AI_NONE", "GUARD_ONLY"),
        ((P.OLLAMA,), "AI_LOCAL_ONLY", "REDUCE_ONLY"),
        ((P.CLAUDE_CLI,), "AI_SINGLE", "FULL"),
        ((P.CLAUDE_CLI, P.OLLAMA), "AI_SINGLE", "FULL"),
        ((P.CLAUDE_CLI, P.CODEX_CLI), "AI_FULL", "FULL"),
    )
    checks: list[bool] = []
    for providers, level, management in expected:
        got = view(k, held(*providers))
        entries = level in {"AI_SINGLE", "AI_FULL"}
        families = frozenset(FAMILY_OF[provider] for provider in providers)
        checks.append(
            (got.level.value, got.management.value, got.entries_allowed, k.ai_available(got))
            == (level, management, entries, entries)
            and got.ready_families == families
            and got.as_of_utc_ns == T0
        )
    return all(checks)


def every_brain_counts_and_none_is_left_out(k: ModuleType) -> bool:
    """Each external brain alone is AI_SINGLE, any two AI_FULL; all of them hold every family."""
    checks: list[bool] = [
        {FAMILY_OF[provider] for provider in ProviderId} == set(ProviderFamily),
        tuple(
            provider
            for provider in ProviderId
            if provider not in API_KEY_PROVIDERS and FAMILY_OF[provider] is not F.LOCAL
        )
        == EXTERNAL_CLIS,
    ]
    for provider in EXTERNAL_CLIS:
        alone = view(k, held(provider))
        checks.append(
            alone.level.value == "AI_SINGLE" and alone.ready_families == {FAMILY_OF[provider]}
        )
    for first, second in itertools.combinations(EXTERNAL_CLIS, 2):
        checks.append(view(k, held(first, second)).level.value == "AI_FULL")
    everyone = view(k, held(*(p for p in ProviderId if p not in API_KEY_PROVIDERS)))
    checks.append(
        everyone.level.value == "AI_FULL" and everyone.ready_families == frozenset(ProviderFamily)
    )
    return all(checks)


def the_local_model_alone_is_local_only(k: ModuleType) -> bool:
    local = view(k, held(P.OLLAMA))
    with_claude = view(k, held(P.OLLAMA, P.CLAUDE_CLI))
    return bool(
        local.level.value == "AI_LOCAL_ONLY"
        and local.ready_families == {F.LOCAL}
        and k.ai_available(local) is False
        and with_claude.level.value == "AI_SINGLE"
        and with_claude.ready_families == {F.LOCAL, F.CLAUDE}
    )


def the_api_key_adapters_never_count(k: ModuleType) -> bool:
    only_api = view(k, held(*sorted(API_KEY_PROVIDERS)))
    mixed = view(k, held(P.CLAUDE_CLI, P.OPENAI_API))
    return bool(
        only_api.level.value == "AI_NONE"
        and only_api.ready_families == frozenset()
        and mixed.level.value == "AI_SINGLE"
        and mixed.ready_families == {F.CLAUDE}
    )


def a_downgrade_applies_at_once(k: ModuleType) -> bool:
    full = view(k, held(P.CLAUDE_CLI, P.CODEX_CLI))
    single = view(k, held(P.CLAUDE_CLI), at=T0 + NS, previous=full)
    nothing = view(k, {}, at=T0 + 2 * NS, previous=single)
    return bool(
        full.level.value == "AI_FULL"
        and single.level.value == "AI_SINGLE"
        and single.ready_families == {F.CLAUDE}
        and nothing.level.value == "AI_NONE"
        and nothing.management.value == "GUARD_ONLY"
    )


def a_rise_waits_for_the_hold(k: ModuleType) -> bool:
    """The default policy (300 s): one nanosecond short of the hold does not raise the level."""
    start = view(k, held(P.CLAUDE_CLI))
    fresh = held(P.CLAUDE_CLI) | {P.CODEX_CLI: (T0, T0 - NS)}
    early = view(k, fresh, at=T0 + HOLD_NS - 1, previous=start)
    on_time = view(k, fresh, at=T0 + HOLD_NS, previous=early)
    minute = k.aal_view(
        rows(k, fresh),
        previous=start,
        as_of_utc_ns=T0 + 60 * NS,
        policy=k.AalPolicy(recover_hold_s=60),
    )
    return bool(
        k.AalPolicy().recover_hold_s == 300
        and k.AalPolicy() == k.DEFAULT_AAL_POLICY
        and start.level.value == "AI_SINGLE"
        and early.level.value == "AI_SINGLE"
        and on_time.level.value == "AI_FULL"
        and minute.level.value == "AI_FULL"
    )


def a_rise_needs_the_canary_of_its_span(k: ModuleType) -> bool:
    """READY for ten holds but with no canary of its span: it never raises the level; a family
    the previous view already counted is carried without a new canary."""
    no_canary: dict[ProviderId, tuple[int, int | None]] = {P.CODEX_CLI: (T0 - 10 * HOLD_NS, None)}
    first = view(k, no_canary)
    start = view(k, held(P.CLAUDE_CLI))
    later = view(k, held(P.CLAUDE_CLI) | no_canary, at=T0 + NS, previous=start)
    both = view(k, held(P.CLAUDE_CLI, P.CODEX_CLI))
    carried = view(k, held(P.CLAUDE_CLI) | no_canary, at=T0 + NS, previous=both)
    return bool(
        first.level.value == "AI_NONE"
        and later.level.value == "AI_SINGLE"
        and later.ready_families == {F.CLAUDE}
        and carried.level.value == "AI_FULL"
    )


def an_outage_between_two_views_restarts_the_hold(k: ModuleType) -> bool:
    """Codex left READY and came back between two views: it is not carried, it waits."""
    both = view(k, held(P.CLAUDE_CLI, P.CODEX_CLI))
    back = held(P.CLAUDE_CLI) | {P.CODEX_CLI: (T0 + 10 * NS, T0 + 9 * NS)}
    missed = view(k, back, at=T0 + 20 * NS, previous=both)
    again = view(k, back, at=T0 + 10 * NS + HOLD_NS, previous=missed)
    return bool(missed.level.value == "AI_SINGLE" and again.level.value == "AI_FULL")


def the_order_of_rows_does_not_matter_and_a_provider_is_given_once(k: ModuleType) -> bool:
    ready = held(P.CLAUDE_CLI, P.OLLAMA) | {P.CODEX_CLI: (T0 - NS, T0 - 2 * NS)}
    base = rows(k, ready)
    orders = (
        base,
        tuple(reversed(base)),
        base[5:] + base[:5],
        tuple(sorted(base, key=lambda row: row.provider_id.value)),
    )
    views = {k.aal_view(list(order), previous=None, as_of_utc_ns=T0) for order in orders}
    twice = k.ProviderReadiness(P.CLAUDE_CLI, ready=False)
    codes = {refused_view(k, (*base, twice)), refused_view(k, (twice, *base))}
    return bool(
        len(views) == 1
        and next(iter(views)).level.value == "AI_SINGLE"
        and codes == {"AAL_READINESS_INCOMPLETE"}
    )


def every_provider_must_be_given(k: ModuleType) -> bool:
    full = rows(k, held(P.CLAUDE_CLI))
    codes = {
        refused_view(k, tuple(row for row in full if row.provider_id is not missing))
        for missing in (P.KIMI_CLI, P.OLLAMA, P.CLAUDE_CLI)
    }
    return codes == {"AAL_READINESS_INCOMPLETE"}


def a_time_after_as_of_is_refused(k: ModuleType) -> bool:
    codes = (
        refused_view(k, rows(k, {P.CLAUDE_CLI: (T0 + 1, None)})),
        refused_view(k, rows(k, {P.CLAUDE_CLI: (T0 - HOLD_NS, T0 + 1)})),
    )
    return codes == ("AAL_READINESS_FUTURE", "AAL_READINESS_FUTURE")


def a_previous_view_after_as_of_is_refused(k: ModuleType) -> bool:
    later = view(k, held(P.CLAUDE_CLI), at=T0 + NS)
    return refused(lambda: view(k, held(P.CLAUDE_CLI), previous=later)) == "AAL_TIME_BACKWARDS"


def ai_available_is_true_exactly_for_single_and_full(k: ModuleType) -> bool:
    families = {
        "AI_NONE": frozenset(),
        "AI_LOCAL_ONLY": frozenset({F.LOCAL}),
        "AI_SINGLE": frozenset({F.KIMI}),
        "AI_FULL": frozenset({F.GROK, F.MISTRAL}),
    }
    views = {name: k.AalView.of(value, as_of_utc_ns=T0) for name, value in families.items()}
    return bool(
        all(views[name].level.value == name for name in families)
        and {name: k.ai_available(value) for name, value in views.items()}
        == {"AI_NONE": False, "AI_LOCAL_ONLY": False, "AI_SINGLE": True, "AI_FULL": True}
    )


def ai_available_refuses_a_malformed_view(k: ModuleType) -> bool:
    tampered = k.AalView.of(frozenset(), as_of_utc_ns=T0)
    object.__setattr__(tampered, "level", k.AalLevel.AI_FULL)
    loose = k.AalView.of(frozenset(), as_of_utc_ns=T0)
    object.__setattr__(loose, "entries_allowed", not loose.entries_allowed)
    codes = (
        refused(lambda: k.ai_available(tampered)),
        refused(lambda: k.ai_available(loose)),
        refused(lambda: k.ai_available("AI_FULL")),
        refused(lambda: k.ai_available(None)),
        refused(
            lambda: k.AalView(
                level=k.AalLevel.AI_FULL,
                ready_families=frozenset(),
                entries_allowed=True,
                management=k.AalManagement.FULL,
                as_of_utc_ns=T0,
            )
        ),
    )
    return codes == ("AAL_VIEW_REFUSED",) * 5


def malformed_rows_and_settings_are_refused(k: ModuleType) -> bool:
    claude = P.CLAUDE_CLI
    empty = rows(k, {})
    readiness = (
        refused(lambda: k.ProviderReadiness(claude, ready=1, ready_since_utc_ns=T0)),
        refused(lambda: k.ProviderReadiness(claude, ready=True)),
        refused(lambda: k.ProviderReadiness(claude, ready=False, canary_ok_utc_ns=T0)),
        refused(lambda: k.ProviderReadiness("claude_cli", ready=False)),
        refused(lambda: k.ProviderReadiness(claude, ready=True, ready_since_utc_ns=True)),
    )
    settings = (
        refused(lambda: k.AalPolicy(recover_hold_s=True)),
        refused(lambda: k.AalPolicy(recover_hold_s=-1)),
        refused(lambda: k.AalPolicy(recover_hold_s=k.MAX_RECOVER_HOLD_S + 1)),
        refused(lambda: k.aal_view(empty, previous=None, as_of_utc_ns=T0, policy="300")),
    )
    calls = (
        refused(lambda: k.aal_view(set(empty), previous=None, as_of_utc_ns=T0)),
        refused(lambda: k.aal_view(empty, previous=None, as_of_utc_ns=-1)),
        refused(lambda: k.aal_view(empty, previous=None, as_of_utc_ns=float(T0))),
        refused(lambda: k.aal_view(empty, previous="AI_FULL", as_of_utc_ns=T0)),
    )
    return (
        readiness == ("AAL_READINESS_REFUSED",) * 5
        and settings == ("AAL_POLICY_REFUSED",) * 4
        and calls
        == ("AAL_READINESS_REFUSED", "AAL_TIME_REFUSED", "AAL_TIME_REFUSED", "AAL_VIEW_REFUSED")
    )


def ready_is_exactly_a_connected_tile(k: ModuleType) -> bool:
    """OK and OK_WARN are READY (M§80 Connected); every other book state is not."""
    return bool(
        {S.OK, S.OK_WARN} == k.READY_STATES
        and all(
            (BOOK_DISPLAY[state] is ProviderDisplay.CONNECTED) == (state in k.READY_STATES)
            for state in ProviderBookState
        )
    )


# --- the cross-check with the discussion engine ---------------------------------------------------


def _episode() -> Episode:
    members = (P.CLAUDE_CLI, P.AGY_CLI)
    entries = [forecast(provider, probs(6, 2, 2)) for provider in members]
    pooled = pool(entries, equal_weights(*members), CLIM, W_CLIM, subject=SUBJECT)
    counters = DebateCounters(now_ms=AS_OF_MS, started_today=0)
    verdict = candidate_gate(pooled, VerdictStatus.PASS, PackSession.CONTINUOUS, counters)
    assert isinstance(verdict, Candidate)
    return Episode(CYCLE, verdict, pooled, None, AS_OF_MS + 900 * SECOND_MS)


EPISODE: Final = _episode()
NOW_MS: Final = AS_OF_MS + 400 * SECOND_MS
STILL: Final = Marks(Decimal(67000), Decimal(67000), Decimal("0.004"))


def seat_states(aal: Any) -> dict[ProviderId, SeatState]:
    """The routing states of the same view: a provider is READY when its family counts."""
    return {
        provider: SeatState(
            ready=provider not in API_KEY_PROVIDERS and FAMILY_OF[provider] in aal.ready_families
        )
        for provider in ProviderId
    }


def the_discussion_ends_ai_unavailable_exactly_when_ai_is_not_available(k: ModuleType) -> bool:
    """No decision is invented: under AI_NONE and AI_LOCAL_ONLY the engine calls no brain and ends
    NO_DECISION AI_UNAVAILABLE; under AI_FULL it seats BULL and BEAR."""
    checks: list[bool] = []
    cases = (
        ((), "AI_NONE"),
        ((P.OLLAMA,), "AI_LOCAL_ONLY"),
        ((P.CLAUDE_CLI, P.CODEX_CLI), "AI_FULL"),
    )
    for providers, level in cases:
        aal = view(k, held(*providers))
        result = step(
            EPISODE,
            routing=DEFAULT_ROUTING,
            states=seat_states(aal),
            calls=(),
            answers=(),
            now_ms=NOW_MS,
            marks=STILL,
        )
        unavailable = (
            isinstance(result, Ended)
            and result.outcome.kind is OutcomeKind.NO_DECISION
            and result.outcome.reason is NoDecisionReason.AI_UNAVAILABLE
        )
        seated = isinstance(result, Pending) and {order.call.role for order in result.orders} == {
            Role.BULL,
            Role.BEAR,
        }
        checks.append(
            aal.level.value == level
            and k.ai_available(aal) is (not unavailable)
            and seated is (not unavailable)
        )
    return all(checks)


# --- the owner: a real journal with the records the runtime and BrainAdmin write ------------------


def probe_dispatch(
    provider: ProviderId,
    account: str,
    model: str,
    at_ns: int,
    serial: int,
    context: tuple[str, int],
) -> AiDispatchRecord:
    """The PROBE dispatch of one canary, as ``BrainRuntime._prepare`` builds it (synthetic): its
    ``context`` is a record hash and its generation, as ``_probe_context`` gives them, and its
    ``context_ref`` is ``"core:"`` and the first 59 characters of that hash."""
    cycle = cycle_id_of(serial)
    anchor, generation = context
    digest_text = f"{provider.value}:{account}:{anchor}:{generation}"
    return AiDispatchRecord(
        at_utc_ns=at_ns,
        request_id=request_id_of(cycle, Role.FORECASTER, provider, 0),
        cycle_id=cycle,
        episode_id=None,
        symbol=None,
        provider_id=provider,
        account_id=account,
        model_id=model,
        role=Role.FORECASTER,
        purpose=CallPurpose.PROBE,
        round_no=0,
        attempt=0,
        output_schema_id=CANARY_SCHEMA_ID,
        pack_sha256=None,
        pack_ref=None,
        prompt_sha256=PROMPT_SHA,
        charter_sha256=None,
        context_ref="core:" + anchor[:59],
        context_generation=generation,
        context_sha256=hashlib.sha256(digest_text.encode("utf-8")).hexdigest(),
        deadline_utc_ns=at_ns + 60 * NS,
    )


def probe_call(
    provider: ProviderId, account: str, model: str, at_ns: int, serial: int, deadline_ns: int
) -> AiCallRecord:
    """The PROBE call record of one passed canary, as the runtime journals it (synthetic): the
    request and the deadline of the dispatch it answers (``probe_dispatch``, same ``serial``)."""
    cycle = cycle_id_of(serial)
    request = request_id_of(cycle, Role.FORECASTER, provider, 0)
    result = BrainCallResult(
        request_id=request,
        outcome=CallOutcome.OK,
        reason=None,
        detail_code=None,
        provider_id=provider,
        account_id=account,
        model=model,
        model_reported=None,
        cli_version="1.0.0",
        output_json=ECHO,
        output_sha256=ECHO_SHA,
        started_utc_ns=at_ns - 2 * NS,
        received_utc_ns=at_ns - NS,
        latency_ms=1_000,
        usage=CallUsage(
            input_tokens=None,
            cached_input_tokens=None,
            output_tokens=None,
            reasoning_tokens=None,
            cost_usd_estimate=None,
        ),
        exit_code=0,
        signal=None,
        stderr_sha256=None,
        quota_until_utc_ns=None,
        lockdown_ok=True,
    )
    return AiCallRecord(
        at_utc_ns=at_ns,
        request_id=request,
        cycle_id=cycle,
        episode_id=None,
        symbol=None,
        role=Role.FORECASTER,
        purpose=CallPurpose.PROBE,
        round_no=0,
        attempt=0,
        output_schema_id=CANARY_SCHEMA_ID,
        pack_sha256=None,
        pack_ref=None,
        prompt_sha256=PROMPT_SHA,
        deadline_utc_ns=deadline_ns,
        result=result,
        check=CheckStatus.NOT_CHECKED,
        check_reason=None,
        check_message=None,
    )


@dataclass
class Brains:
    """A real journal and its clock, written as the runtime and BrainAdmin write it."""

    journal: BrainJournal
    clock: ManualClock
    serials: Iterator[int]

    def tick(self, ns: int = NS) -> None:
        self.clock.advance_ns(ns)

    def admin(
        self,
        verb: AdminVerb,
        provider: ProviderId | None,
        account: str | None,
        reason: SwitchReason | None = None,
        terms: TermsStatus | None = None,
    ) -> None:
        self.journal.append(
            BrainAdminRecord(
                at_utc_ns=self.clock.now_utc_ns(),
                verb=verb,
                actor="HUMAN",
                device_id="aal-scenarios",
                provider_id=provider,
                account_id=account,
                before_sha256=ZERO_SHA,
                after_sha256=ONE_SHA,
                terms_status=terms,
                switch_reason=reason,
                code_chars=None,
            )
        )
        self.tick()

    def enable(self, provider: ProviderId, account: str = ACCOUNT_A) -> None:
        """brain.provider.enable as BrainAdmin journals it: the provider, the account in effect
        and its terms chip (``_enable_terms``); synthetic, and the config's never-true rows stay
        BrainAdmin's gate, not the owner's."""
        self.admin(AdminVerb.PROVIDER_ENABLE, provider, account, terms=TermsStatus.ALLOWED)

    def disable(self, provider: ProviderId | None) -> None:
        """brain.provider.disable as BrainAdmin journals it: no account, no terms, no book row.
        None names no provider (no writer makes one; the owner must still fail closed)."""
        self.admin(AdminVerb.PROVIDER_DISABLE, provider, None)

    def last(self, provider: ProviderId, account: str | None) -> ProviderBookState | None:
        state: ProviderBookState | None = None
        for entry in self.journal.replay():
            record = entry.record
            if isinstance(record, ProviderStateRecord) and (
                record.provider_id,
                record.account_id,
            ) == (provider, account):
                state = record.state
        return state

    def move(self, provider: ProviderId, account: str | None, state: ProviderBookState) -> None:
        """One native transition of ``(provider, account)`` (account None: provider-wide)."""
        now = self.clock.now_utc_ns()
        self.journal.append(
            ProviderStateRecord(
                at_utc_ns=now,
                provider_id=provider,
                account_id=account,
                previous=self.last(provider, account),
                state=state,
                until_utc_ns=now + HOLD_NS if state is S.ERROR else None,
                disabled_reason=DisabledReason.USER if state is S.DISABLED else None,
                cause=None,
                consecutive_faults=0,
            )
        )
        self.tick()

    def context(self, provider: ProviderId, account: str) -> tuple[str, int]:
        """The context ``BrainRuntime._probe_context`` gives a canary now, read from the real
        ``AccountBook`` of this journal: the activation in effect when ``account`` is the account
        in effect, else the account's brain.account.add at generation 0."""
        from trader.agent.brain.accounts import AccountBook  # noqa: PLC0415 - Linux only (fcntl).

        book = AccountBook.of(self.journal)
        current = book.current(provider, self.clock.now_utc_ns())
        if current is not None and current.account_id == account:
            return current.record_hash, current.generation
        row = book.account(provider, account)
        assert row is not None, "a canary needs an added account"
        assert row.removed_utc_ns is None, "a removed account is not canaried"
        return row.added_hash, 0

    def in_effect(self, provider: ProviderId) -> tuple[str | None, str | None]:
        """The account in effect now and the account of a switch C13 still defers (the real
        ``AccountBook``): the scenario's precondition, measured."""
        from trader.agent.brain.accounts import AccountBook  # noqa: PLC0415 - Linux only (fcntl).

        book = AccountBook.of(self.journal)
        now = self.clock.now_utc_ns()
        current, waiting = book.current(provider, now), book.waiting(provider, now)
        return (
            None if current is None else current.account_id,
            None if waiting is None else waiting.account_id,
        )

    def dispatched(self) -> AiDispatchRecord:
        """The last dispatch in the journal (the one ``canary`` wrote last)."""
        last: AiDispatchRecord | None = None
        for entry in self.journal.replay():
            if isinstance(entry.record, AiDispatchRecord):
                last = entry.record
        assert last is not None, "no dispatch yet"
        return last

    def canary(
        self,
        provider: ProviderId,
        account: str = ACCOUNT_A,
        model: str | None = None,
        *,
        verdict_after_ns: int = 0,
    ) -> int:
        """A passed canary as the runtime journals it: the PROBE dispatch in the context
        ``_probe_context`` gives (``context``), CHECKING unless already, the PROBE call, and the
        transition to OK ``verdict_after_ns`` later (0: at once, as ``receive`` and ``_probe``
        write it). Returns the canary answer's receive time."""
        model_id = model or MODEL_OF[provider]
        serial = next(self.serials)
        dispatch = probe_dispatch(
            provider,
            account,
            model_id,
            self.clock.now_utc_ns(),
            serial,
            self.context(provider, account),
        )
        self.journal.append(dispatch)
        self.tick(2 * NS)  # the answer starts after the dispatch (BrainRuntime.receive)
        if self.last(provider, account) is not S.CHECKING:
            self.move(provider, account, S.CHECKING)
        call = probe_call(
            provider, account, model_id, self.clock.now_utc_ns(), serial, dispatch.deadline_utc_ns
        )
        self.journal.append(call)
        self.tick(verdict_after_ns)
        self.move(provider, account, S.OK)
        return call.result.received_utc_ns

    def connect(
        self,
        provider: ProviderId,
        account: str = ACCOUNT_A,
        model: str | None = None,
        *,
        enable: bool = True,
    ) -> int:
        """Add and activate the account, enable the provider (BrainAdmin enables only with an
        account in effect), then pass its canary (the receive time is returned)."""
        self.admin(AdminVerb.ACCOUNT_ADD, provider, account)
        self.admin(AdminVerb.ACCOUNT_ACTIVATE, provider, account, SwitchReason.OTHER)
        if enable:
            self.enable(provider, account)
        return self.canary(provider, account, model)

    def owner(self, module: ModuleType) -> Any:
        return module.AvailabilityBook(self.journal, self.clock)


@contextmanager
def brains(directory: Path) -> Iterator[Brains]:
    """A fresh private journal directory, a manual clock at T0 and the real journal owner."""
    from trader.agent.brain.journal import BrainJournal  # noqa: PLC0415 - Linux only (fcntl).
    from trader.agent.brain.providers_state import provider_state_digest  # noqa: PLC0415

    directory.mkdir(mode=0o700)
    clock = ManualClock(T0)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        yield Brains(journal, clock, itertools.count(1))


def ready_row(owner: Any, provider: ProviderId) -> Any:
    return {row.provider_id: row for row in owner.readiness(routable=ALL)}[provider]


# --- owner controls, each with its named mutants --------------------------------------------------


def every_brain_is_read_and_all_of_them_make_ai_full(o: ModuleType, directory: Path) -> bool:
    with brains(directory / "journal") as b:
        received = {p: b.connect(p) for p in ProviderId if p not in API_KEY_PROVIDERS}
        b.tick(HOLD_NS)
        owner = b.owner(o)
        found = owner.readiness(routable=ALL)
        expected = tuple(
            (p, True, received[p]) if p in received else (p, False, None) for p in ProviderId
        )
        listed = tuple((row.provider_id, row.ready, row.canary_ok_utc_ns) for row in found)
        aal = owner.view(routable=ALL)
    return bool(
        listed == expected
        and aal.level is AalLevel.AI_FULL
        and aal.ready_families == frozenset(ProviderFamily)
    )


def each_downgrade_cause_applies_at_once(o: ModuleType, directory: Path) -> bool:
    checks: list[bool] = []
    with brains(directory / "journal") as b:
        b.connect(P.CLAUDE_CLI)
        b.connect(P.CODEX_CLI)
        b.tick(HOLD_NS)
        owner = b.owner(o)
        previous = owner.view(routable=ALL)
        checks.append(previous.level is AalLevel.AI_FULL)
        for cause in CAUSES:
            b.move(P.CODEX_CLI, ACCOUNT_A, cause)
            down = owner.view(previous, routable=ALL)
            checks.append(down.level is AalLevel.AI_SINGLE and down.ready_families == {F.CLAUDE})
            b.canary(P.CODEX_CLI)
            b.tick(HOLD_NS)
            previous = owner.view(down, routable=ALL)
            checks.append(previous.level is AalLevel.AI_FULL)
    return all(checks)


def a_rise_waits_for_the_hold_and_needs_its_own_canary(o: ModuleType, directory: Path) -> bool:
    levels: list[AalLevel] = []
    with brains(directory / "journal") as b:
        b.connect(P.CLAUDE_CLI)
        b.connect(P.CODEX_CLI)
        b.tick(HOLD_NS)
        owner = b.owner(o)
        aal = owner.view(routable=ALL)
        levels.append(aal.level)
        b.move(P.CODEX_CLI, ACCOUNT_A, S.QUOTA)
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
        b.canary(P.CODEX_CLI)  # OK at t; the clock is now t + 1 s
        b.tick(HOLD_NS - 2 * NS)
        aal = owner.view(aal, routable=ALL)  # one second short of the hold
        levels.append(aal.level)
        b.tick(NS)
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
        b.move(P.CODEX_CLI, ACCOUNT_A, S.QUOTA)
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
        b.move(P.CODEX_CLI, ACCOUNT_A, S.CHECKING)
        b.move(P.CODEX_CLI, ACCOUNT_A, S.OK)  # READY again with no canary of this span
        b.tick(2 * HOLD_NS)
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
        row = ready_row(owner, P.CODEX_CLI)
    single, full = AalLevel.AI_SINGLE, AalLevel.AI_FULL
    return bool(
        levels == [full, single, single, full, single, single]
        and row.ready is True
        and row.canary_ok_utc_ns is None
    )


def the_local_model_alone_is_local_only_qwen_or_llama(o: ModuleType, directory: Path) -> bool:
    checks: list[bool] = []
    for name, model in (("qwen", QWEN), ("llama", LLAMA)):
        with brains(directory / name) as b:
            received = b.connect(P.OLLAMA, model=model)
            b.tick(HOLD_NS)
            owner = b.owner(o)
            aal = owner.view(routable=ALL)
            row = ready_row(owner, P.OLLAMA)
        checks.append(
            aal.level is AalLevel.AI_LOCAL_ONLY
            and aal.ready_families == {F.LOCAL}
            and aal.entries_allowed is False
            and aal.management is AalManagement.REDUCE_ONLY
            and brain_availability.ai_available(aal) is False
            and row.canary_ok_utc_ns == received
        )
    return all(checks)


def the_active_account_decides_and_two_accounts_are_one_family(
    o: ModuleType, directory: Path
) -> bool:
    """Two READY accounts of Claude are one family, and only the account in effect counts. B is
    added and canaried while A is in effect, so in its own context at generation 0
    (``_probe_context``). After the C13 switch to B its READY run and canary predate the switch:
    the switch, one second after the last view, is not carried, B waits for a canary of the new
    activation and the full hold, and a removed account never counts."""
    levels: list[AalLevel] = []
    with brains(directory / "journal") as b:
        b.connect(P.CLAUDE_CLI, ACCOUNT_A)
        b.admin(AdminVerb.ACCOUNT_ADD, P.CLAUDE_CLI, ACCOUNT_B)
        b.canary(P.CLAUDE_CLI, ACCOUNT_B)  # B is not in effect: generation 0
        added = b.dispatched().context_generation
        b.tick(HOLD_NS)
        owner = b.owner(o)
        aal = owner.view(routable=ALL)  # two READY accounts of Claude: one family
        levels.append(aal.level)
        families = aal.ready_families
        b.move(P.CLAUDE_CLI, ACCOUNT_A, S.QUOTA)
        aal = owner.view(aal, routable=ALL)  # the account in effect is down; B is not in effect
        levels.append(aal.level)
        b.canary(P.CLAUDE_CLI, ACCOUNT_A)
        b.tick(HOLD_NS)
        aal = owner.view(aal, routable=ALL)  # A is back with a canary and the hold
        levels.append(aal.level)
        # The switch comes one second after that view: carry rule (b) compares B's span start (the
        # switch time) with the previous view's time, and an equal time would carry the family.
        b.tick()
        # BLOCKED takes effect at once and is exempt from the 24 h minimum (BrainAdmin._activate).
        b.admin(AdminVerb.ACCOUNT_ACTIVATE, P.CLAUDE_CLI, ACCOUNT_B, SwitchReason.BLOCKED)
        switched = b.in_effect(P.CLAUDE_CLI)
        aal = owner.view(aal, routable=ALL)  # B is in effect since the switch: not carried
        levels.append(aal.level)
        b.tick(HOLD_NS)
        aal = owner.view(aal, routable=ALL)  # the full hold, but no canary after the switch
        levels.append(aal.level)
        stale = ready_row(owner, P.CLAUDE_CLI)
        received = b.canary(P.CLAUDE_CLI, ACCOUNT_B)  # in the new activation's context
        current = b.dispatched().context_generation
        b.tick(HOLD_NS)
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
        fresh = ready_row(owner, P.CLAUDE_CLI)
        b.admin(AdminVerb.ACCOUNT_REMOVE, P.CLAUDE_CLI, ACCOUNT_B)
        aal = owner.view(aal, routable=ALL)  # a removed account never counts
        levels.append(aal.level)
    none, single = AalLevel.AI_NONE, AalLevel.AI_SINGLE
    return bool(
        levels == [single, none, single, none, none, single, none]
        and families == {F.CLAUDE}
        and (added, current, switched) == (0, 2, (ACCOUNT_B, None))
        and (stale.ready, stale.canary_ok_utc_ns) == (True, None)
        and fresh.canary_ok_utc_ns == received
    )


def a_canary_counts_only_in_the_context_of_the_activation_in_effect(
    o: ModuleType, directory: Path
) -> bool:
    """C13 defers a chosen switch while the account in effect is in QUOTA. B, not in effect yet,
    is canaried again in its own context (generation 0) after the switch record; once the switch
    takes effect that canary opens B's READY run but is not its canary. Switched away to A and
    back, B's canary of the earlier activation does not count either: each activation needs its
    own canary and the full hold."""
    from trader.agent.brain.accounts import SWITCH_MIN_NS  # noqa: PLC0415 - Linux only (fcntl).

    levels: list[AalLevel] = []
    with brains(directory / "journal") as b:
        b.connect(P.CLAUDE_CLI, ACCOUNT_A)
        b.admin(AdminVerb.ACCOUNT_ADD, P.CLAUDE_CLI, ACCOUNT_B)
        b.canary(P.CLAUDE_CLI, ACCOUNT_B)  # generation 0
        b.tick(HOLD_NS)
        owner = b.owner(o)
        aal = owner.view(routable=ALL)
        levels.append(aal.level)
        b.tick(SWITCH_MIN_NS)  # a chosen switch comes at least 24 h after the last one
        b.move(P.CLAUDE_CLI, ACCOUNT_A, S.QUOTA)  # no end time: parked until a transition
        b.admin(AdminVerb.ACCOUNT_ACTIVATE, P.CLAUDE_CLI, ACCOUNT_B, SwitchReason.OTHER)
        deferred = b.in_effect(P.CLAUDE_CLI)
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
        b.canary(P.CLAUDE_CLI, ACCOUNT_B)  # B is still not in effect: generation 0 again
        late = b.dispatched().context_generation
        b.move(P.CLAUDE_CLI, ACCOUNT_A, S.CHECKING)  # A leaves QUOTA: the switch takes effect
        effective = b.in_effect(P.CLAUDE_CLI)
        b.tick(HOLD_NS)
        aal = owner.view(aal, routable=ALL)  # B's run began after the switch, at generation 0
        levels.append(aal.level)
        late_row = ready_row(owner, P.CLAUDE_CLI)
        b.canary(P.CLAUDE_CLI, ACCOUNT_B)  # in the activation's context
        second = b.dispatched().context_generation
        b.tick(HOLD_NS)
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
        b.canary(P.CLAUDE_CLI, ACCOUNT_A)  # A is not in effect: generation 0
        b.admin(AdminVerb.ACCOUNT_ACTIVATE, P.CLAUDE_CLI, ACCOUNT_A, SwitchReason.BLOCKED)
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
        b.admin(AdminVerb.ACCOUNT_ACTIVATE, P.CLAUDE_CLI, ACCOUNT_B, SwitchReason.BLOCKED)
        b.tick(HOLD_NS)
        aal = owner.view(aal, routable=ALL)  # B again: its canary is of the earlier activation
        levels.append(aal.level)
        earlier = ready_row(owner, P.CLAUDE_CLI)
        received = b.canary(P.CLAUDE_CLI, ACCOUNT_B)
        fourth = b.dispatched().context_generation
        b.tick(HOLD_NS)
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
        row = ready_row(owner, P.CLAUDE_CLI)
    none, single = AalLevel.AI_NONE, AalLevel.AI_SINGLE
    return bool(
        levels == [single, none, none, single, none, none, single]
        and (deferred, effective) == ((ACCOUNT_A, ACCOUNT_B), (ACCOUNT_B, None))
        and (late, second, fourth) == (0, 2, 4)
        and (late_row.ready, late_row.canary_ok_utc_ns) == (True, None)
        and (earlier.ready, earlier.canary_ok_utc_ns) == (True, None)
        and row.canary_ok_utc_ns == received
    )


def missing_keyword(call: Callable[[], object]) -> bool:
    """True when ``call`` fails because a required argument is missing (a TypeError)."""
    try:
        call()
    except TypeError:
        return True
    return False


def the_routable_set_is_required_and_only_takes_away(o: ModuleType, directory: Path) -> bool:
    """No routable set is never 'every provider': it is refused, and omitting it is an error."""
    with brains(directory / "journal") as b:
        b.connect(P.CLAUDE_CLI)
        b.connect(P.CODEX_CLI)
        b.tick(HOLD_NS)
        owner = b.owner(o)
        given: tuple[frozenset[ProviderId], ...] = (ALL, frozenset({P.CLAUDE_CLI}), frozenset())
        levels = tuple(owner.view(routable=routable).level for routable in given)
        codes = (
            refused(lambda: owner.view(routable=None)),
            refused(lambda: owner.readiness(routable=None)),
        )
        missing = (missing_keyword(owner.view), missing_keyword(owner.readiness))
    full, single = AalLevel.AI_FULL, AalLevel.AI_SINGLE
    return bool(
        levels == (full, single, AalLevel.AI_NONE)
        and codes == ("AAL_ROUTABLE_REFUSED",) * 2
        and missing == (True, True)
    )


def the_users_disable_applies_at_once_and_a_re_enable_needs_its_own_canary(
    o: ModuleType, directory: Path
) -> bool:
    """brain.provider.disable writes no book row, only its BRAIN_ADMIN record: Codex goes at once.
    A provider the user never enabled does not count; a re-enable starts a new span that needs a
    canary after it and the hold, also when the disable and the enable fall between two views; a
    DISABLE that names no provider takes every provider away."""
    levels: list[AalLevel] = []
    with brains(directory / "journal") as b:
        b.connect(P.CLAUDE_CLI)
        b.connect(P.CODEX_CLI)
        b.connect(P.AGY_CLI, enable=False)  # OK in the book, never enabled by the user
        b.tick(HOLD_NS)
        owner = b.owner(o)
        aal = owner.view(routable=ALL)
        levels.append(aal.level)
        families = aal.ready_families
        b.disable(P.CODEX_CLI)
        aal = owner.view(aal, routable=ALL)  # the book still says OK
        levels.append(aal.level)
        off = ready_row(owner, P.CODEX_CLI)
        b.enable(P.CODEX_CLI)
        enabled_at = b.clock.now_utc_ns() - NS  # the record's time; admin() ticks after it
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
        b.tick(2 * HOLD_NS)
        aal = owner.view(aal, routable=ALL)  # two holds, but no canary after the enable
        levels.append(aal.level)
        back = ready_row(owner, P.CODEX_CLI)
        b.canary(P.CODEX_CLI)
        b.tick(HOLD_NS)
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
        b.disable(P.CODEX_CLI)
        b.enable(P.CODEX_CLI)
        aal = owner.view(aal, routable=ALL)  # off and on again between two views
        levels.append(aal.level)
        b.disable(None)
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
    full, single, none = AalLevel.AI_FULL, AalLevel.AI_SINGLE, AalLevel.AI_NONE
    return bool(
        levels == [full, single, single, single, full, single, none]
        and families == {F.CLAUDE, FAMILY_OF[P.CODEX_CLI]}
        and off.ready is False
        and (back.ready, back.ready_since_utc_ns, back.canary_ok_utc_ns) == (True, enabled_at, None)
    )


def the_owner_needs_the_real_journal(o: ModuleType, directory: Path) -> bool:
    from trader.agent.brain.journal import BrainJournal  # noqa: PLC0415 - Linux only (fcntl).

    class Borrowed(BrainJournal):
        """A subclass is not Core's journal."""

    with brains(directory / "journal") as b:
        codes = (
            refused(lambda: o.AvailabilityBook(object(), b.clock)),
            refused(lambda: o.AvailabilityBook(Borrowed.__new__(Borrowed), b.clock)),
            refused(lambda: o.AvailabilityBook(b.journal, b.clock, policy=300)),
        )
        built = type(o.AvailabilityBook(b.journal, b.clock)).__name__
    return codes == ("AAL_OWNER_REQUIRED",) * 3 and built == "AvailabilityBook"


def a_provider_wide_row_that_is_not_ready_blocks(o: ModuleType, directory: Path) -> bool:
    """A provider-wide row that is not READY takes the provider away at once. A provider-wide
    reopen opens a new span: the account's canary predates it, so the provider never rises
    until a canary after the reopen and the full hold."""
    levels: list[AalLevel] = []
    with brains(directory / "journal") as b:
        b.connect(P.CLAUDE_CLI)
        b.connect(P.CODEX_CLI)
        b.tick(HOLD_NS)
        owner = b.owner(o)
        aal = owner.view(routable=ALL)
        levels.append(aal.level)
        b.move(P.CODEX_CLI, None, S.DISABLED)
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
        b.move(P.CODEX_CLI, None, S.OK)
        aal = owner.view(aal, routable=ALL)  # READY again provider-wide: the hold starts there
        levels.append(aal.level)
        b.tick(2 * HOLD_NS)
        aal = owner.view(aal, routable=ALL)  # two holds, but no canary after the reopen
        levels.append(aal.level)
        reopened = ready_row(owner, P.CODEX_CLI)
        received = b.canary(P.CODEX_CLI)
        b.tick(HOLD_NS)
        aal = owner.view(aal, routable=ALL)
        levels.append(aal.level)
        row = ready_row(owner, P.CODEX_CLI)
    full, single = AalLevel.AI_FULL, AalLevel.AI_SINGLE
    return bool(
        levels == [full, single, single, single, full]
        and (reopened.ready, reopened.canary_ok_utc_ns) == (True, None)
        and row.canary_ok_utc_ns == received
    )


def a_day_roll_between_the_canary_and_its_verdict_keeps_the_canary(
    o: ModuleType, directory: Path
) -> bool:
    """The canary's answer arrives just before a UTC midnight and its verdict just after: the
    journal writes the day's CHECKPOINT and the new day's DAY_ANCHOR between the PROBE call and
    the transition to OK (``BrainJournal.append``, ``_day_for``). The canary still opens the span
    and Codex rises after the hold."""
    with brains(directory / "journal") as b:
        b.connect(P.CLAUDE_CLI)
        b.admin(AdminVerb.ACCOUNT_ADD, P.CODEX_CLI, ACCOUNT_A)
        b.admin(AdminVerb.ACCOUNT_ACTIVATE, P.CODEX_CLI, ACCOUNT_A, SwitchReason.OTHER)
        b.enable(P.CODEX_CLI)
        midnight = (b.clock.now_utc_ns() // DAY_NS + 1) * DAY_NS
        b.tick(midnight - b.clock.now_utc_ns() - 4 * NS)
        received = b.canary(P.CODEX_CLI, verdict_after_ns=2 * NS)
        kinds = tuple(entry.record.kind for entry in b.journal.replay()[-4:])
        owner = b.owner(o)
        start = owner.view(routable=ALL)
        row = ready_row(owner, P.CODEX_CLI)
        b.tick(HOLD_NS)
        aal = owner.view(start, routable=ALL)
    journaled = (
        RecordKind.AI_CALL,
        RecordKind.CHECKPOINT,
        RecordKind.DAY_ANCHOR,
        RecordKind.PROVIDER_STATE,
    )
    return bool(
        kinds == journaled
        and start.level is AalLevel.AI_SINGLE
        and row.canary_ok_utc_ns == received
        and aal.level is AalLevel.AI_FULL
    )


# --- the mutants ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Mutant:
    """One exact source replacement and the control it must turn RED."""

    name: str
    control: Callable[..., bool]
    old: str
    new: str


_EXTERNAL = "external = _families(families) - {ProviderFamily.LOCAL}"
_ELIGIBLE = "if as_of - since >= hold_ns and row.canary_ok_utc_ns is not None:"
_SINCE = "ready_since = max(opening.at_utc_ns, effective, provider_since, enabled_utc_ns)"
_OPENED = "position < max(wide_position, enable_position)"
_SWITCHED = "            or position < self._switched(activation)\n"
_CONTEXT = "            or canary.dispatch.context_ref != _context_ref(activation)\n"
_GENERATION = "            or canary.dispatch.context_generation <= 0\n"
_SKIP = "while before >= 0 and self._entries[before].record.kind in _JOURNAL_OWNED:"
_ROUTABLE_CHECK = "    if type(value) is not frozenset or any("

KERNEL_MUTANTS: Final = (
    Mutant(
        "one external family is AI_FULL",
        every_level_and_what_it_allows,
        "FULL_FAMILIES: Final = 2",
        "FULL_FAMILIES: Final = 1",
    ),
    Mutant(
        "local-only management is FULL",
        every_level_and_what_it_allows,
        "AalLevel.AI_LOCAL_ONLY: AalManagement.REDUCE_ONLY,",
        "AalLevel.AI_LOCAL_ONLY: AalManagement.FULL,",
    ),
    Mutant(
        "only the M5 example families (Claude, ChatGPT, Gemini) are external",
        every_brain_counts_and_none_is_left_out,
        _EXTERNAL,
        "external = _families(families) & "
        "{ProviderFamily.CLAUDE, ProviderFamily.CHATGPT, ProviderFamily.GEMINI}",
    ),
    Mutant(
        "the local family counts as external",
        the_local_model_alone_is_local_only,
        _EXTERNAL,
        "external = _families(families)",
    ),
    Mutant(
        "the local family counts as external, seen by the discussion engine",
        the_discussion_ends_ai_unavailable_exactly_when_ai_is_not_available,
        _EXTERNAL,
        "external = _families(families)",
    ),
    Mutant(
        "an API-key adapter counts",
        the_api_key_adapters_never_count,
        " or row.provider_id in API_KEY_PROVIDERS:",
        ":",
    ),
    Mutant(
        "the previous families are kept: a downgrade waits",
        a_downgrade_applies_at_once,
        "return AalView.of(families, as_of_utc_ns=as_of)",
        "return AalView.of(families | (previous.ready_families if previous else frozenset()), "
        "as_of_utc_ns=as_of)",
    ),
    Mutant(
        "a rise skips the hold",
        a_rise_waits_for_the_hold,
        _ELIGIBLE,
        "if row.canary_ok_utc_ns is not None:",
    ),
    Mutant(
        "the default hold is 30 s",
        a_rise_waits_for_the_hold,
        "DEFAULT_RECOVER_HOLD_S: Final = 300",
        "DEFAULT_RECOVER_HOLD_S: Final = 30",
    ),
    Mutant(
        "a rise needs no canary",
        a_rise_needs_the_canary_of_its_span,
        _ELIGIBLE,
        "if as_of - since >= hold_ns:",
    ),
    Mutant(
        "an outage between two views is missed",
        an_outage_between_two_views_restarts_the_hold,
        "        and since <= previous.as_of_utc_ns\n",
        "",
    ),
    Mutant(
        "a repeated provider is accepted, the last row wins",
        the_order_of_rows_does_not_matter_and_a_provider_is_given_once,
        "        if row.provider_id in by_provider:\n"
        '            raise AvailabilityRefusedError("AAL_READINESS_INCOMPLETE")\n',
        "",
    ),
    Mutant(
        "a missing provider reads as not READY",
        every_provider_must_be_given,
        "    if set(by_provider) != set(ProviderId):\n"
        '        raise AvailabilityRefusedError("AAL_READINESS_INCOMPLETE")\n',
        "",
    ),
    Mutant(
        "a time after as_of is accepted",
        a_time_after_as_of_is_refused,
        '            raise AvailabilityRefusedError("AAL_READINESS_FUTURE")',
        "            pass",
    ),
    Mutant(
        "a previous view after as_of is accepted",
        a_previous_view_after_as_of_is_refused,
        '            raise AvailabilityRefusedError("AAL_TIME_BACKWARDS")',
        "            pass",
    ),
    Mutant(
        "AI_LOCAL_ONLY allows entries",
        ai_available_is_true_exactly_for_single_and_full,
        "frozenset({AalLevel.AI_FULL, AalLevel.AI_SINGLE})",
        "frozenset({AalLevel.AI_FULL, AalLevel.AI_SINGLE, AalLevel.AI_LOCAL_ONLY})",
    ),
    Mutant(
        "ai_available trusts the view",
        ai_available_refuses_a_malformed_view,
        "    checked = _check_view(view)\n    return checked.level in ENTRY_LEVELS",
        "    return view.level in ENTRY_LEVELS",
    ),
    Mutant(
        "a READY flag need not be a bool",
        malformed_rows_and_settings_are_refused,
        "if type(row.provider_id) is not ProviderId or type(row.ready) is not bool:",
        "if type(row.provider_id) is not ProviderId:",
    ),
    Mutant(
        "every state but Error is READY",
        ready_is_exactly_a_connected_tile,
        "if shown is ProviderDisplay.CONNECTED",
        "if shown is not ProviderDisplay.ERROR",
    ),
)
KERNEL_CONTROLS: Final = (
    every_level_and_what_it_allows,
    every_brain_counts_and_none_is_left_out,
    the_local_model_alone_is_local_only,
    the_api_key_adapters_never_count,
    a_downgrade_applies_at_once,
    a_rise_waits_for_the_hold,
    a_rise_needs_the_canary_of_its_span,
    an_outage_between_two_views_restarts_the_hold,
    the_order_of_rows_does_not_matter_and_a_provider_is_given_once,
    every_provider_must_be_given,
    a_time_after_as_of_is_refused,
    a_previous_view_after_as_of_is_refused,
    ai_available_is_true_exactly_for_single_and_full,
    ai_available_refuses_a_malformed_view,
    malformed_rows_and_settings_are_refused,
    ready_is_exactly_a_connected_tile,
    the_discussion_ends_ai_unavailable_exactly_when_ai_is_not_available,
)
OWNER_MUTANTS: Final = (
    Mutant(
        "the owner reads only the M5 example providers",
        every_brain_is_read_and_all_of_them_make_ai_full,
        "for provider in ProviderId)",
        "for provider in (ProviderId.CLAUDE_CLI, ProviderId.CODEX_CLI, ProviderId.AGY_CLI, "
        "ProviderId.OLLAMA))",
    ),
    Mutant(
        "only an unverified state ends a READY span",
        each_downgrade_cause_applies_at_once,
        "while start and history[start - 1].state in READY_STATES:",
        'while start and history[start - 1].state.value not in ("NEW", "CHECKING"):',
    ),
    Mutant(
        "the hold counts from the account's first transition",
        a_rise_waits_for_the_hold_and_needs_its_own_canary,
        _SINCE,
        "ready_since = history[0].at_utc_ns",
    ),
    Mutant(
        "any earlier PROBE call in the journal counts",
        a_rise_waits_for_the_hold_and_needs_its_own_canary,
        "record = read_entry(self._entries[before].line()).record",
        "record = next((e.record for e in reversed(self._entries[:position]) "
        "if type(e.record) is AiCallRecord and e.record.purpose is CallPurpose.PROBE), "
        "self._entries[before].record)",
    ),
    Mutant(
        "any record may lie between the canary and its verdict",
        a_rise_waits_for_the_hold_and_needs_its_own_canary,
        _SKIP,
        "while before >= 0 and type(self._entries[before].record) is not AiCallRecord:",
    ),
    Mutant(
        "a day roll between the canary and its verdict loses the canary",
        a_day_roll_between_the_canary_and_its_verdict_keeps_the_canary,
        _SKIP,
        "while False:",
    ),
    Mutant(
        "only a Qwen local model is recognised",
        the_local_model_alone_is_local_only_qwen_or_llama,
        "and record.result.account_id == account",
        "and record.result.account_id == account and (provider is not ProviderId.OLLAMA "
        'or record.result.model.startswith("qwen"))',
    ),
    Mutant(
        "the last added account stands for the provider",
        the_active_account_decides_and_two_accounts_are_one_family,
        "account = activation.account_id",
        "account = self._accounts.accounts(provider)[-1].account_id",
    ),
    Mutant(
        "the switch time is ignored",
        the_active_account_decides_and_two_accounts_are_one_family,
        _SINCE,
        "ready_since = max(opening.at_utc_ns, provider_since, enabled_utc_ns)",
    ),
    Mutant(
        "a removed account still counts",
        the_active_account_decides_and_two_accounts_are_one_family,
        "if added is None or added.removed_utc_ns is not None:",
        "if added is None:",
    ),
    Mutant(
        "a canary from before the switch counts",
        the_active_account_decides_and_two_accounts_are_one_family,
        _SWITCHED + _CONTEXT + _GENERATION,
        "",
    ),
    Mutant(
        "a canary of an earlier activation of the account counts",
        a_canary_counts_only_in_the_context_of_the_activation_in_effect,
        _SWITCHED + _CONTEXT,
        "",
    ),
    Mutant(
        "a generation-0 canary counts",
        a_canary_counts_only_in_the_context_of_the_activation_in_effect,
        _CONTEXT + _GENERATION,
        "            or (\n"
        "                canary.dispatch.context_generation > 0\n"
        "                and canary.dispatch.context_ref != _context_ref(activation)\n"
        "            )\n",
    ),
    Mutant(
        "the routable filter is ignored",
        the_routable_set_is_required_and_only_takes_away,
        "if provider not in routable:",
        "if False:",
    ),
    Mutant(
        "a missing routable set reads as every provider routable",
        the_routable_set_is_required_and_only_takes_away,
        _ROUTABLE_CHECK,
        "    if value is None:\n        return frozenset(ProviderId)\n" + _ROUTABLE_CHECK,
    ),
    Mutant(
        "the routable set has a default again",
        the_routable_set_is_required_and_only_takes_away,
        "def view(self, previous: AalView | None = None, *, routable: frozenset[ProviderId])",
        "def view(self, previous: AalView | None = None, *, "
        "routable: frozenset[ProviderId] | None = None)",
    ),
    Mutant(
        "the user's disable is ignored: the earlier enable stays in effect",
        the_users_disable_applies_at_once_and_a_re_enable_needs_its_own_canary,
        "switches[provider] = on",
        "switches[provider] = on or switches.get(provider)",
    ),
    Mutant(
        "a provider never enabled counts from the start of the journal",
        the_users_disable_applies_at_once_and_a_re_enable_needs_its_own_canary,
        "enabled = self._enabled.get(provider)",
        "enabled = self._enabled.get(provider, (-1, 0))",
    ),
    Mutant(
        "a canary from before the enable still counts",
        the_users_disable_applies_at_once_and_a_re_enable_needs_its_own_canary,
        _OPENED,
        "position < wide_position",
    ),
    Mutant(
        "the enable time does not restart the hold",
        the_users_disable_applies_at_once_and_a_re_enable_needs_its_own_canary,
        _SINCE,
        "ready_since = max(opening.at_utc_ns, effective, provider_since)",
    ),
    Mutant(
        "a disable that names no provider is ignored",
        the_users_disable_applies_at_once_and_a_re_enable_needs_its_own_canary,
        "named = tuple(ProviderId) if record.provider_id is None else (record.provider_id,)",
        "named = () if record.provider_id is None else (record.provider_id,)",
    ),
    Mutant(
        "a subclass of the journal is accepted",
        the_owner_needs_the_real_journal,
        "if type(journal) is not _Journal or type(policy) is not AalPolicy:",
        "if not isinstance(journal, _Journal) or type(policy) is not AalPolicy:",
    ),
    Mutant(
        "a provider-wide row is ignored",
        a_provider_wide_row_that_is_not_ready_blocks,
        "wide = self._book.history(provider, None)",
        "wide = ()",
    ),
    Mutant(
        "a provider-wide reopen keeps the account canary",
        a_provider_wide_row_that_is_not_ready_blocks,
        _OPENED,
        "position < enable_position",
    ),
)
OWNER_CONTROLS: Final = (
    every_brain_is_read_and_all_of_them_make_ai_full,
    each_downgrade_cause_applies_at_once,
    a_rise_waits_for_the_hold_and_needs_its_own_canary,
    the_local_model_alone_is_local_only_qwen_or_llama,
    the_active_account_decides_and_two_accounts_are_one_family,
    a_canary_counts_only_in_the_context_of_the_activation_in_effect,
    the_routable_set_is_required_and_only_takes_away,
    the_users_disable_applies_at_once_and_a_re_enable_needs_its_own_canary,
    the_owner_needs_the_real_journal,
    a_provider_wide_row_that_is_not_ready_blocks,
    a_day_roll_between_the_canary_and_its_verdict_keeps_the_canary,
)
KERNEL_SOURCE: Final = Path(brain_availability.__file__).read_text(encoding="utf-8")
OWNER_SOURCE: Final = Path(availability.__file__).read_text(encoding="utf-8")


def mutated(source: str, mutant: Mutant, name: str) -> ModuleType:
    """``source`` with the mutant's one replacement, as a module of its own."""
    assert source.count(mutant.old) == 1, mutant.name
    module = ModuleType(name)
    code = compile(source.replace(mutant.old, mutant.new), f"{name}.py", "exec")
    sys.modules[name] = module  # dataclasses resolve annotations through it
    try:
        exec(code, module.__dict__)  # noqa: S102 - the project's own source with one text changed.
    finally:
        del sys.modules[name]
    return module


def survives(control: Callable[..., bool], *args: object) -> bool:
    """True when ``control`` still holds; a mutant that crashes the control turns it RED too."""
    try:
        return control(*args) is True
    except Exception:  # noqa: BLE001 - any failure of the control on a mutant is RED.
        return False


def private_directory(path: Path) -> Path:
    path.mkdir(mode=0o700)
    return path


@pytest.mark.parametrize("mutant", KERNEL_MUTANTS, ids=[mutant.name for mutant in KERNEL_MUTANTS])
def test_each_kernel_control_holds_and_its_named_mutant_turns_it_red(mutant: Mutant) -> None:
    assert mutant.control(brain_availability) is True
    assert not survives(mutant.control, mutated(KERNEL_SOURCE, mutant, "aal_kernel_mutant"))


@pytest.mark.parametrize("mutant", OWNER_MUTANTS, ids=[mutant.name for mutant in OWNER_MUTANTS])
def test_each_owner_control_holds_and_its_named_mutant_turns_it_red(
    mutant: Mutant, tmp_path: Path
) -> None:
    pytest.importorskip("fcntl")
    assert mutant.control(availability, private_directory(tmp_path / "real")) is True
    module = mutated(OWNER_SOURCE, mutant, "aal_owner_mutant")
    assert not survives(mutant.control, module, private_directory(tmp_path / "mutant"))


def test_every_control_has_a_mutant_and_every_mutant_a_name_of_its_own() -> None:
    assert {mutant.control for mutant in KERNEL_MUTANTS} == set(KERNEL_CONTROLS)
    assert {mutant.control for mutant in OWNER_MUTANTS} == set(OWNER_CONTROLS)
    names = [mutant.name for mutant in (*KERNEL_MUTANTS, *OWNER_MUTANTS)]
    assert len(set(names)) == len(names)


def test_an_unchanged_recompiled_kernel_holds_every_control() -> None:
    same = Mutant("none", every_level_and_what_it_allows, _EXTERNAL, _EXTERNAL)
    module = mutated(KERNEL_SOURCE, same, "aal_kernel_same")
    assert [control(module) for control in KERNEL_CONTROLS] == [True] * len(KERNEL_CONTROLS)


def test_an_unchanged_recompiled_owner_holds_every_control(tmp_path: Path) -> None:
    pytest.importorskip("fcntl")
    same = Mutant("none", the_routable_set_is_required_and_only_takes_away, _SINCE, _SINCE)
    module = mutated(OWNER_SOURCE, same, "aal_owner_same")
    held_controls = [
        control(module, private_directory(tmp_path / f"run{index}"))
        for index, control in enumerate(OWNER_CONTROLS)
    ]
    assert held_controls == [True] * len(OWNER_CONTROLS)


# --- the owner's other edges (Linux: a real BrainJournal) -----------------------------------------


def test_a_view_reads_the_journal_and_writes_nothing(tmp_path: Path) -> None:
    pytest.importorskip("fcntl")
    with brains(tmp_path / "journal") as b:
        b.connect(P.CLAUDE_CLI)
        b.tick(HOLD_NS)
        before = b.journal.replay()
        owner = availability.AvailabilityBook(b.journal, b.clock)
        aal = owner.view(routable=ALL)
        found = owner.readiness(routable=ALL)
        assert b.journal.replay() == before
        assert aal.as_of_utc_ns == b.clock.now_utc_ns()
        assert aal.level is AalLevel.AI_SINGLE
        assert tuple(row.provider_id for row in found) == tuple(ProviderId)


def test_a_closed_journal_is_a_typed_refusal(tmp_path: Path) -> None:
    pytest.importorskip("fcntl")
    with brains(tmp_path / "journal") as b:
        owner = availability.AvailabilityBook(b.journal, b.clock)
        b.journal.close()
        with pytest.raises(AvailabilityRefusedError, match=r"^AAL_JOURNAL_BROKEN$"):
            owner.view(routable=ALL)
        with pytest.raises(AvailabilityRefusedError, match=r"^AAL_JOURNAL_BROKEN$"):
            owner.readiness(routable=ALL)


def test_a_malformed_routable_set_or_clock_is_a_typed_refusal(tmp_path: Path) -> None:
    pytest.importorskip("fcntl")
    with brains(tmp_path / "journal") as b:
        owner = availability.AvailabilityBook(b.journal, b.clock)
        for routable in (None, {P.CLAUDE_CLI}, frozenset({"claude_cli"}), (P.CLAUDE_CLI,)):
            with pytest.raises(AvailabilityRefusedError, match=r"^AAL_ROUTABLE_REFUSED$"):
                owner.view(routable=routable)  # type: ignore[arg-type]
        early = availability.AvailabilityBook(b.journal, ManualClock(-1))
        with pytest.raises(AvailabilityRefusedError, match=r"^AAL_TIME_REFUSED$"):
            early.view(routable=ALL)


# --- the modules' edges ---------------------------------------------------------------------------


def imported(source: str) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            names.add(node.module)
        elif isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
    return names


def test_the_kernel_reads_no_journal_clock_or_setting() -> None:
    loaded = imported(KERNEL_SOURCE)
    stdlib = {"collections.abc", "dataclasses", "enum", "types", "typing"}
    assert all(name in stdlib or name.startswith("trader_domain.") for name in loaded), loaded
    assert "trader_domain.clock" in loaded  # NS_PER_S only: no clock is read
    assert "now_utc_ns" not in KERNEL_SOURCE


def test_the_owner_writes_nothing_and_loads_the_journal_lazily() -> None:
    tree = ast.parse(OWNER_SOURCE)
    loaded = imported(OWNER_SOURCE)
    assert not any(
        name.startswith(("trader.config", "trader.sys", "trader.risk"))
        or name in {"time", "datetime", "asyncio", "threading", "fcntl"}
        for name in loaded
    )
    writes = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"append", "checkpoint", "close"}
        and "journal" in ast.unparse(node.func.value)
    ]
    assert writes == []
    top = {node.module for node in tree.body if isinstance(node, ast.ImportFrom)}
    assert not any(module.startswith("trader.agent") for module in top if module is not None)
