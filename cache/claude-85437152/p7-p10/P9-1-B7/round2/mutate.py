"""B7 review round 2: plan mutations, review survivors and new-code mutants on a scratch COPY.

Usage: python -I mutate.py <worktree> <copy-dir> <evidence-dir> [--dry] [mutant-id ...]
Each edit must match exactly once; the unified diff of every mutant is written to
<evidence-dir>/diffs/<id>.diff BEFORE it runs, and the originals are restored and checked
byte-exact against the worktree after every run. Linux gate pytest leg B only.
"""

import difflib
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

A = "src/trader/agent/brain/"
S = "src/trader/sys/service/"
D = "src/trader_domain/"
T = "tests/unit/brain/"
UNIT = [
    T + "test_admin_accounts.py",
    T + "test_admin_account_rules.py",
    T + "test_admin.py",
    T + "test_adminwire.py",
    T + "test_budget.py",
    T + "test_link_server.py",
    T + "test_runtime.py",
    T + "test_record_v2.py",
]
LOOP = ["tests/integration/brain/test_core_runner_loopback.py"]
ALL = LOOP + UNIT

QUOTA_LINE = (
    "            self._transition(result, ProviderBookState.QUOTA, "
    "until=result.quota_until_utc_ns)\n"
)
AUTO_SWITCH = (
    QUOTA_LINE
    + "            from trader_domain.brain_records import AdminVerb, BrainAdminRecord, SwitchReason\n"
    + "            spare = [r.account_id for r in AccountBook.of(self.journal).accounts("
    + "result.provider_id) if r.account_id != result.account_id]\n"
    + "            if spare:\n"
    + "                self.journal.append(BrainAdminRecord(at_utc_ns=self.clock.now_utc_ns(), "
    + "verb=AdminVerb.ACCOUNT_ACTIVATE, actor='HUMAN', device_id='automatic', "
    + "provider_id=result.provider_id, account_id=spare[0], before_sha256='0' * 64, "
    + "after_sha256='0' * 64, terms_status=None, switch_reason=SwitchReason.BLOCKED, "
    + "code_chars=None))\n"
)
AUTO_SWITCH_HIDDEN = (
    QUOTA_LINE
    + "            _m = __import__('importlib').import_module('trader_domain.brain_' + 'records')\n"
    + "            spare = [r.account_id for r in AccountBook.of(self.journal).accounts("
    + "result.provider_id) if r.account_id != result.account_id]\n"
    + "            if spare:\n"
    + "                self.journal.append(getattr(_m, 'BrainAdmin' + 'Record')("
    + "at_utc_ns=self.clock.now_utc_ns(), "
    + "verb=getattr(_m.AdminVerb, 'ACCOUNT_' + 'ACTIVATE'), actor='HUMAN', device_id='automatic', "
    + "provider_id=result.provider_id, account_id=spare[0], before_sha256='0' * 64, "
    + "after_sha256='0' * 64, terms_status=None, "
    + "switch_reason=getattr(_m, 'Switch' + 'Reason').BLOCKED, code_chars=None))\n"
)
VIEW_CALLS = "        calls = self._calls(provider, dispatches, completed)\n        pending = sum(\n"
LEDGER_RESET = (
    "        calls = self._calls(provider, dispatches, completed)\n"
    "        switches = [e.record.at_utc_ns for e in entries if isinstance(e.record, "
    "BrainAdminRecord) and e.record.verb is AdminVerb.ACCOUNT_ACTIVATE and "
    "e.record.provider_id is provider]\n"
    "        calls = tuple(at for at in calls if not switches or at >= max(switches))\n"
    "        pending = sum(\n"
)
CODE_DEVICE = (
    "                verb=AdminVerb.SIGNIN_CODE,\n"
    '                actor="HUMAN",\n'
    "                device_id=native.device_id,\n"
)
TERMS_REFUSAL = (
    "        if row is None or row.removed_utc_ns is not None or row.terms_status is None:\n"
    '            raise ActionRefusedError("TERMS_RECORD_REQUIRED")\n'
    "        if row.plan is None:"
)
CATALOG_IMPORT = (
    "from trader_domain.brain_catalog import API_KEY_PROVIDERS, ProviderId, TermsStatus, terms_of\n"
)
REGISTER = "            register = None if native.plan is None else terms_of(provider, native.plan)\n"
KEYS_IMPORT = "from trader.config.keys import PROVIDER_ENABLED_KEYS, default_registry\n"
SIGNIN_CODE_CALL = "        runtime.signin_code(provider, native.session_id, native.code)\n"
CANCEL_EFFECT = (
    "        elif native.verb is AdminVerb.SIGNIN_CANCEL and session_id is not None:\n"
    "            runtime.signin_cancel(provider, session_id)\n"
)
ACTION_APPEND = (
    "        entry = runtime.journal.append(type(record).model_validate(record.body(), "
    "strict=True))\n        # Effects only after the durable record"
)
AT_BLOCK = (
    "            if (\n"
    "                pending is not None\n"
    "                and pending.effective_utc_ns is not None\n"
    "                and pending.effective_utc_ns <= activation.recorded_utc_ns\n"
    "            ):\n"
    "                active = pending\n"
    "            pending = None\n"
)
V2_ADD = (
    "        if native.verb is AdminVerb.ACCOUNT_ADD:\n"
    "            # The vendor plan of each account lives in the brain journal (brain plan B0).\n"
    "            candidate = BrainAdminRecordV2.model_validate(\n"
    '                {**candidate.model_dump(mode="python", exclude={"kind", "v"}), '
    '"plan": native.plan},\n'
    "                strict=True,\n"
    "            )\n"
)
PROBE_SELECT = (
    "            self._probe_context(provider, request.account_id)\n"
    "            if request.purpose is CallPurpose.PROBE\n"
    "            else self._activation(provider, request.account_id)\n"
)
CANARY_GATE = (
    "            if pending.debit.context_generation > 0:\n"
    "                # Only a canary in an activation's context admits DECISION calls.\n"
    "                self._canaries.add((result.provider_id, result.account_id, result.model))\n"
)
PARENT_TRY = (
    "    try:\n"
    "        resolved, info = parent.resolve(strict=True), parent.lstat()\n"
    "    except OSError:\n"
    "        # A missing IMAGE socket directory is a refusal, never created here.\n"
    '        raise RuntimeRefusedError("NATIVE_BRAIN_SOCKET_PARENT_REQUIRED") from None\n'
)

