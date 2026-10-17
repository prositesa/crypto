"""Builds the preflight reports from the facts: the checks, the unverified items, the probes.

Owner document: research/binance.md BX-DC-13, BX-DC-14, section 16 (BX-PROBE-12, 14, 15 are the
    LIVE_READ probes of Phase 2, ARCHITECTURE.md AR-P-02 and AR-DEMO-02); README RD-Q-30.
Filled in: Phase 2 (AR-P-02).

``evaluate_exchange_status`` is the authenticated report (``exchange status``);
``evaluate_public_probe`` is the keyless one (``exchange ping``). Both are pure: they take what was
read and the host moment, and return a ``PreflightReport``.

What the report cannot establish is listed, not hidden (``NotVerified``): the COIN-M side, the
``apiTradingStatus`` lock, the meaning of the restriction flags, a leverage cap nobody configured,
and the fact that the SQLite grade here was computed without any open database handle. The probe
answers say only what this run observed; a NOT_RUN names its reason.
"""

from typing import Final

from trader.store.grade import SqliteGradeRecord
from trader.sys.preflight import checks
from trader.sys.preflight.facts import (
    REFUSAL_HINTS,
    ExchangeFacts,
    PublicFacts,
    ReadFailure,
    StatusOptions,
)
from trader.sys.preflight.gather import OP_ACCOUNT_CONFIG, OP_PERMISSIONS
from trader.sys.preflight.model import (
    CheckResult,
    NotVerified,
    PreflightReport,
    ProbeAnswer,
    ProbeResult,
)
from trader_domain.outcomes import OutcomeClass

SUBJECT_STATUS: Final = "Binance USD-M read-key status (BX-DC-13, BX-DC-14)"
SUBJECT_PING: Final = "Binance USD-M public reachability (no key)"

PROBE_ED25519: Final = "BX-PROBE-14"
PROBE_PERMISSIONS: Final = "BX-PROBE-15"
PROBE_STREAM: Final = "BX-PROBE-12"
SIGNED_FAPI_OPERATIONS: Final = (
    OP_ACCOUNT_CONFIG,
    "balances",
    "account_snapshot",
    "positions",
    "open_orders",
    "symbol_config",
)
"""The signed reads of the futures host; a success of any one answers BX-PROBE-14."""


def _failure_text(facts: ExchangeFacts, operation: str) -> str:
    failure = facts.failure(operation)
    return "no answer recorded" if failure is None else failure.summary


def _is_key_refusal(failure: ReadFailure) -> bool:
    """True when the exchange answered a signed read with a key or signature refusal.

    That is class AUTH_OR_CLOCK, or one of the key and signature codes of BX-SEC-07 whatever class
    the classifier gave it (``-4056`` and ``-4057`` are in the REJECTED family).
    """
    outcome = failure.outcome
    if outcome is None:
        return False
    return (
        outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
        or outcome.exchange_code in REFUSAL_HINTS
    )


def _refusal_hint(facts: ExchangeFacts, operation: str) -> str:
    """What the exchange's error code usually means, or an empty text if none is known."""
    failure = facts.failure(operation)
    code = None if failure is None else failure.exchange_code
    hint = REFUSAL_HINTS.get(code) if code is not None else None
    return "" if hint is None else f" Usually: {hint}."


def probe_answers(facts: ExchangeFacts) -> tuple[ProbeAnswer, ...]:
    """What this run found out about BX-PROBE-14, -15 and -12 (no more than it observed)."""
    signed_ok = any(
        value is not None
        for value in (
            facts.account_config,
            facts.balances,
            facts.account,
            facts.positions,
            facts.working_orders,
        )
    )
    refused = [
        operation
        for operation in SIGNED_FAPI_OPERATIONS
        if (failure := facts.failure(operation)) is not None and _is_key_refusal(failure)
    ]
    if signed_ok:
        ed25519 = ProbeAnswer(
            probe_id=PROBE_ED25519,
            question="Does fapi REST accept Ed25519 signatures? Can a read key create a listenKey?",
            result=ProbeResult.ANSWERED,
            detail=(
                "ACCEPTED: the futures host answered a signed read made with the Ed25519 key. "
                "The listenKey half was NOT RUN (no listenKey code exists in Phase 2)."
            ),
        )
    elif refused:
        ed25519 = ProbeAnswer(
            probe_id=PROBE_ED25519,
            question="Does fapi REST accept Ed25519 signatures? Can a read key create a listenKey?",
            result=ProbeResult.NOT_ACCEPTED,
            detail=(
                f"REFUSED: {_failure_text(facts, refused[0])}.{_refusal_hint(facts, refused[0])} "
                "This can be the signature scheme, the key id, a missing permission or the IP "
                "rule. The listenKey half was NOT RUN."
            ),
        )
    else:
        ed25519 = ProbeAnswer(
            probe_id=PROBE_ED25519,
            question="Does fapi REST accept Ed25519 signatures? Can a read key create a listenKey?",
            result=ProbeResult.NOT_RUN,
            detail="No signed read was answered or refused in this run (see the checks).",
        )
    if facts.restrictions is not None:
        permissions = ProbeAnswer(
            probe_id=PROBE_PERMISSIONS,
            question="Is GET /sapi/v1/account/apiRestrictions callable by this key?",
            result=ProbeResult.ANSWERED,
            detail=(
                "CALLABLE: the spot host answered for this key. What each flag means in practice "
                "is still unproven; the checks use only the explicit false values."
            ),
        )
    else:
        failure = facts.failure(OP_PERMISSIONS)
        attempted = failure is not None and failure.attempted
        permissions = ProbeAnswer(
            probe_id=PROBE_PERMISSIONS,
            question="Is GET /sapi/v1/account/apiRestrictions callable by this key?",
            result=ProbeResult.NOT_ACCEPTED if attempted else ProbeResult.NOT_RUN,
            detail=_failure_text(facts, OP_PERMISSIONS),
        )
    stream = ProbeAnswer(
        probe_id=PROBE_STREAM,
        question="User-stream filter and listenKey behaviour",
        result=ProbeResult.NOT_RUN,
        detail="No listenKey or stream code exists in Phase 2; the reason is recorded.",
    )
    return (ed25519, permissions, stream)


