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

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from typing import Final as Final

from pydantic import InstanceOf as InstanceOf

from trader.admin.ctl.preflight.report import (
    _COIN_M_QUESTION as _COIN_M_QUESTION,
)
from trader.admin.ctl.preflight.report import (
    _ED25519_QUESTION as _ED25519_QUESTION,
)
from trader.admin.ctl.preflight.report import (
    _PARSE_RULE_PREFIX as _PARSE_RULE_PREFIX,
)
from trader.admin.ctl.preflight.report import (
    PROBE_COIN_M as PROBE_COIN_M,
)
from trader.admin.ctl.preflight.report import (
    PROBE_ED25519 as PROBE_ED25519,
)
from trader.admin.ctl.preflight.report import (
    PROBE_PERMISSIONS as PROBE_PERMISSIONS,
)
from trader.admin.ctl.preflight.report import (
    PROBE_STREAM as PROBE_STREAM,
)
from trader.admin.ctl.preflight.report import (
    SIGNED_FAPI_OPERATIONS as SIGNED_FAPI_OPERATIONS,
)
from trader.admin.ctl.preflight.report import (
    SUBJECT_PING as SUBJECT_PING,
)
from trader.admin.ctl.preflight.report import (
    SUBJECT_STATUS as SUBJECT_STATUS,
)
from trader.admin.ctl.preflight.report import (
    SUBJECT_STATUS_SINGLE_KEY as SUBJECT_STATUS_SINGLE_KEY,
)
from trader.admin.ctl.preflight.report import (
    ConfiguredStatusOptions as ConfiguredStatusOptions,
)
from trader.admin.ctl.preflight.report import (
    _coin_m_probe as _coin_m_probe,
)
from trader.admin.ctl.preflight.report import (
    _coin_m_refused as _coin_m_refused,
)
from trader.admin.ctl.preflight.report import (
    _failure_text as _failure_text,
)
from trader.admin.ctl.preflight.report import (
    _is_key_refusal as _is_key_refusal,
)
from trader.admin.ctl.preflight.report import (
    _refusal_hint as _refusal_hint,
)
from trader.admin.ctl.preflight.report import (
    evaluate_exchange_status as evaluate_exchange_status,
)
from trader.admin.ctl.preflight.report import (
    evaluate_public_probe as evaluate_public_probe,
)
from trader.admin.ctl.preflight.report import (
    leverage_caps_in_force as leverage_caps_in_force,
)
from trader.admin.ctl.preflight.report import (
    not_verified_items as not_verified_items,
)
from trader.admin.ctl.preflight.report import (
    probe_answers as probe_answers,
)
from trader.admin.ctl.preflight.report import (
    public_not_verified_items as public_not_verified_items,
)
from trader.admin.ctl.preflight.report import (
    status_subject as status_subject,
)
from trader.store.grade import SqliteGradeRecord as SqliteGradeRecord
from trader.sys.preflight import checks as checks
from trader.sys.preflight.facts import HTTP_FORBIDDEN as HTTP_FORBIDDEN
from trader.sys.preflight.facts import KEY_REFUSAL_STATUSES as KEY_REFUSAL_STATUSES
from trader.sys.preflight.facts import REFUSAL_HINTS as REFUSAL_HINTS
from trader.sys.preflight.facts import ExchangeFacts as ExchangeFacts
from trader.sys.preflight.facts import PublicFacts as PublicFacts
from trader.sys.preflight.facts import ReadFailure as ReadFailure
from trader.sys.preflight.facts import StatusOptions as StatusOptions
from trader.sys.preflight.gather import OP_ACCOUNT_CONFIG as OP_ACCOUNT_CONFIG
from trader.sys.preflight.gather import OP_COIN_M as OP_COIN_M
from trader.sys.preflight.gather import OP_PERMISSIONS as OP_PERMISSIONS
from trader.sys.preflight.gather import OP_TRADING_STATUS as OP_TRADING_STATUS
from trader.sys.preflight.model import CheckResult as CheckResult
from trader.sys.preflight.model import NotVerified as NotVerified
from trader.sys.preflight.model import PreflightReport as PreflightReport
from trader.sys.preflight.model import ProbeAnswer as ProbeAnswer
from trader.sys.preflight.model import ProbeResult as ProbeResult
from trader_domain.key_model import ExchangeKeyModel as ExchangeKeyModel
from trader_domain.outcomes import HTTP_OK as HTTP_OK
from trader_domain.outcomes import OutcomeClass as OutcomeClass
