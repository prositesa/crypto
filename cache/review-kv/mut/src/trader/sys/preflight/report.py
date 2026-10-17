"""Builds the preflight reports from the facts: the checks, the unverified items, the probes.

Owner document: research/binance.md BX-DC-13, BX-DC-14, section 16 (BX-PROBE-12, 14, 15 are the
    LIVE_READ probes of Phase 2, ARCHITECTURE.md AR-P-02 and AR-DEMO-02); README RD-Q-30.
Filled in: Phase 2 (AR-P-02); the key model (SECURITY SC-D03, answer "Key model 2026-10-10") was
    added in the Phase 2 follow-up of 2026-10-10.

``evaluate_exchange_status`` is the authenticated report (``exchange status``);
``evaluate_public_probe`` is the keyless one (``exchange ping``). Both are pure: they take what was
read and the host moment, and return a ``PreflightReport``.

A mandatory check that Phase 2 cannot make is a check, not a note (F2). BX-DC-13 lists the COIN-M
side, the ``apiTradingStatus`` lock and the leverage cap; the adapter has no read for the first two
and nobody has configured a cap, so each is an UNKNOWN ``CheckResult``. That keeps ``passed`` and
the exit code honest: ``exchange status`` cannot report a pass while a mandatory fact is unread,
which in Phase 2 means it never exits 0 until those reads exist.

What the report cannot prove is still listed, not hidden (``NotVerified``), but only as notes that
no check could settle: the meaning of the restriction flags, the SQLite grade that was computed
without any open database handle, the clock thresholds that are not calibrated. The probe answers
say only what this run observed; a NOT_RUN names its reason.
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
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.outcomes import OutcomeClass

SUBJECT_STATUS: Final = "Binance USD-M read-key status (BX-DC-13, BX-DC-14)"
"""The subject under SEPARATE_READ_TRADE: the key that is read with is the READ key."""
SUBJECT_STATUS_SINGLE_KEY: Final = "Binance USD-M single-key status (BX-DC-13, BX-DC-14)"
"""The subject under a single-key model: there is no separate READ key to speak of."""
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


def not_verified_items() -> tuple[NotVerified, ...]:
    """What the status run cannot prove and no check can settle, in the order the user should care.

    These are notes. A mandatory item that the run cannot read (the COIN-M side,
    ``apiTradingStatus``) or judge (a leverage cap) is an UNKNOWN check instead, because a note
    does not change the verdict and a missing mandatory check must (F2).
    """
    return (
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
    )


def public_not_verified_items() -> tuple[NotVerified, ...]:
    """What a keyless ping cannot establish: everything that needs the user's key."""
    return (
        NotVerified(
            item_id="NV-PING-KEY",
            statement="The exchange accepts your API key and its signature scheme.",
            reason=(
                "A ping sends no key and no signature. Whether fapi REST accepts an Ed25519 "
                "signature is BX-PROBE-14 and is answered only by a signed read."
            ),
            to_close="Run: exchange status (needs the stored API key; it is made by you).",
        ),
        NotVerified(
            item_id="NV-PING-ACCOUNT",
            statement="The account modes, balances, positions and orders are as required.",
            reason="Nothing about an account can be read without a key.",
            to_close="Run: exchange status.",
        ),
    )


def status_subject(key_model: ExchangeKeyModel) -> str:
    """The subject line of the authenticated report for ``key_model``."""
    return SUBJECT_STATUS_SINGLE_KEY if key_model.is_single_key else SUBJECT_STATUS


def evaluate_exchange_status(
    facts: ExchangeFacts,
    options: StatusOptions,
    sqlite: SqliteGradeRecord | None,
    sqlite_failure: str | None,
    created_utc_ns: int,
    key_model: ExchangeKeyModel,
) -> PreflightReport:
    """The authenticated report: every check of BX-DC-13 and BX-DC-14, in the order of the document.

    A check that Phase 2 cannot make (COIN-M side, ``apiTradingStatus``) or cannot judge (the
    leverage cap, when none was given) is present and UNKNOWN, so the report cannot pass (F2).

    ``key_model`` decides how the permission flags of the key are judged. It is required, with no
    default: the one default lives in the configuration registry (``sec.exchange_key.model``). Under
    a single-key model the report also carries ``BX-DC-14.key_model``, a WARN that no option and no
    fact can remove (it is added here, after the key checks, whatever ``options`` or ``facts`` say).
    """
    model_warning = checks.check_key_model(key_model)
    results: tuple[CheckResult, ...] = (
        checks.check_clock(facts.offset, facts.failure("server_time_offset")),
        checks.check_position_mode(facts),
        checks.check_asset_mode(facts),
        checks.check_can_trade(facts),
        checks.check_api_trading_status(),
        checks.check_margin_type(facts),
        checks.check_leverage_cap(facts, options.max_leverage),
        checks.check_auto_add_margin(facts),
        checks.check_foreign_state(facts, options),
        checks.check_coinm_flat(),
        checks.check_key_transfer_flags(facts, key_model),
        checks.check_key_trading_scope(facts, key_model),
        checks.check_key_futures_permission(facts, key_model),
        *(() if model_warning is None else (model_warning,)),
        checks.check_sqlite(sqlite, sqlite_failure),
    )
    return PreflightReport(
        subject=status_subject(key_model),
        created_utc_ns=created_utc_ns,
        checks=results,
        not_verified=not_verified_items(),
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