def not_verified_items(options: StatusOptions) -> tuple[NotVerified, ...]:
    """What the status run cannot establish, in the order the user should care about."""
    items = [
        NotVerified(
            item_id="NV-COINM-FLAT",
            statement="The COIN-M side holds no position and no order.",
            reason=(
                "Position mode is shared between USD-M and COIN-M (BX-ACC-01) and the Phase 2 "
                "adapter reads USD-M only; nothing here read COIN-M."
            ),
            to_close=(
                "Look at COIN-M in the Binance app (positions and open orders must be empty, "
                "RD-Q-30), or add a COIN-M read in a later phase."
            ),
        ),
        NotVerified(
            item_id="NV-TRADING-STATUS",
            statement="apiTradingStatus shows no lock or cooling-off on the account.",
            reason="The Phase 2 adapter has no read for GET /fapi/v1/apiTradingStatus (BX-ACC-10).",
            to_close="Add the read to the adapter in a later phase; until then, check the app.",
        ),
        NotVerified(
            item_id="NV-FLAG-MEANING",
            statement="The API restriction flags mean what their names say.",
            reason=(
                "The exchange page lists the names only (BX-SEC-05); the probe BX-PROBE-15 asks "
                "what they mean in practice and no answer is recorded."
            ),
            to_close="Compare the flags with the key's page in API Management by eye, once.",
        ),
        NotVerified(
            item_id="NV-STORE-HANDLES",
            statement="The single-writer invariants hold on real database handles.",
            reason=(
                "This command opens no database, so the SQLite grade is that of the release alone "
                "(the invariants are true of zero handles); core.db does not exist yet."
            ),
            to_close="The Store re-grades with real handles at every start of core (AR-D-07).",
        ),
        NotVerified(
            item_id="NV-CLOCK-THRESHOLDS",
            statement="The clock thresholds are right for this PC.",
            reason=(
                "Only the 300 ms alarm and the 1000 ms uncertainty cap come from the documents; "
                "the other estimator numbers are engineering defaults, not yet calibrated."
            ),
            to_close="Calibrate from the evidence of repeated runs on this PC.",
        ),
    ]
    if options.max_leverage is None:
        items.append(
            NotVerified(
                item_id="NV-LEVERAGE-CAP",
                statement="Leverage is within the hard cap.",
                reason=(
                    "No cap is configured yet (the cap is a Risk limit, RK-L09, that does not "
                    "exist in Phase 2), so the leverage shown is not judged."
                ),
                to_close="Pass --max-leverage N to judge the leverage shown.",
            )
        )
    return tuple(items)


def public_not_verified_items() -> tuple[NotVerified, ...]:
    """What a keyless ping cannot establish: everything that needs the user's key."""
    return (
        NotVerified(
            item_id="NV-PING-KEY",
            statement="The exchange accepts your read key and its signature scheme.",
            reason=(
                "A ping sends no key and no signature. Whether fapi REST accepts an Ed25519 "
                "signature is BX-PROBE-14 and is answered only by a signed read."
            ),
            to_close="Run: exchange status (needs the stored read key; it is made by you).",
        ),
        NotVerified(
            item_id="NV-PING-ACCOUNT",
            statement="The account modes, balances, positions and orders are as required.",
            reason="Nothing about an account can be read without a key.",
            to_close="Run: exchange status.",
        ),
    )


def evaluate_exchange_status(
    facts: ExchangeFacts,
    options: StatusOptions,
    sqlite: SqliteGradeRecord | None,
    sqlite_failure: str | None,
    created_utc_ns: int,
) -> PreflightReport:
    """The authenticated report: every check of BX-DC-13 and BX-DC-14 that Phase 2 can make."""
    results: list[CheckResult] = [
        checks.check_clock(facts.offset, facts.failure("server_time_offset")),
        checks.check_position_mode(facts),
        checks.check_asset_mode(facts),
        checks.check_can_trade(facts),
        checks.check_margin_type(facts),
    ]
    if options.max_leverage is not None:
        results.append(checks.check_leverage_cap(facts, options.max_leverage))
    results += [
        checks.check_auto_add_margin(facts),
        checks.check_foreign_state(facts, options),
        checks.check_key_transfer_flags(facts),
        checks.check_key_trading_scope(facts),
        checks.check_key_futures_permission(facts),
        checks.check_sqlite(sqlite, sqlite_failure),
    ]
    return PreflightReport(
        subject=SUBJECT_STATUS,
        created_utc_ns=created_utc_ns,
        checks=tuple(results),
        not_verified=not_verified_items(options),
        probes=probe_answers(facts),
    )


def evaluate_public_probe(facts: PublicFacts, created_utc_ns: int) -> PreflightReport:
    """The keyless report: the public endpoints answer and the clock offset is usable."""
    return PreflightReport(
        subject=SUBJECT_PING,
        created_utc_ns=created_utc_ns,
        checks=(
            checks.check_ping_time(facts),
            checks.check_ping_info(facts),
            checks.check_clock(facts.offset, facts.failure("server_time_offset")),
        ),
        not_verified=public_not_verified_items(),
    )