M: list[dict[str, object]] = [
    # ---- the plan's B7 mutations (M30, M32, M33, M62, M69-M71, M75, M78) ----
    {"id": "M30a", "what": "QUOTA retried: reserve no longer parks a QUOTA account", "tests": UNIT,
     "edits": [(A + "budget.py", "        self._parked(entries, held.provider_id, held.account_id, now)\n", "")]},
    {"id": "M30b", "what": "QUOTA retried: a QUOTA result leaves no QUOTA state", "tests": UNIT,
     "edits": [(A + "runtime.py", QUOTA_LINE, "            pass\n")]},
    {"id": "M32a", "what": "automatic switch on QUOTA (names visible)", "tests": UNIT,
     "edits": [(A + "runtime.py", QUOTA_LINE, AUTO_SWITCH)]},
    {"id": "M32a-hidden", "what": "automatic switch on QUOTA, static-test names hidden", "tests": UNIT,
     "edits": [(A + "runtime.py", QUOTA_LINE, AUTO_SWITCH_HIDDEN)]},
    {"id": "M32b", "what": "a switch while in QUOTA applies at once (no C13 deferral)", "tests": UNIT,
     "edits": [(A + "accounts.py", "        if reason is not SwitchReason.BLOCKED and old is not None:\n",
                "        if False:\n")]},
    {"id": "M33", "what": "a switch resets the provider ledger", "tests": UNIT,
     "edits": [(A + "budget.py", VIEW_CALLS, LEDGER_RESET)]},
    {"id": "M33-hidden", "what": "a switch resets the provider ledger, static names hidden", "tests": UNIT,
     "edits": [(A + "budget.py", VIEW_CALLS, LEDGER_RESET.replace(
         "AdminVerb.ACCOUNT_ACTIVATE", "getattr(AdminVerb, 'ACCOUNT_' + 'ACTIVATE')"))]},
    {"id": "M62a", "what": "the sign-in code journaled as device_id", "tests": UNIT,
     "edits": [(S + "brain_admin.py", CODE_DEVICE,
                CODE_DEVICE.replace("device_id=native.device_id", "device_id=native.code"))]},
    {"id": "M62b", "what": "the sign-in code printed to stdout", "tests": UNIT,
     "edits": [(S + "brain_admin.py", SIGNIN_CODE_CALL,
                '        print("signin code", native.code)\n' + SIGNIN_CODE_CALL)]},
    {"id": "M62c", "what": "the sign-in code logged at WARNING", "tests": UNIT,
     "edits": [(S + "brain_admin.py", SIGNIN_CODE_CALL,
                "        __import__('logging').getLogger('trader.brain').warning("
                "'signin code %s', native.code)\n" + SIGNIN_CODE_CALL)]},
    {"id": "M69", "what": "core accepts uid 1000 or 1002 on brain.sock", "tests": ALL,
     "edits": [(S + "server.py", "        self._allowed = frozenset(RUNNER_UID_OF.values())\n",
                "        self._allowed = frozenset({*RUNNER_UID_OF.values(), 1000, 1002})\n")]},
    {"id": "M70a", "what": "a second connection from the same uid accepted by the listener", "tests": ALL,
     "edits": [(S + "server.py", "            if uid not in self._allowed or uid in self._peers:\n",
                "            if uid not in self._allowed:\n")]},
    {"id": "M70b", "what": "a second connection accepted by listener AND runtime", "tests": ALL,
     "edits": [(S + "server.py", "            if uid not in self._allowed or uid in self._peers:\n",
                "            if uid not in self._allowed:\n"),
               (A + "runtime.py",
                "        if RUNNER_UID_OF.get(provider) != uid or provider in self._sessions:\n",
                "        if RUNNER_UID_OF.get(provider) != uid:\n")]},
    {"id": "M71", "what": "an unsolicited result matched to any open call", "tests": ALL,
     "edits": [(A + "runtime.py", "        pending = self._pending.get(native.request_id)\n",
                "        pending = self._pending.get(native.request_id) or next("
                "iter(self._pending.values()), None)\n"),
               (A + "runtime.py", "        del self._pending[native.request_id]\n",
                "        del self._pending[pending.debit.request_id]\n")]},
    {"id": "M75a", "what": "enable without a terms record (status defaults to ALLOWED)", "tests": UNIT,
     "edits": [(S + "brain_admin.py", TERMS_REFUSAL,
                "        if row is None or row.removed_utc_ns is not None or row.terms_status is None:\n"
                "            return (None if active is None else active.account_id), "
                "TermsStatus.ALLOWED  # type: ignore[return-value]\n"
                "        if row.plan is None:")]},
    {"id": "M75b", "what": "account.add on a plan without a register row falls back to a row", "tests": UNIT,
     "edits": [(S + "brain_admin.py", CATALOG_IMPORT,
                CATALOG_IMPORT.replace("terms_of\n", "terms_of, PLANS_OF\n")),
               (S + "brain_admin.py", REGISTER,
                "            register = None if native.plan is None else (terms_of(provider, "
                "native.plan) or terms_of(provider, PLANS_OF[provider][0]))\n")]},
    {"id": "M78a", "what": "a brain.* GO LIVE verb added", "tests": UNIT,
     "edits": [(D + "brain_records.py", '    CLI_ACTIVATE = "brain.cli.activate"\n',
                '    CLI_ACTIVATE = "brain.cli.activate"\n    GO_LIVE = "brain.golive"\n')]},
    {"id": "M78b", "what": "a risk.limits key admitted to the brain.cycle.set scope", "tests": UNIT,
     "edits": [(S + "brain_admin.py", KEYS_IMPORT,
                "from trader.config.keys import (\n    PROVIDER_ENABLED_KEYS,\n"
                "    RISK_MAX_RISK_PER_TRADE_FRACTION,\n    default_registry,\n)\n"),
               (S + "brain_admin.py", "_CYCLE_KEYS = (\n    *_LEGACY_CYCLE_KEYS,\n",
                "_CYCLE_KEYS = (\n    RISK_MAX_RISK_PER_TRADE_FRACTION,\n    *_LEGACY_CYCLE_KEYS,\n")]},
    # ---- the review's surviving mutants (RV1 = X10, RV2 = X11) ----
    {"id": "X01", "what": "C13 projection ignores a provider-wide QUOTA row", "tests": UNIT,
     "edits": [(A + "accounts.py",
                "    rows = [states[key] for key in (None, account) if key in states]\n",
                "    rows = [states[key] for key in (account,) if key in states]\n")]},
    {"id": "X02", "what": "C13 deferral uses the EARLIEST of several published resets", "tests": UNIT,
     "edits": [(A + "accounts.py",
                "    return True, max(row.until_utc_ns for row in active if row.until_utc_ns is not None)\n",
                "    return True, min(row.until_utc_ns for row in active if row.until_utc_ns is not None)\n")]},
    {"id": "X03", "what": "a published-reset deferral ends early when the old account leaves QUOTA", "tests": UNIT,
     "edits": [(A + "accounts.py",
                "        if pending.effective_utc_ns is None and not _quota(rows, old, record.at_utc_ns)[0]:\n",
                "        if not _quota(rows, old, record.at_utc_ns)[0]:\n")]},
    {"id": "X04", "what": "AccountBook._at forgets a switch that took effect before a later one", "tests": UNIT,
     "edits": [(A + "accounts.py", AT_BLOCK, "            pending = None\n")]},
    {"id": "X05", "what": "account digest ignores removal", "tests": UNIT,
     "edits": [(A + "accounts.py", "                        row.removed_utc_ns,\n", "")]},
    {"id": "X06", "what": "the account in effect can be removed", "tests": UNIT,
     "edits": [(S + "brain_admin.py",
                "            bound = (book.current(provider, now), book.waiting(provider, now))\n",
                "            bound = (book.waiting(provider, now),)\n")]},
    {"id": "X07", "what": "24 h measured from the account in effect, not the last recorded switch", "tests": UNIT,
     "edits": [(S + "brain_admin.py", "        last = book.last_recorded(provider)\n",
                "        last = book.current(provider, now)\n")]},
    {"id": "X08", "what": "first activation of an unusable account allowed", "tests": UNIT,
     "edits": [(S + "brain_admin.py",
                "            if state is not None and state.state in _UNUSABLE_STATES:\n",
                "            if False:\n")]},
    {"id": "X09", "what": "a switch target in QUOTA accepted", "tests": UNIT,
     "edits": [(S + "brain_admin.py",
                "_SWITCH_TARGET_STATES = frozenset({ProviderBookState.OK, ProviderBookState.OK_WARN})\n",
                "_SWITCH_TARGET_STATES = frozenset(\n    {ProviderBookState.OK, ProviderBookState.OK_WARN, "
                "ProviderBookState.QUOTA}\n)\n")]},
    {"id": "X10", "what": "RV1: sign-in code relayed BEFORE its durable BRAIN_ADMIN record", "tests": UNIT,
     "edits": [(S + "brain_admin.py", "        )\n" + SIGNIN_CODE_CALL + "        return self._action_reply(",
                "        )\n        return self._action_reply("),
               (S + "brain_admin.py",
                "        digest = book.digest()\n        entry = runtime.journal.append(\n",
                "        digest = book.digest()\n" + SIGNIN_CODE_CALL
                + "        entry = runtime.journal.append(\n")]},
    {"id": "X11", "what": "RV2: sign-in cancel effect BEFORE its durable BRAIN_ADMIN record", "tests": UNIT,
     "edits": [(S + "brain_admin.py", CANCEL_EFFECT, ""),
               (S + "brain_admin.py", ACTION_APPEND,
                CANCEL_EFFECT.replace("        elif ", "        if ") + ACTION_APPEND)]},
    {"id": "X12", "what": "signout keeps the signed-out account's canary", "tests": UNIT,
     "edits": [(A + "runtime.py",
                "        self._canaries = {row for row in self._canaries if row[:2] != (provider, account)}\n",
                "")]},
    {"id": "X13", "what": "a recorded switch keeps the provider's canaries", "tests": UNIT,
     "edits": [(A + "runtime.py",
                '        """A recorded switch changes the context; every canary of the provider re-runs."""\n'
                "        self._canaries = {row for row in self._canaries if row[0] is not provider}\n",
                '        """A recorded switch changes the context; every canary of the provider re-runs."""\n')]},
    {"id": "X14", "what": "detach keeps the detached runner's sign-ins", "tests": UNIT,
     "edits": [(A + "runtime.py",
                "            self._signins = {k: v for k, v in self._signins.items() if v.runner is not session}\n",
                "")]},
    {"id": "X16", "what": "an undeliverable relay frame leaves its sign-in open", "tests": UNIT,
     "edits": [(A + "runtime.py",
                "                if view is not None and view.state not in SIGNIN_FINAL_STATES:\n"
                "                    self._finish_signin(view, SignInState.FAILED)\n",
                "                pass\n")]},
    {"id": "X17", "what": "core URL host check only in WAITING_USER", "tests": UNIT,
     "edits": [(A + "runtime.py", "        if native.url is not None and (\n",
                "        if native.url is not None and native.state is SignInState.WAITING_USER and (\n")]},
    {"id": "X18", "what": "sign-in event account binding to its session not checked", "tests": UNIT,
     "edits": [(A + "runtime.py",
                "            or (view.provider_id, view.account_id) != (native.provider_id, native.account_id)\n",
                "")]},
    {"id": "X27b", "what": "wire accepts an action with only SOME of its verb's fields", "tests": UNIT,
     "edits": [(D + "brain_adminwire.py", "        if given != _ACTION_FIELDS.get(self.verb):\n",
                "        if not given or not given <= _ACTION_FIELDS.get(self.verb, frozenset()):\n")]},
    {"id": "X36", "what": "signout precheck of a live runner removed", "tests": UNIT,
     "edits": [(S + "brain_admin.py",
                "        elif native.verb is AdminVerb.ACCOUNT_SIGNOUT:\n            runtime.runner_session(provider)\n",
                "        elif native.verb is AdminVerb.ACCOUNT_SIGNOUT:\n            pass\n")]},
    {"id": "X39", "what": "a code accepted in any open state that asks for a paste", "tests": UNIT,
     "edits": [(A + "runtime.py",
                "            view.state is not SignInState.WAITING_USER\n            or not view.needs_paste\n",
                "            not view.needs_paste\n")]},
    {"id": "X40", "what": "enable shows the terms of the LAST recorded (maybe waiting) account", "tests": UNIT,
     "edits": [(S + "brain_admin.py",
                "        active = book.current(provider, self._runtime.clock.now_utc_ns())\n",
                "        active = book.last_recorded(provider)\n")]},
    {"id": "X46", "what": "a removed account can be activated", "tests": UNIT,
     "edits": [(S + "brain_admin.py",
                "        last = book.last_recorded(provider)\n        if row is None or row.removed_utc_ns is not None:\n",
                "        last = book.last_recorded(provider)\n        if row is None:\n")]},
    {"id": "X47", "what": "remove/signout/sign-in prechecks accept a removed account", "tests": UNIT,
     "edits": [(S + "brain_admin.py",
                "        row = book.account(provider, account)\n"
                "        if row is None or row.removed_utc_ns is not None:\n"
                '            raise ActionRefusedError("ACCOUNT_REFUSED")\n'
                "        terms = _shown_terms(row)\n",
                "        row = book.account(provider, account)\n"
                "        if row is None:\n"
                '            raise ActionRefusedError("ACCOUNT_REFUSED")\n'
                "        terms = _shown_terms(row)\n")]},
    # ---- this round's new code ----
    {"id": "N01", "what": "brain.account.add journals no plan (version1 record)", "tests": UNIT,
     "edits": [(S + "brain_admin.py", V2_ADD, "")]},
    {"id": "N02", "what": "enable journals the add-time chip, not the register's chip now", "tests": UNIT,
     "edits": [(S + "brain_admin.py", "        return row.account_id, register.status\n",
                "        return row.account_id, row.terms_status\n")]},
    {"id": "N03", "what": "enable accepts a plan the register no longer lists", "tests": UNIT,
     "edits": [(S + "brain_admin.py",
                "        if register is None:\n"
                '            raise ActionRefusedError("TERMS_RECORD_REQUIRED")\n'
                "        return row.account_id, register.status\n",
                "        if register is None:\n"
                "            return row.account_id, row.terms_status\n"
                "        return row.account_id, register.status\n")]},
    {"id": "N17", "what": "enable of a version1 add (no plan) is refused", "tests": UNIT,
     "edits": [(S + "brain_admin.py",
                "        if row.plan is None:\n"
                "            # A version1 add journaled no plan: its add-time chip is all that was shown.\n"
                "            return row.account_id, row.terms_status\n", "")]},
    {"id": "N18", "what": "a version1 add's records show no chip (no add-time fallback)", "tests": UNIT,
     "edits": [(S + "brain_admin.py",
                "    return row.terms_status if register is None else register.status\n",
                "    return None if register is None else register.status\n")]},
    {"id": "N04", "what": "account-scoped generic verbs journal no terms chip", "tests": UNIT,
     "edits": [(S + "brain_admin.py", "        terms = _shown_terms(row)\n", "        terms = None\n")]},
    {"id": "N05", "what": "the sign-in code record journals no terms chip", "tests": UNIT,
     "edits": [(S + "brain_admin.py",
                "                terms_status=_shown_terms(row),\n                switch_reason=None,\n"
                "                code_chars=len(native.code),\n",
                "                terms_status=None,\n                switch_reason=None,\n"
                "                code_chars=len(native.code),\n")]},
    {"id": "N06", "what": "a code for a removed account is accepted", "tests": UNIT,
     "edits": [(S + "brain_admin.py",
                "        row = book.account(provider, account)\n"
                "        if row is None or row.removed_utc_ns is not None:\n"
                '            raise ActionRefusedError("ACCOUNT_REFUSED")\n'
                "        digest = book.digest()\n",
                "        row = book.account(provider, account)\n"
                "        if row is None:\n"
                '            raise ActionRefusedError("ACCOUNT_REFUSED")\n'
                "        digest = book.digest()\n")]},
    {"id": "N07", "what": "brain.roles.set may unset the forecaster of an enabled provider", "tests": UNIT,
     "edits": [(S + "brain_admin.py",
                "_MODEL_BOUND = frozenset({AdminVerb.PROVIDER_ENABLE, AdminVerb.ROLES_SET})\n",
                "_MODEL_BOUND = frozenset({AdminVerb.PROVIDER_ENABLE})\n")]},
    {"id": "N08", "what": "a canary may verify the active account only (no added-account path)", "tests": UNIT,
     "edits": [(A + "runtime.py", PROBE_SELECT,
                "            self._activation(provider, request.account_id)\n"
                "            if request.purpose is CallPurpose.PROBE\n"
                "            else self._activation(provider, request.account_id)\n")]},
    {"id": "N09", "what": "an added account's canary admits DECISION calls", "tests": UNIT,
     "edits": [(A + "runtime.py", CANARY_GATE,
                "            self._canaries.add((result.provider_id, result.account_id, result.model))\n")]},
    {"id": "N10", "what": "a canary may verify a removed account", "tests": UNIT,
     "edits": [(A + "runtime.py",
                "        row = book.account(provider, account)\n"
                "        if row is None or row.removed_utc_ns is not None:\n"
                '            raise RuntimeRefusedError("ACTIVE_ACCOUNT_REQUIRED")\n'
                "        return row.added_hash, 0\n",
                "        row = book.account(provider, account)\n"
                "        if row is None:\n"
                '            raise RuntimeRefusedError("ACTIVE_ACCOUNT_REQUIRED")\n'
                "        return row.added_hash, 0\n")]},
    {"id": "N11", "what": "AccountBook drops the journaled plan", "tests": UNIT,
     "edits": [(A + "accounts.py",
                "            plan = record.plan if type(record) is BrainAdminRecordV2 else None\n",
                "            plan = None\n")]},
    {"id": "N12", "what": "a version2 record accepts a plan on a verb other than account.add", "tests": UNIT,
     "edits": [(D + "brain_records.py",
                "        if self.verb is not AdminVerb.ACCOUNT_ADD:\n"
                '            raise ValueError("only brain.account.add records a vendor plan")\n', "")]},
    {"id": "N13", "what": "a version2 add accepts a plan of another provider", "tests": UNIT,
     "edits": [(D + "brain_records.py",
                "            or self.plan not in PLANS_OF[self.provider_id]\n", "")]},
    {"id": "N14", "what": "the accounts digest leaves the plan out", "tests": UNIT,
     "edits": [(A + "accounts.py",
                "                        None if row.plan is None else row.plan.value,\n", "")]},
    {"id": "N15", "what": "a missing socket directory leaks FileNotFoundError again", "tests": LOOP,
     "edits": [(S + "brain.py", PARENT_TRY,
                "    resolved, info = parent.resolve(strict=True), parent.lstat()\n")]},
    {"id": "N16", "what": "a canary context of an added account uses generation 1", "tests": UNIT,
     "edits": [(A + "runtime.py", "        return row.added_hash, 0\n", "        return row.added_hash, 1\n")]},
]


