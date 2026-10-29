"""B7 adversarial review: named + own mutants on a scratch COPY (never the worktree).

Usage: python -I mutate_review.py <worktree> <copy-dir> <evidence-json> [--dry] [mutant-id ...]
Each edit must match exactly once in the current text; originals are restored and checked
byte-exact against the worktree after every run. Linux gate pytest leg B only.
A failure in tests/unit/brain/test_review_b7_kills.py is a REVIEW kill; any other failing
test is a SLICE kill.
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

A = "src/trader/agent/brain/"
S = "src/trader/sys/service/"
D = "src/trader_domain/"
KILL_FILE = "tests/unit/brain/test_review_b7_kills.py"
TESTS = [
    "tests/integration/brain/test_core_runner_loopback.py",
    "tests/unit/brain/test_admin_accounts.py",
    "tests/unit/brain/test_admin.py",
    "tests/unit/brain/test_adminwire.py",
    "tests/unit/brain/test_budget.py",
    "tests/unit/brain/test_link_server.py",
    "tests/unit/brain/test_runtime.py",
    KILL_FILE,
]

QUOTA_LINE = (
    "            self._transition(result, ProviderBookState.QUOTA, "
    "until=result.quota_until_utc_ns)\n"
)
# Engineer's M32a verbatim (contains the names the static test looks for).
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
# Review variant: same behaviour, names hidden from the static AST/text checks.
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
LEDGER_RESET_HIDDEN = LEDGER_RESET.replace(
    "AdminVerb.ACCOUNT_ACTIVATE", "getattr(AdminVerb, 'ACCOUNT_' + 'ACTIVATE')"
)
CODE_DEVICE = (
    "                verb=AdminVerb.SIGNIN_CODE,\n"
    '                actor="HUMAN",\n'
    "                device_id=native.device_id,\n"
)
TERMS_REFUSAL = (
    "        if row is None or row.removed_utc_ns is not None or row.terms_status is None:\n"
    '            raise ActionRefusedError("TERMS_RECORD_REQUIRED")\n'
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
    "        entry = runtime.journal.append(BrainAdminRecord.model_validate(record.body(), "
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

M: list[dict[str, object]] = [
    # ---- the slice's named mutations (engineer's edits, re-run) ----
    {"id": "M30a", "what": "QUOTA retried: reserve no longer parks a QUOTA account",
     "edits": [(A + "budget.py", "        self._parked(entries, held.provider_id, held.account_id, now)\n", "")]},
    {"id": "M30b", "what": "QUOTA retried: a QUOTA result leaves no QUOTA state",
     "edits": [(A + "runtime.py", QUOTA_LINE, "            pass\n")]},
    {"id": "M32a", "what": "automatic switch on QUOTA (engineer's text, names visible)",
     "edits": [(A + "runtime.py", QUOTA_LINE, AUTO_SWITCH)]},
    {"id": "M32a-hidden", "what": "automatic switch on QUOTA with the static-test names hidden",
     "edits": [(A + "runtime.py", QUOTA_LINE, AUTO_SWITCH_HIDDEN)]},
    {"id": "M32b", "what": "a switch while in QUOTA applies at once (no C13 deferral)",
     "edits": [(A + "accounts.py", "        if reason is not SwitchReason.BLOCKED and old is not None:\n",
                "        if False:\n")]},
    {"id": "M33", "what": "a switch resets the provider ledger (engineer's text)",
     "edits": [(A + "budget.py", VIEW_CALLS, LEDGER_RESET)]},
    {"id": "M33-hidden", "what": "a switch resets the provider ledger, static names hidden",
     "edits": [(A + "budget.py", VIEW_CALLS, LEDGER_RESET_HIDDEN)]},
    {"id": "M62a", "what": "the sign-in code journaled as device_id",
     "edits": [(S + "brain_admin.py", CODE_DEVICE,
                CODE_DEVICE.replace("device_id=native.device_id", "device_id=native.code"))]},
    {"id": "M62b", "what": "the sign-in code printed to stdout",
     "edits": [(S + "brain_admin.py", SIGNIN_CODE_CALL,
                '        print("signin code", native.code)\n' + SIGNIN_CODE_CALL)]},
    {"id": "M62c", "what": "the sign-in code logged at WARNING",
     "edits": [(S + "brain_admin.py", SIGNIN_CODE_CALL,
                "        __import__('logging').getLogger('trader.brain').warning("
                "'signin code %s', native.code)\n" + SIGNIN_CODE_CALL)]},
    {"id": "M69", "what": "core accepts uid 1000 or 1002 on brain.sock",
     "edits": [(S + "server.py", "        self._allowed = frozenset(RUNNER_UID_OF.values())\n",
                "        self._allowed = frozenset({*RUNNER_UID_OF.values(), 1000, 1002})\n")]},
    {"id": "M70a", "what": "a second connection from the same uid accepted by the listener",
     "edits": [(S + "server.py", "            if uid not in self._allowed or uid in self._peers:\n",
                "            if uid not in self._allowed:\n")]},
    {"id": "M70b", "what": "a second connection accepted by listener AND runtime",
     "edits": [(S + "server.py", "            if uid not in self._allowed or uid in self._peers:\n",
                "            if uid not in self._allowed:\n"),
               (A + "runtime.py",
                "        if RUNNER_UID_OF.get(provider) != uid or provider in self._sessions:\n",
                "        if RUNNER_UID_OF.get(provider) != uid:\n")]},
    {"id": "M71", "what": "an unsolicited result matched to any open call",
     "edits": [(A + "runtime.py", "        pending = self._pending.get(native.request_id)\n",
                "        pending = self._pending.get(native.request_id) or next("
                "iter(self._pending.values()), None)\n"),
               (A + "runtime.py", "        del self._pending[native.request_id]\n",
                "        del self._pending[pending.debit.request_id]\n")]},
    {"id": "M75a", "what": "enable without a terms record (status defaults to ALLOWED)",
     "edits": [(S + "brain_admin.py", TERMS_REFUSAL,
                "        if row is None or row.removed_utc_ns is not None or row.terms_status is None:\n"
                "            return (None if active is None else active.account_id), "
                "TermsStatus.ALLOWED  # type: ignore[return-value]\n")]},
    {"id": "M75b", "what": "account.add on a plan without a register row falls back to a row",
     "edits": [(S + "brain_admin.py", CATALOG_IMPORT,
                CATALOG_IMPORT.replace("terms_of\n", "terms_of, PLANS_OF\n")),
               (S + "brain_admin.py", REGISTER,
                "            register = None if native.plan is None else (terms_of(provider, "
                "native.plan) or terms_of(provider, PLANS_OF[provider][0]))\n")]},
    {"id": "M78a", "what": "a brain.* GO LIVE verb added",
     "edits": [(D + "brain_records.py", '    CLI_ACTIVATE = "brain.cli.activate"\n',
                '    CLI_ACTIVATE = "brain.cli.activate"\n    GO_LIVE = "brain.golive"\n')]},
    {"id": "M78b", "what": "a risk.limits key admitted to the brain.cycle.set scope",
     "edits": [(S + "brain_admin.py", KEYS_IMPORT,
                "from trader.config.keys import (\n    PROVIDER_ENABLED_KEYS,\n"
                "    RISK_MAX_RISK_PER_TRADE_FRACTION,\n    default_registry,\n)\n"),
               (S + "brain_admin.py", "_CYCLE_KEYS = (\n    *_LEGACY_CYCLE_KEYS,\n",
                "_CYCLE_KEYS = (\n    RISK_MAX_RISK_PER_TRADE_FRACTION,\n    *_LEGACY_CYCLE_KEYS,\n")]},
    # ---- review's own mutants on the new B7 code ----
    {"id": "X01", "what": "C13 projection ignores a provider-wide QUOTA row",
     "edits": [(A + "accounts.py",
                "    rows = [states[key] for key in (None, account) if key in states]\n",
                "    rows = [states[key] for key in (account,) if key in states]\n")]},
    {"id": "X02", "what": "C13 deferral uses the EARLIEST of several published resets",
     "edits": [(A + "accounts.py",
                "    return True, max(row.until_utc_ns for row in active if row.until_utc_ns is not None)\n",
                "    return True, min(row.until_utc_ns for row in active if row.until_utc_ns is not None)\n")]},
    {"id": "X03", "what": "a published-reset deferral ends early when the old account leaves QUOTA",
     "edits": [(A + "accounts.py",
                "        if pending.effective_utc_ns is None and not _quota(rows, old, record.at_utc_ns)[0]:\n",
                "        if not _quota(rows, old, record.at_utc_ns)[0]:\n")]},
    {"id": "X04", "what": "AccountBook._at forgets a switch that took effect before a later one",
     "edits": [(A + "accounts.py", AT_BLOCK, "            pending = None\n")]},
    {"id": "X05", "what": "account digest ignores removal (remove record before == after)",
     "edits": [(A + "accounts.py", "                        row.removed_utc_ns,\n", "")]},
    {"id": "X06", "what": "the account in effect can be removed (only a waiting one is bound)",
     "edits": [(S + "brain_admin.py",
                "            bound = (book.current(provider, now), book.waiting(provider, now))\n",
                "            bound = (book.waiting(provider, now),)\n")]},
    {"id": "X07", "what": "24 h minimum measured from the account in effect, not the last recorded switch",
     "edits": [(S + "brain_admin.py", "        last = book.last_recorded(provider)\n",
                "        last = book.current(provider, now)\n")]},
    {"id": "X08", "what": "first activation of a DISABLED/NOT_INSTALLED/UNAVAILABLE account allowed",
     "edits": [(S + "brain_admin.py",
                "            if state is not None and state.state in _UNUSABLE_STATES:\n",
                "            if False:\n")]},
    {"id": "X09", "what": "a switch target in QUOTA accepted",
     "edits": [(S + "brain_admin.py",
                "_SWITCH_TARGET_STATES = frozenset({ProviderBookState.OK, ProviderBookState.OK_WARN})\n",
                "_SWITCH_TARGET_STATES = frozenset(\n    {ProviderBookState.OK, ProviderBookState.OK_WARN, "
                "ProviderBookState.QUOTA}\n)\n")]},
    {"id": "X10", "what": "sign-in code relayed BEFORE its durable BRAIN_ADMIN record",
     "edits": [(S + "brain_admin.py", "        )\n" + SIGNIN_CODE_CALL + "        return self._action_reply(",
                "        )\n        return self._action_reply("),
               (S + "brain_admin.py",
                "        digest = AccountBook.of(runtime.journal).digest()\n        entry = runtime.journal.append(\n",
                "        digest = AccountBook.of(runtime.journal).digest()\n" + SIGNIN_CODE_CALL
                + "        entry = runtime.journal.append(\n")]},
    {"id": "X11", "what": "sign-in cancel effect BEFORE its durable BRAIN_ADMIN record",
     "edits": [(S + "brain_admin.py", CANCEL_EFFECT, ""),
               (S + "brain_admin.py", ACTION_APPEND,
                CANCEL_EFFECT.replace("        elif ", "        if ") + ACTION_APPEND)]},
    {"id": "X12", "what": "signout keeps the signed-out account's canary",
     "edits": [(A + "runtime.py",
                "        self._canaries = {row for row in self._canaries if row[:2] != (provider, account)}\n",
                "")]},
    {"id": "X13", "what": "a recorded switch keeps the provider's canaries",
     "edits": [(A + "runtime.py",
                '        """A recorded switch changes the context; every canary of the provider re-runs."""\n'
                "        self._canaries = {row for row in self._canaries if row[0] is not provider}\n",
                '        """A recorded switch changes the context; every canary of the provider re-runs."""\n')]},
    {"id": "X14", "what": "detach keeps the detached runner's sign-ins",
     "edits": [(A + "runtime.py",
                "            self._signins = {k: v for k, v in self._signins.items() if v.runner is not session}\n",
                "")]},
    {"id": "X16", "what": "an undeliverable relay frame leaves its sign-in open",
     "edits": [(A + "runtime.py",
                "                if view is not None and view.state not in SIGNIN_FINAL_STATES:\n"
                "                    self._finish_signin(view, SignInState.FAILED)\n",
                "                pass\n")]},
    {"id": "X17", "what": "core URL host check only in WAITING_USER",
     "edits": [(A + "runtime.py", "        if native.url is not None and (\n",
                "        if native.url is not None and native.state is SignInState.WAITING_USER and (\n")]},
    {"id": "X18", "what": "sign-in event provider/account binding to its session not checked",
     "edits": [(A + "runtime.py",
                "            or (view.provider_id, view.account_id) != (native.provider_id, native.account_id)\n",
                "")]},
    {"id": "X36", "what": "signout precheck of a live runner removed (record before refusal)",
     "edits": [(S + "brain_admin.py",
                "        elif native.verb is AdminVerb.ACCOUNT_SIGNOUT:\n            runtime.runner_session(provider)\n",
                "        elif native.verb is AdminVerb.ACCOUNT_SIGNOUT:\n            pass\n")]},
    {"id": "X39", "what": "a code accepted in any open state that asks for a paste",
     "edits": [(A + "runtime.py",
                "            view.state is not SignInState.WAITING_USER\n            or not view.needs_paste\n",
                "            not view.needs_paste\n")]},
    {"id": "X40", "what": "enable shows the terms of the LAST recorded (maybe waiting) account",
     "edits": [(S + "brain_admin.py",
                "        active = book.current(provider, self._runtime.clock.now_utc_ns())\n",
                "        active = book.last_recorded(provider)\n")]},
    {"id": "X46", "what": "a removed account can be activated",
     "edits": [(S + "brain_admin.py",
                "        last = book.last_recorded(provider)\n        if row is None or row.removed_utc_ns is not None:\n",
                "        last = book.last_recorded(provider)\n        if row is None:\n")]},
    {"id": "X47", "what": "remove/signout/sign-in prechecks accept a removed account",
     "edits": [(S + "brain_admin.py",
                "        row = book.account(provider, account)\n"
                "        if row is None or row.removed_utc_ns is not None:\n"
                '            raise ActionRefusedError("ACCOUNT_REFUSED")\n'
                "        if native.verb is AdminVerb.ACCOUNT_REMOVE:\n",
                "        row = book.account(provider, account)\n"
                "        if row is None:\n"
                '            raise ActionRefusedError("ACCOUNT_REFUSED")\n'
                "        if native.verb is AdminVerb.ACCOUNT_REMOVE:\n")]},
    {"id": "X27b", "what": "wire accepts an action with only SOME of its verb's fields",
     "edits": [(D + "brain_adminwire.py", "        if given != _ACTION_FIELDS.get(self.verb):\n",
                "        if not given or not given <= _ACTION_FIELDS.get(self.verb, frozenset()):\n")]},
    {"id": "X22", "what": "calibrator: a reset between frames is refused, not a detach",
     "edits": [(S + "server.py", '            first = b""\n', "            raise\n")]},
    {"id": "A9", "what": "calibrator: a deferred switch applies one ns after its reset",
     "edits": [(A + "accounts.py", "            and pending.effective_utc_ns <= now\n",
                "            and pending.effective_utc_ns < now\n")]},
]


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
    chosen = {a for a in rest if a != "--dry"}
    selected = [m for m in M if not chosen or m["id"] in chosen]
    logs = evidence.parent / "logs"
    logs.mkdir(exist_ok=True)
    for mutant in selected:  # every snippet must match once before any run
        originals = apply(copy, mutant)
        if not restore(copy, source, originals):
            raise SystemExit(f"{mutant['id']}: dry restore not byte-exact")
    print("dry check ok:", len(selected), flush=True)
    if dry:
        return 0
    results: list[dict[str, object]] = []
    if not chosen:
        base = run_gate(copy, TESTS, logs / "BASELINE.log")
        results.append({"mutant": "BASELINE", "tests": TESTS, **base})
        print("BASELINE", base["verdict"], base["outcomes"], flush=True)
    for mutant in selected:
        originals = apply(copy, mutant)
        try:
            outcome = run_gate(copy, TESTS, logs / f"{mutant['id']}.log")
        finally:
            restored = restore(copy, source, originals)
        failed = outcome["failed"]  # type: ignore[assignment]
        slice_failed = [f for f in failed if KILL_FILE not in f]
        review_failed = [f for f in failed if KILL_FILE in f]
        if outcome["verdict"] != "RED":
            status = "SURVIVED"
        elif slice_failed:
            status = "KILLED_BY_SLICE"
        elif review_failed:
            status = "SURVIVED_SLICE_KILLED_BY_REVIEW"
        else:
            status = "RED_NO_TEST_NAMED"
        row = {"mutant": mutant["id"], "what": mutant["what"], "files": sorted(originals),
               **outcome, "slice_failed": slice_failed, "review_failed": review_failed,
               "status": status, "restored_byte_exact": restored}
        results.append(row)
        print(mutant["id"], status, outcome["outcomes"], "slice:", len(slice_failed),
              "review:", len(review_failed), flush=True)
        evidence.write_text(json.dumps(results, indent=2), encoding="utf-8")
    evidence.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
