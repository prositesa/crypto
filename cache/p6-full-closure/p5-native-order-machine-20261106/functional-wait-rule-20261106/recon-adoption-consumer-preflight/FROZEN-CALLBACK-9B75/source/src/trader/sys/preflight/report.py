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

# Static compatibility exports; one implementation lives under trader.admin.ctl.

from typing import Final

from pydantic import InstanceOf

from trader.admin.ctl.preflight.report import (
    _COIN_M_QUESTION as __COIN_M_QUESTION,
)
from trader.admin.ctl.preflight.report import (
    _ED25519_QUESTION as __ED25519_QUESTION,
)
from trader.admin.ctl.preflight.report import (
    _PARSE_RULE_PREFIX as __PARSE_RULE_PREFIX,
)
from trader.admin.ctl.preflight.report import (
    PROBE_COIN_M,
    PROBE_ED25519,
    PROBE_PERMISSIONS,
    PROBE_STREAM,
    SIGNED_FAPI_OPERATIONS,
    SUBJECT_PING,
    SUBJECT_STATUS,
    SUBJECT_STATUS_SINGLE_KEY,
    ConfiguredStatusOptions,
    evaluate_exchange_status,
    evaluate_public_probe,
    leverage_caps_in_force,
    not_verified_items,
    probe_answers,
    public_not_verified_items,
    status_subject,
)
from trader.admin.ctl.preflight.report import (
    _coin_m_probe as __coin_m_probe,
)
from trader.admin.ctl.preflight.report import (
    _coin_m_refused as __coin_m_refused,
)
from trader.admin.ctl.preflight.report import (
    _failure_text as __failure_text,
)
from trader.admin.ctl.preflight.report import (
    _is_key_refusal as __is_key_refusal,
)
from trader.admin.ctl.preflight.report import (
    _refusal_hint as __refusal_hint,
)
from trader.store.grade import SqliteGradeRecord
from trader.sys.preflight import checks
from trader.sys.preflight.facts import (
    HTTP_FORBIDDEN,
    KEY_REFUSAL_STATUSES,
    REFUSAL_HINTS,
    ExchangeFacts,
    PublicFacts,
    ReadFailure,
    StatusOptions,
)
from trader.sys.preflight.gather import (
    OP_ACCOUNT_CONFIG,
    OP_COIN_M,
    OP_PERMISSIONS,
    OP_TRADING_STATUS,
)
from trader.sys.preflight.model import (
    CheckResult,
    NotVerified,
    PreflightReport,
    ProbeAnswer,
    ProbeResult,
)
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.outcomes import HTTP_OK, OutcomeClass

_PARSE_RULE_PREFIX = __PARSE_RULE_PREFIX

_failure_text = __failure_text

_is_key_refusal = __is_key_refusal

_refusal_hint = __refusal_hint

_ED25519_QUESTION = __ED25519_QUESTION

_COIN_M_QUESTION = __COIN_M_QUESTION

_coin_m_refused = __coin_m_refused

_coin_m_probe = __coin_m_probe

__all__ = [
    "HTTP_FORBIDDEN",
    "HTTP_OK",
    "KEY_REFUSAL_STATUSES",
    "OP_ACCOUNT_CONFIG",
    "OP_COIN_M",
    "OP_PERMISSIONS",
    "OP_TRADING_STATUS",
    "PROBE_COIN_M",
    "PROBE_ED25519",
    "PROBE_PERMISSIONS",
    "PROBE_STREAM",
    "REFUSAL_HINTS",
    "SIGNED_FAPI_OPERATIONS",
    "SUBJECT_PING",
    "SUBJECT_STATUS",
    "SUBJECT_STATUS_SINGLE_KEY",
    "CheckResult",
    "ConfiguredStatusOptions",
    "ExchangeFacts",
    "ExchangeKeyModel",
    "Final",
    "InstanceOf",
    "NotVerified",
    "OutcomeClass",
    "PreflightReport",
    "ProbeAnswer",
    "ProbeResult",
    "PublicFacts",
    "ReadFailure",
    "SqliteGradeRecord",
    "StatusOptions",
    "checks",
    "evaluate_exchange_status",
    "evaluate_public_probe",
    "leverage_caps_in_force",
    "not_verified_items",
    "probe_answers",
    "public_not_verified_items",
    "status_subject",
]
