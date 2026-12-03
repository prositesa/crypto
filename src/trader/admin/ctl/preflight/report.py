"""Builds the preflight reports from the facts: the checks, the unverified items, the probes.

Owner document: research/binance.md BX-DC-13, BX-DC-14, section 16 (BX-PROBE-12, 14, 15 are the
    LIVE_READ probes of Phase 2, ARCHITECTURE.md AR-P-02 and AR-DEMO-02; BX-PROBE-23 is the COIN-M
    host and the key, answered by the COIN-M read itself); README RD-Q-30.
Filled in: Phase 2 (AR-P-02); the key model (SECURITY SC-D03, answer "Key model 2026-10-10") was
    added in the Phase 2 follow-up of 2026-10-10.

``evaluate_exchange_status`` is the authenticated report (``exchange status``);
``evaluate_public_probe`` is the keyless one (``exchange ping``). Both are pure: they take what was
read and the host moment, and return a ``PreflightReport``.

A mandatory check that cannot be made is a check, not a note (F2). BX-DC-13 lists the COIN-M side
and the leverage cap besides the ``apiTradingStatus`` lock; all three are read and judged when they
can be (the COIN-M side by two signed reads on the COIN-M host). The leverage cap judges the open
positions against the caps in force (``leverage_caps_in_force``): the user's ``--max-leverage``,
else the caps of the limit set that ``exchange status`` hands in with ``ConfiguredStatusOptions``
(Phase 4 plan R13). A report built with neither has an UNKNOWN cap check (as is the COIN-M side
whenever its read fails or is refused). That keeps ``passed`` and the exit code honest: the
report cannot pass while a mandatory fact is unread or unjudged.

What the report cannot prove is still listed, not hidden (``NotVerified``), but only as notes that
no check could settle: the meaning of the restriction flags, the SQLite grade that was computed
without any open database handle, the clock thresholds that are not calibrated. The probe answers
say only what this run observed; a NOT_RUN names its reason.
"""

from typing import Final

from pydantic import InstanceOf

from trader.admin.ctl.preflight import checks
from trader.admin.ctl.preflight.facts import (
    HTTP_FORBIDDEN,
    KEY_REFUSAL_STATUSES,
    REFUSAL_HINTS,
    ExchangeFacts,
    PublicFacts,
    ReadFailure,
    StatusOptions,
)
from trader.admin.ctl.preflight.gather import (
    OP_ACCOUNT_CONFIG,
    OP_COIN_M,
    OP_PERMISSIONS,
    OP_TRADING_STATUS,
)
from trader.admin.ctl.preflight.model import (
    CheckResult,
    NotVerified,
    PreflightReport,
    ProbeAnswer,
    ProbeResult,
)
from trader.store.grade import SqliteGradeRecord
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.outcomes import HTTP_OK, OutcomeClass

SUBJECT_STATUS: Final = "Binance USD-M read-key status (BX-DC-13, BX-DC-14)"
"""The subject under SEPARATE_READ_TRADE: the key that is read with is the READ key."""
SUBJECT_STATUS_SINGLE_KEY: Final = "Binance USD-M single-key status (BX-DC-13, BX-DC-14)"
"""The subject under a single-key model: there is no separate READ key to speak of."""
SUBJECT_PING: Final = "Binance USD-M public reachability (no key)"

PROBE_ED25519: Final = "BX-PROBE-14"
PROBE_PERMISSIONS: Final = "BX-PROBE-15"
PROBE_STREAM: Final = "BX-PROBE-12"
PROBE_COIN_M: Final = "BX-PROBE-23"
_PARSE_RULE_PREFIX: Final = "parse:"
SIGNED_FAPI_OPERATIONS: Final = (
    OP_ACCOUNT_CONFIG,
    "balances",
    "account_snapshot",
    "positions",
    "open_orders",
    "symbol_config",
    OP_TRADING_STATUS,
)
"""The signed reads of the futures host; a success of any one answers BX-PROBE-14."""


class ConfiguredStatusOptions(StatusOptions):
    """What the user asked for, plus the leverage caps of the limit set (Phase 4 plan R13).

    ``exchange status`` builds it at run time from ``StatusOptions`` and the effective limit set
    (decision D11), so the caps reach ``BX-DC-13.leverage_cap`` through the one runner. The
    user's ``max_leverage`` still wins over them (``leverage_caps_in_force``). Frozen, strict and
    closed like its base.
    """

    leverage_caps: InstanceOf[checks.LeverageCaps]