ACC = [T + "test_admin_accounts.py", T + "test_admin_account_rules.py"]
RT = [*ACC, T + "test_runtime.py"]
FOCUS: dict[str, list[str]] = {
    "M30a": [*ACC, T + "test_budget.py"],
    "M30b": RT,
    "M32a": RT,
    "M32a-hidden": RT,
    "M33": [*ACC, T + "test_budget.py"],
    "M33-hidden": [*ACC, T + "test_budget.py"],
    "M69": [*LOOP, T + "test_link_server.py"],
    "M70a": [*LOOP, T + "test_link_server.py"],
    "M70b": [*LOOP, T + "test_link_server.py", T + "test_runtime.py"],
    "M71": [*LOOP, T + "test_runtime.py"],
    "M78a": [*ACC, T + "test_adminwire.py"],
    "M78b": [*ACC, T + "test_admin.py"],
    "X12": RT, "X13": RT, "X14": RT, "X16": RT, "X17": RT, "X18": RT, "X39": RT,
    "X27b": [T + "test_adminwire.py"],
    "N08": RT, "N09": RT, "N10": RT, "N16": RT,
    "N12": [T + "test_record_v2.py"],
    "N13": [T + "test_record_v2.py"],
    "N15": LOOP,
}
"""Focused files per mutant (Docker slots are shared); a survivor is re-run on ALL."""
for _mutant in M:
    _mutant["tests"] = FOCUS.get(str(_mutant["id"]), ACC)


