"""The documented keys that no phase has registered yet (the deferred table).

Owner document: GLOSSARY.md 4.1 (single definition: the registry in ``keys.py`` is the one place a
    key is defined) and 2.14 (namespaces); the source id of each row names the document that fixes
    the key and its default (EXECUTION.md section 13, DEPLOYMENT_DESKTOP.md section 6, SECURITY.md
    SC-14.2); the user's answers in ``spec/readme-answers.md`` bind the rows that carry an answer.
Filled in: Phase 1 (AR-P-01, Step 1b), review finding F6. Each row names the phase that registers
    the key in ``keys.py`` (PROPOSED from the AR-P deliverable column of ARCHITECTURE.md section 9;
    that phase's Design step confirms it). Phase 4 (AR-P-04, task R1) registered
    ``exec.intent.ttl_s`` and ``exec.risk.max_verdict_age_ms`` (the risk engine reads them) and
    removed their rows.

Why this table exists: ``keys.py`` registers the Step 1b subset, and an unregistered key is refused
as unknown (fail closed). Without a list, a default fixed by a user answer, such as
``exec.entry.resting_allowed`` = true (RD-Q-33), has no home in anything executable: the phase that
adds the key could write the old default and no document or test would name it. The tests
(``tests/unit/config/test_deferred_keys.py``) check that

* every row is still refused as unknown, unless ``keys.py`` has registered it, and then the
  registered default equals the row's default (an answer-bound default cannot change silently);
* the rows sit in a GL 2.14 namespace of class H whose AI reach is NEVER;
* every key named in the EXECUTION section 13 and DEPLOYMENT_DESKTOP section 6 key tables is either
  registered or listed here (the two documents cannot gain a key that nothing lists).

What this table is NOT: it does not list the keys of the other documents (RISK_PORTFOLIO, AI_AGENT,
AI_PROVIDERS, MARKET_INTELLIGENCE, LEARNING_RESEARCH, RECONCILIATION, TOOLS, ARCHITECTURE). Those
stay refused as unknown until their phase registers them; this module is not a second registry and
is never read to build ``Settings``. When a phase registers a row it removes it from here in the
same change (GL 4.1); the generated table in the evidence file is regenerated from this module.
"""

import json
from dataclasses import dataclass
from typing import Final

# A documented default: a boolean, an integer, a fraction, a name, a list of integers, or None when
# the document fixes no literal (a rule such as "highest running", or "no default named").
DeferredDefault = bool | int | float | str | tuple[int, ...] | None

# Roadmap phases of ARCHITECTURE.md section 9 that own the keys below (AR-P-05 .. AR-P-20).
# AR-P-02 registered its keys in keys.py (PHASE_2_KEYS) and left this table in the same change.
_PHASE_EXEC: Final = 5  # AR-P-05: ExecEngine, OMS, Guard, Recon, SimExchange, EmergencyJournal
_PHASE_PAPER: Final = 13  # AR-P-13: PaperBroker
_PHASE_DASH: Final = 17  # AR-P-17: Dash, AdminApi, Notify
_PHASE_SECURITY: Final = 18  # AR-P-18: log scrubbing, audit anchors
_PHASE_RECOVERY: Final = 19  # AR-P-19: Power, restart policy, ctl watch, restore drill
_PHASE_INSTALLER: Final = 20  # AR-P-20: installer, health checks


@dataclass(frozen=True, slots=True)
class DeferredKey:
    """One documented key that is not registered yet.

    ``name`` is an exact key, or ``<prefix>.*`` for an open family of one document row (for
    example ``paper.latency.*``). ``default`` is the documented default (``None``: the document
    fixes no literal, see ``note``). ``answer`` is the id of the user answer that fixes or limits
    the row, if one does (``spec/readme-answers.md``); the pinned tests say which.
    """

    name: str
    owner_phase: int
    default: DeferredDefault
    source: str
    answer: str | None = None
    note: str = ""

    @property
    def is_family(self) -> bool:
        """True for an open family (``paper.latency.*``) rather than one key."""
        return self.name.endswith(".*")


def _rows(
    phase: int, source: str, *pairs: tuple[str, DeferredDefault], note: str = ""
) -> tuple[DeferredKey, ...]:
    """Rows of one phase and one source; ``pairs`` are (name, default)."""
    return tuple(DeferredKey(name, phase, default, source, note=note) for name, default in pairs)


_EX13: Final = "EX section 13"
_DP6: Final = "DP section 6"