def leverage_caps_in_force(options: StatusOptions) -> checks.LeverageCaps | None:
    """The caps ``BX-DC-13.leverage_cap`` judges against.

    The user's ``--max-leverage`` wins (one cap for every family); without it, the caps of the
    limit set when ``options`` carries them; else None, and the check is UNKNOWN.
    """
    if options.max_leverage is not None:
        return checks.LeverageCaps.flag(options.max_leverage)
    if isinstance(options, ConfiguredStatusOptions):
        return options.leverage_caps
    return None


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


_ED25519_QUESTION: Final = (
    "Does fapi REST accept Ed25519 signatures? Can this API key create a listenKey?"
)
"""The question of BX-PROBE-14 in all three of its answers (the id and the two halves stay)."""


_COIN_M_QUESTION: Final = (
    "Does the COIN-M host answer a signed read made with this key (is COIN-M covered by the "
    "key's futures permission)?"
)


def _coin_m_refused(failure: ReadFailure) -> bool:
    """True when the COIN-M host ANSWERED and did not accept the key or its signature.

    HTTP 401 or 403, class AUTH_OR_CLOCK, or a key or signature code of BX-SEC-07. A refusal made
    locally (no key, no usable clock offset) never reached the host, and a clock code (``-1021``,
    ``-5028``) refuses the timestamp, which says nothing about the key: neither is a refusal here.
    """
    outcome = failure.outcome
    if outcome is None or outcome.http_status is None or outcome.clock_resync_required:
        return False
    return (
        outcome.http_status in KEY_REFUSAL_STATUSES
        or outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
        or outcome.exchange_code in REFUSAL_HINTS
    )


def _coin_m_probe(facts: ExchangeFacts) -> ProbeAnswer:
    """BX-PROBE-23: did the COIN-M host answer a signed read made with this key?

    * ANSWERED, ACCEPTED: both reads were answered and understood, or the host answered HTTP 200
      and only the shape was not understood (the key was accepted, the verdict is UNKNOWN).
    * NOT_ACCEPTED, REFUSED: the host answered HTTP 401 or 403 or a key or signature code, which is
      shown with its number.
    * NOT_RUN: nothing was asked (an earlier refusal halted the run, the adapter has no COIN-M
      read), or the read failed before the host said anything about the key (a network fault, a
      rate limit, a clock code, a request-level rejection); the reason is shown.
    """
    if facts.coin_m is not None:
        return ProbeAnswer(
            probe_id=PROBE_COIN_M,
            question=_COIN_M_QUESTION,
            result=ProbeResult.ANSWERED,
            detail=(
                "ACCEPTED: the COIN-M host answered signed reads of openOrders and positionRisk "
                "made with this key, so the key may read COIN-M. Anything beyond reading is not "
                "shown."
            ),
        )
    failure = facts.failure(OP_COIN_M)
    text = _failure_text(facts, OP_COIN_M)
    if failure is None or not failure.attempted or failure.outcome is None:
        return ProbeAnswer(
            probe_id=PROBE_COIN_M,
            question=_COIN_M_QUESTION,
            result=ProbeResult.NOT_RUN,
            detail=f"No signed read of the COIN-M host was made in this run: {text}.",
        )
    outcome = failure.outcome
    if outcome.http_status == HTTP_OK and outcome.rule.startswith(_PARSE_RULE_PREFIX):
        return ProbeAnswer(
            probe_id=PROBE_COIN_M,
            question=_COIN_M_QUESTION,
            result=ProbeResult.ANSWERED,
            detail=(
                "ACCEPTED at the HTTP level: the COIN-M host answered HTTP 200 to a signed read "
                f"made with this key, but the shape of the answer was not understood ({text}); "
                "BX-DC-13.coinm_flat is UNKNOWN."
            ),
        )
    if _coin_m_refused(failure):
        code = "" if failure.exchange_code is None else f" (code {failure.exchange_code})"
        hint = REFUSAL_HINTS.get(failure.exchange_code) if failure.exchange_code else None
        usually = "" if hint is None else f" Usually: {hint}."
        waf = (
            " HTTP 403 can also be the exchange's WAF limit (BX-ERR-01); this read cannot tell "
            "the two apart."
            if outcome.http_status == HTTP_FORBIDDEN and failure.exchange_code is None
            else ""
        )
        return ProbeAnswer(
            probe_id=PROBE_COIN_M,
            question=_COIN_M_QUESTION,
            result=ProbeResult.NOT_ACCEPTED,
            detail=(
                f"REFUSED{code}: {text}.{usually}{waf} The key may not be allowed on the COIN-M "
                "host, or the IP or the signature was refused there."
            ),
        )
    return ProbeAnswer(
        probe_id=PROBE_COIN_M,
        question=_COIN_M_QUESTION,
        result=ProbeResult.NOT_RUN,
        detail=f"The read failed before the COIN-M host said anything about the key: {text}.",
    )