def run_gate(copy: Path, tests: list[str], log: Path) -> dict[str, object]:
    command = ["C:/Python314/python.exe", "-I", "scripts/linux_gate.py", "pytest", "--leg", "B",
               "--", *tests, "-q", "-p", "no:cacheprovider"]
    result = subprocess.run(command, cwd=copy, capture_output=True, text=True, check=False)
    text = result.stdout + result.stderr
    log.write_text(text, encoding="utf-8")
    found = re.search(r'"outcomes": (\{[^}]*\})', text)
    outcomes = json.loads(found.group(1)) if found else None
    failed = sorted({line.split(" - ")[0] for line in text.splitlines()
                     if line.startswith(("FAILED ", "ERROR "))})
    verdict = "GREEN" if "GREEN adhoc" in text else "RED" if "RED adhoc" in text else "NONE"
    return {"exit": result.returncode, "verdict": verdict, "outcomes": outcomes, "failed": failed}


def apply(copy: Path, mutant: dict[str, object]) -> dict[str, bytes]:
    originals: dict[str, bytes] = {}
    for name, old, new in mutant["edits"]:  # type: ignore[attr-defined]
        path = copy / name
        originals.setdefault(name, path.read_bytes())
        text = path.read_bytes().decode("utf-8")
        if text.count(old) != 1:
            for key, data in originals.items():
                (copy / key).write_bytes(data)
            raise SystemExit(f"{mutant['id']}: snippet count {text.count(old)} in {name}")
        path.write_bytes(text.replace(old, new).encode("utf-8"))
    return originals