DEFERRED_KEYS: Final[tuple[DeferredKey, ...]] = (
    # --- EXECUTION.md section 13 (class H, AI reach NEVER) ---------------------------------
    # Phase 4 (task R1) registered exec.intent.ttl_s (60) and exec.risk.max_verdict_age_ms (5000)
    # with these defaults and removed their rows (GL 4.1).
    *_rows(
        _PHASE_EXEC,
        f"{_EX13}, GL 2.11",
        ("exec.intent.max_revisions", 3),
    ),
    *_rows(
        _PHASE_EXEC,
        f"{_EX13}, EX-03 (the report wait stays below the shim deadline)",
        ("exec.report_wait_ms", 8000),
    ),
    *_rows(_PHASE_EXEC, f"{_EX13}, BX-CFG-02", ("exec.http.write_timeout_ms", 10_000)),
    *_rows(
        _PHASE_EXEC,
        f"{_EX13}, BX-CFG-04",
        ("exec.settle_window_ms", 5000),
        ("exec.indeterminate.recheck_ms", 1000),
        ("exec.indeterminate.max_wait_s", 60),
    ),
    *_rows(
        _PHASE_EXEC,
        f"{_EX13}, BX-CFG-06, BX-CFG-07",
        ("exec.retry.entry_attempts", 0),
        ("exec.retry.reduce_only_attempts", 3),
        ("exec.retry.backoff_ms", (200, 400, 800)),
        ("exec.resp_type.market_ioc_fok", "RESULT"),
    ),
    DeferredKey(
        "exec.entry.resting_allowed",
        _PHASE_EXEC,
        default=True,
        source=f"{_EX13}, EX-34",
        answer="RD-Q-33",
        note="USER DEPARTURE 2026-10-09: resting limit entries are allowed from the start "
        "(the earlier default was false)",
    ),
    *_rows(
        _PHASE_EXEC,
        f"{_EX13}, EX-34 (GTD must exceed 600 s)",
        ("exec.entry.gtd_s", 900),
        ("exec.entry.remainder_policy", "CANCEL_AFTER_FIRST_FILL"),
    ),
    *_rows(
        _PHASE_EXEC,
        f"{_EX13}, EX-50",
        ("exec.stop.loosen_policy", "REFUSE"),
        ("exec.tp.kind", "REDUCE_ONLY_LIMIT"),
        ("exec.close.method_default", "MARKET"),
        ("exec.close.limit_ttl_s", 30),
    ),
    *_rows(
        _PHASE_EXEC,
        f"{_EX13}, BX-CFG-12",
        ("protect.verify_deadline_ms", 3000),
        ("protect.working_type", "MARK_PRICE"),
        ("protect.price_protect", False),
        ("protect.trigger_stall_ms", 3000),
        ("protect.backstop.enabled", True),
        ("protect.backstop.breach_hold_s", 5),
        ("protect.replace.max_gap_ms", 2000),
    ),
    *_rows(
        _PHASE_EXEC,
        f"{_EX13}, BX-CFG-14 (the dead-man switch stays off, BX-DC-15)",
        ("deadman.enabled", False),
        ("deadman.countdown_ms", 120_000),
        ("deadman.heartbeat_s", 30),
    ),
    *_rows(
        _PHASE_EXEC,
        f"{_EX13}, EX-16 (the timeout stays far below protect.verify_deadline_ms)",
        ("exec.journal.db_timeout_ms", 500),
        ("exec.journal.db_retry_s", 30),
    ),
    *_rows(
        _PHASE_EXEC,
        f"{_EX13}, EX-15, EX-18",
        ("exec.ejournal.prealloc_mb", 16),
        ("exec.ejournal.spare_files", 1),
        ("exec.ejournal.retain_days", 90),
    ),
    DeferredKey(
        "protect.preplace.enabled",
        _PHASE_EXEC,
        default=True,
        source=f"{_EX13}, EX-63, EX-64",
        answer="RD-Q-29",
        note="inert: the armed stop cannot be proven without a demo account, so it stays UNPROVEN",
    ),
    *_rows(_PHASE_EXEC, f"{_EX13}, EX-63, EX-64", ("protect.preplace.max_lead_ms", 2000)),
    *_rows(
        _PHASE_RECOVERY,
        f"{_EX13}, EX-66 (read by ctl watch)",
        ("protect.watch.emergency_after_s", 120),
        ("protect.watch.resume_grace_s", 60),
        ("protect.watch.sweep_interval_s", 300),
    ),
    *_rows(
        _PHASE_EXEC,
        f"{_EX13}, EX-75, EX-76, BX-PROBE-15 (recon.* is requested of RC, section 15)",
        ("recon.poll_s.api_permissions", 900),
        ("exec.perm.poll_enabled", True),
        ("exec.perm.unknown_alert_s", 3600),
    ),
    *_rows(
        _PHASE_PAPER,
        f"{_EX13}, section 11",
        ("paper.latency.*", None),
        ("paper.fee.*", None),
        ("paper.impact.coefficient", None),
        ("paper.queue.ahead_factor", None),
        ("paper.fault.rate", None),
        ("paper.seed", None),
        note="the document fixes no literal and marks it UNCALIBRATED (latency measured on this "
        "PC, fees read from the account, no seed for the rest)",
    ),
    *_rows(
        _PHASE_EXEC,
        f"{_EX13}, section 11 (SimExchange)",
        ("sim.*", None),
        note="the document fixes no literal and marks it UNCALIBRATED",
    ),
    # --- DEPLOYMENT_DESKTOP.md section 6 and SECURITY.md SC-14.2 ---------------------------
    *_rows(
        _PHASE_RECOVERY,
        f"{_DP6}, DP 8.1",
        ("runtime.autostart.enabled", True),
        ("runtime.restart.interval_s", 60),
        ("runtime.restart.count", 3),
        ("runtime.heartbeat.interval_s", 10),
        ("runtime.heartbeat.alert_after_s", 120),
        ("runtime.power.gap_detect_s", 30),
        ("runtime.backup.interval_h", 6),
        ("runtime.backup.keep_daily", 14),
        ("runtime.backup.encrypt", True),
    ),
    DeferredKey(
        "runtime.backup.dir",
        _PHASE_RECOVERY,
        None,
        f"{_DP6}, DP section 9",
        note="the document names no default; the installer chooses the directory",
    ),
    *_rows(
        _PHASE_DASH,
        f"{_DP6}, SC-14.2",
        ("runtime.dash.session_idle_timeout_min", 30),
        ("runtime.dash.token_bytes", 32),
    ),
    DeferredKey(
        "runtime.dash.stepup_validity_s",
        _PHASE_DASH,
        120,
        f"{_DP6}, SC-14.2",
        answer="RD-Q-19",
        note="SC-14.2 marks it NOT_APPLICABLE (no second factor); DP section 6 still names it as "
        "the validity of the second typed confirmation",
    ),
    *_rows(
        _PHASE_SECURITY,
        f"{_DP6}, SC-14.2",
        ("runtime.audit.anchor_interval_min", 60),
        ("runtime.log.max_file_mb", 50),
        ("runtime.log.keep_days", 30),
    ),
    *_rows(
        _PHASE_INSTALLER,
        f"{_DP6}, DP 8.3 (health checks)",
        ("runtime.disk.min_free_gb", 20),
        ("runtime.mem.system_reserve_gib", 10),
    ),
    *_rows(
        _PHASE_DASH,
        f"{_DP6} (notification thresholds are R multiples, so they never touch the dollar "
        "benchmarks, INV-17)",
        ("notify.large_loss_r", 1.0),
        ("notify.large_profit_r", 3.0),
        ("notify.coalesce_s", 60),
        ("notify.critical_repeat_s", 900),
        ("notify.offpc.test_max_age_d", 30),
        ("notify.alive.interval_h", 0),
    ),
    DeferredKey(
        "ui.default_book",
        _PHASE_DASH,
        None,
        _DP6,
        note="the document's default is a rule, not a literal: the highest running book",
    ),
)


def _default_text(key: DeferredKey) -> str:
    """The default as the table prints it (JSON spelling), or a marker when none is fixed."""
    if key.default is None:
        return "none fixed"
    if isinstance(key.default, tuple):
        return json.dumps(list(key.default))
    return json.dumps(key.default)


def render_markdown_table(keys: tuple[DeferredKey, ...] = DEFERRED_KEYS) -> str:
    """The rows as a Markdown table (the block the evidence file carries)."""
    lines = [
        "| Key | Owner phase | Default | Answer | Source |",
        "|---|---|---|---|---|",
    ]
    for key in keys:
        source = f"{key.source}; {key.note}" if key.note else key.source
        lines.append(
            f"| `{key.name}` | {key.owner_phase} | {_default_text(key)} | "
            f"{key.answer or ''} | {source} |"
        )
    return "\n".join(lines) + "\n"
