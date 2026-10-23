"""ResumeDriver: the automatic SYSTEM resume of AMENDMENT 4 in the application layer (task P4-15).

P4:1565-1572 ("One press of GO LIVE, then the bot runs everything"), 1693 (M4) and 1716 (KS-12).
Every test builds its own memory repository on a ManualClock whose owned Binance offset is probed
once (sample_count 1, no drift, an age bound longer than the longest cool-off), so the driver's
owned exchange-corrected time moves nanosecond for nanosecond with the ManualClock and each
cool-off is checked one nanosecond before and exactly at its boundary. The trips are engaged and
observed by the real L0 R8 (evaluate_trips); the driver calls the real L0 resume and commits
through the real memory state unit (commit_state_events) and its audit tap. The cool-offs are
the plan's (900 s transient, 24 h market loss, 24 h drawdown after AMENDMENT 7), written here as
literals so a changed L0 default fails these tests.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.risk.fakes import StaticGuard, TapSpy
from tests.unit.risk.state_support import guard as quiet_guard
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import (
    AdmissionStamp,
    InvalidCommit,
    MemoryRiskRepository,
    PreparedStateEvents,
    Stale,
    StateEventsCommitted,
)
from trader.risk.resume import (
    AUTOMATIC_REASON,
    NO_OWNED_TIME,
    RACES_LOST,
    BrainDelaySource,
    MemoryNoticeSink,
    ResumeConditions,
    ResumeConditionSource,
    ResumeDriver,
    ResumeHeld,
    ResumeNotice,
    ResumeNoticeSink,
    ResumeRun,
)
from trader_domain.clock import NS_PER_S, ClockOffsetPolicy, ManualClock
from trader_domain.guard_wire import GuardFacts, HumanResume, HumanResumeKind
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_records import (
    KillSwitchReleased,
    RecordKind,
    ReleaseCause,
    RiskEventRecord,
    RiskStateRecord,
    to_record_hash_chain_start,
)
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_state import (
    ResumeActor,
    ResumeFacts,
    ResumeRefusedError,
    RiskObservation,
    RiskPolicy,
    RiskState,
    Trip,
    TripKind,
    TripSource,
    evaluate_trips,
    mirror_guard,
    resume,
    to_record,
    transition_records,
)
from trader_domain.venues import VenueId