def diff(copy: Path, originals: dict[str, bytes]) -> str:
    parts: list[str] = []
    for name, data in originals.items():
        parts.extend(difflib.unified_diff(
            data.decode("utf-8").splitlines(keepends=True),
            (copy / name).read_bytes().decode("utf-8").splitlines(keepends=True),
            fromfile="a/" + name, tofile="b/" + name))
    return "".join(parts)


def restore(copy: Path, source: Path, originals: dict[str, bytes]) -> bool:
    ok = True
    for name, data in originals.items():
        (copy / name).write_bytes(data)
        ok = ok and hashlib.sha256((copy / name).read_bytes()).digest() == hashlib.sha256(
            (source / name).read_bytes()).digest()
    return ok


def main() -> int:
    source, copy, evidence = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    rest = sys.argv[4:]
    dry = "--dry" in rest
    named = [a for a in rest if a.startswith("--table=")]
    chosen = [a for a in rest if a != "--dry" and a not in named]
    selected = [m for m in M if not chosen or m["id"] in chosen]
    logs, diffs = evidence / "logs", evidence / "diffs"
    logs.mkdir(parents=True, exist_ok=True)
    diffs.mkdir(parents=True, exist_ok=True)
    for mutant in selected:  # every snippet must match once before any run; diffs written
        originals = apply(copy, mutant)
        (diffs / f"{mutant['id']}.diff").write_text(diff(copy, originals), encoding="utf-8")
        if not restore(copy, source, originals):
            raise SystemExit(f"{mutant['id']}: dry restore not byte-exact")
    print("dry check ok:", len(selected), flush=True)
    if dry:
        return 0
    table = evidence / (named[0].split("=", 1)[1] if named else "mutations.json" if not chosen else "mutations-rerun.json")
    results: list[dict[str, object]] = []
    if not chosen:
        base = run_gate(copy, ALL, logs / "BASELINE.log")
        results.append({"mutant": "BASELINE", "tests": ALL, **base})
        print("BASELINE", base["verdict"], base["outcomes"], flush=True)
    for mutant in selected:
        originals = apply(copy, mutant)
        try:
            outcome = run_gate(copy, mutant["tests"], logs / f"{mutant['id']}.log")  # type: ignore[arg-type]
        finally:
            restored = restore(copy, source, originals)
        killed = outcome["verdict"] == "RED" and bool(outcome["failed"])
        row = {"mutant": mutant["id"], "what": mutant["what"], "files": sorted(originals),
               "diff": f"diffs/{mutant['id']}.diff", "tests": mutant["tests"], **outcome,
               "killed": killed, "restored_byte_exact": restored}
        results.append(row)
        print(mutant["id"], "KILLED" if killed else "SURVIVED", outcome["outcomes"],
              len(outcome["failed"]), "restored" if restored else "NOT RESTORED", flush=True)
        table.write_text(json.dumps(results, indent=2), encoding="utf-8")
    table.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