def probe_answers(facts: ExchangeFacts) -> tuple[ProbeAnswer, ...]:
    """What this run found out about BX-PROBE-14, -15, -12 and -23 (no more than it observed)."""
    signed_ok = any(
        value is not None
        for value in (
            facts.account_config,
            facts.balances,
            facts.account,
            facts.positions,
            facts.working_orders,
            facts.trading_status,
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
            question=_ED25519_QUESTION,
            result=ProbeResult.ANSWERED,
            detail=(
                "ACCEPTED: the futures host answered a signed read made with the Ed25519 key. "
                "The listenKey half was NOT RUN (no listenKey code exists in Phase 2)."
            ),
        )
    elif refused:
        ed25519 = ProbeAnswer(
            probe_id=PROBE_ED25519,
            question=_ED25519_QUESTION,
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
            question=_ED25519_QUESTION,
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
    return (ed25519, permissions, stream, _coin_m_probe(facts))


def not_verified_items() -> tuple[NotVerified, ...]:
    """What the status run cannot prove and no check can settle, in the order the user should care.

    These are notes. A mandatory item that the run cannot read (the COIN-M side, when its read
    fails) or judge (a leverage cap) is an UNKNOWN check instead, because a note does not change
    the verdict and a missing mandatory check must (F2).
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
                "Only the 1000 ms uncertainty cap comes from the documents; the 500 ms alarm "
                "(BX-CFG-03 proposed 300 ms) was set from one slow link and the other estimator "
                "numbers are engineering defaults, not yet calibrated."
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
            to_close=(
                "Read through the SafeBox at the keyed session: only the SafeBox holds the "
                "key, and its gate makes the signed reads (Core holds no key)."
            ),
        ),
        NotVerified(
            item_id="NV-PING-ACCOUNT",
            statement="The account modes, balances, positions and orders are as required.",
            reason="Nothing about an account can be read without a key.",
            to_close="Read through the SafeBox gate at the keyed session.",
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

    A check that cannot be made (the COIN-M side, when its read fails or is refused) or cannot be
    judged (the leverage cap, when ``leverage_caps_in_force`` finds no cap) is present and
    UNKNOWN, so the report cannot pass (F2). ``apiTradingStatus`` and the COIN-M side are read
    and judged (``BX-DC-13.api_trading_status``, ``BX-DC-13.coinm_flat``); ``exchange ping`` has
    neither, they need the key.

    The listing check (``BX-FLT-01.listing_live``) is the public cross-check of ``exchangeInfo``
    against the live ``bookTicker``, the same one ``exchange ping`` runs as ``PING.exchange_info``.

    ``key_model`` decides how the permission flags of the key are judged. It is required, with no
    default: the one default lives in the configuration registry (``sec.exchange_key.model``). Under
    a single-key model the report also carries ``BX-DC-14.key_model``, a WARN that no option and no
    fact can remove (it is added here, after the key checks, whatever ``options`` or ``facts`` say).
    """
    ip_restrict = None if facts.restrictions is None else facts.restrictions.ip_restrict
    model_warning = checks.check_key_model(key_model, ip_restrict=ip_restrict)
    results: tuple[CheckResult, ...] = (
        checks.check_clock(facts.offset, facts.failure("server_time_offset")),
        checks.check_position_mode(facts),
        checks.check_asset_mode(facts),
        checks.check_can_trade(facts),
        checks.check_api_trading_status(facts),
        checks.check_margin_type(facts),
        checks.check_leverage_cap(facts, leverage_caps_in_force(options)),
        checks.check_auto_add_margin(facts),
        checks.check_foreign_state(facts, options),
        checks.check_coinm_flat(facts),
        checks.check_key_transfer_flags(facts, key_model),
        checks.check_key_trading_scope(facts, key_model),
        checks.check_key_futures_permission(facts, key_model),
        checks.check_key_other_trading_permissions(facts, key_model),
        *(() if model_warning is None else (model_warning,)),
        checks.check_status_listing(facts),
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
    """The keyless report: the public endpoints answer, the listing matches the live book, and the
    clock offset is usable."""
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
