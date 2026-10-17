"""Mutation harness (scratch, under .cache/verdicts only).

Applies one textual mutation at a time to the PRISTINE COPY in .cache/verdicts/base, runs the
verdict-relevant tests there, records KILLED / SURVIVED / BROKEN, and restores the file. The real
tree (src/, tests/) is never touched.
"""

import hashlib
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(r"C:\Users\NSDAA\CRYPTO")
BASE = ROOT / ".cache" / "verdicts" / "base"
PY = ROOT / ".venv" / "Scripts" / "python.exe"
TEST_DIRS = ["tests/unit/ctl", "tests/unit/binance_read", "tests/unit/exchange_core"]

CHECKS = "src/trader/sys/preflight/checks.py"
MODELS = "src/trader_domain/exchange_models.py"
PARSE_ACCOUNT = "src/trader/adapters/binance/parse_account.py"
MODEL = "src/trader/sys/preflight/model.py"
EXIT_CODES = "src/trader/admin/ctl/exit_codes.py"
REPORT = "src/trader/sys/preflight/report.py"
RENDER = "src/trader/admin/ctl/render.py"


@dataclass(frozen=True)
class Mutation:
    mid: str
    what: str
    path: str
    old: str
    new: str


MUTATIONS = [
    Mutation("M01", "margin: an unrecognised margin type becomes PASS", CHECKS,
             "    if not unlisted and not unrecognised:\n",
             "    if not unlisted:\n"),
    Mutation("M02", "margin: a symbol the exchange did not list becomes PASS", CHECKS,
             "    if not unlisted and not unrecognised:\n",
             "    if not unrecognised:\n"),
    Mutation("M03", "apiTradingStatus: a recovery time still ahead no longer blocks", MODELS,
             "        return self.is_locked or self.recovery_pending(now_ms)\n",
             "        return self.is_locked\n"),
    Mutation("M04", "apiTradingStatus: recovery boundary '>' becomes '>='", MODELS,
             "        return recover is not None and recover > now_ms\n",
             "        return recover is not None and recover >= now_ms\n"),
    Mutation("M05", "apiTradingStatus parser: a missing plannedRecoverTime is accepted as none",
             PARSE_ACCOUNT,
             'non_zero_or_none(required(obj, "plannedRecoverTime"))',
             'non_zero_or_none(optional(obj, "plannedRecoverTime"))'),
    Mutation("M06", "apiTradingStatus parser: a non-boolean isLocked is coerced (unknown -> unlocked)",
             PARSE_ACCOUNT,
             '    if not isinstance(locked, bool):\n        raise ParseFailure(f"{where}.isLocked", "not_a_boolean")\n',
             '    locked = locked in (True, "true")\n'),
    Mutation("M07", "COIN-M: working orders no longer count against flat", MODELS,
             "        return not self.held_positions and not self.working_orders\n",
             "        return not self.held_positions\n"),
    Mutation("M08", "COIN-M: a short (negative) position row no longer counts as open", MODELS,
             '        """True when the quantity of this row is not zero."""\n        return self.position_amount != 0\n',
             '        """True when the quantity of this row is not zero."""\n        return self.position_amount > 0\n'),
    Mutation("M09", "COIN-M: FAIL downgraded to WARN", CHECKS,
             "        _COINM_TITLE,\n        CheckStatus.FAIL,\n",
             "        _COINM_TITLE,\n        CheckStatus.WARN,\n"),
    Mutation("M10", "model: UNKNOWN counts as a passing status", MODEL,
             "PASSING_STATUSES: Final = frozenset({CheckStatus.PASS, CheckStatus.WARN})",
             "PASSING_STATUSES: Final = frozenset({CheckStatus.PASS, CheckStatus.WARN, CheckStatus.UNKNOWN})"),
    Mutation("M10b", "exit code: a FAIL next to an UNKNOWN gives 3 instead of 1", EXIT_CODES,
             "    if report.failed:\n",
             "    if report.failed and not report.unknown:\n"),
    Mutation("M11", "listing: without an exchange time an unlisted delivery row counts as expired",
             CHECKS,
             "        elif today is None:\n            undecided.append(symbol)\n",
             "        elif today is None:\n            expired.append(symbol)\n"),
    Mutation("M12", "listing: TRADING symbols without a live row no longer raise the WARN", CHECKS,
             "    if cross.without_live_row:\n",
             "    if False and cross.without_live_row:\n"),
    Mutation("M13", "listing: no live book read becomes WARN instead of UNKNOWN", CHECKS,
             'CheckStatus.UNKNOWN,\n            observed=f"{len(info.symbols)} symbols, {trading} in status TRADING; no live book read",',
             'CheckStatus.WARN,\n            observed=f"{len(info.symbols)} symbols, {trading} in status TRADING; no live book read",'),
    Mutation("M14", "key model: withdrawals ON is only a WARN", CHECKS,
             "            _WITHDRAWALS: _MUST_BE_OFF,\n",
             "            _WITHDRAWALS: _HELD,\n"),
    Mutation("M15", "key model: BX-DC-14.key_model becomes a PASS", CHECKS,
             '        "One API key carries trading permissions",\n        CheckStatus.WARN,\n',
             '        "One API key carries trading permissions",\n        CheckStatus.PASS,\n'),
    Mutation("M16", "wording: the margin note tells the user to switch to ISOLATED", CHECKS,
             '    "CROSSED and ISOLATED both pass and nothing is asked of you."\n',
             '    "CROSSED and ISOLATED both pass and nothing is asked of you. Switch to Isolated margin."\n'),
    Mutation("M17", "wording: the single-key text tells the user to use a read-only key", RENDER,
             '    "so in the checks and cannot be silenced."\n',
             '    "so in the checks and cannot be silenced. Use a read-only key for status."\n'),
    Mutation("M18", "listing: a symbol the listing skipped no longer counts as listed", CHECKS,
             "    listed_symbols = {spec.symbol for spec in info.symbols} | set(skipped)\n",
             "    listed_symbols = {spec.symbol for spec in info.symbols}\n"),
    Mutation("M19", "report: the status report omits the listing check", REPORT,
             "        checks.check_status_listing(facts),\n", ""),
    Mutation("M20", "report: the status report omits the COIN-M check", REPORT,
             "        checks.check_coinm_flat(facts),\n", ""),
    Mutation("M21", "render: the verdict no longer names the WARN checks", RENDER,
             "    return [check.check_id for check in report.with_status(CheckStatus.WARN)]\n",
             "    return []\n"),
    Mutation("M22", "key checks: an unsent core flag of an all-off check passes", CHECKS,
             "    if unsaid:\n        return _result(\n            frame.check_id,\n            frame.title,\n            CheckStatus.UNKNOWN,\n",
             "    if False and unsaid:\n        return _result(\n            frame.check_id,\n            frame.title,\n            CheckStatus.UNKNOWN,\n"),
    Mutation("M23", "key checks: an unsent flag in a listed check is PASS", CHECKS,
             "            return self.stance.unsaid\n",
             "            return CheckStatus.PASS\n"),
    Mutation("M24", "margin: scope with no symbol passes", CHECKS,
             '    scope = facts.margin_scope\n    if not scope:\n        return _no_scope(CHECK_MARGIN_TYPE, title, required, sources)\n',
             '    scope = facts.margin_scope\n    if not scope:\n        return _result(CHECK_MARGIN_TYPE, title, CheckStatus.PASS, observed="none", required=required, sources=sources)\n'),
    Mutation("M25", "apiTradingStatus: an unread status (None) is PASS", CHECKS,
             "    status = facts.trading_status\n    if status is None:\n",
             "    status = facts.trading_status\n    if False and status is None:\n"),
]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_tests() -> tuple[int, str]:
    env = dict(os.environ)
    env.pop("PYTHONUTF8", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = f"{BASE / 'src'}{os.pathsep}{BASE}"
    proc = subprocess.run(  # noqa: S603
        [str(PY), "-m", "pytest", *TEST_DIRS, "-q", "-x", "-p", "no:cacheprovider"],
        cwd=BASE, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=900, check=False,
    )
    return proc.returncode, proc.stdout[-1500:] + proc.stderr[-300:]


def main() -> None:
    wanted = set(sys.argv[1:])
    results = []
    for mut in MUTATIONS:
        if wanted and mut.mid not in wanted:
            continue
        target = BASE / mut.path
        original = target.read_text(encoding="utf-8")
        before = digest(target)
        count = original.count(mut.old)
        if count != 1:
            results.append({"id": mut.mid, "what": mut.what, "status": f"ANCHOR x{count}"})
            print(mut.mid, "ANCHOR", count, flush=True)
            continue
        target.write_text(original.replace(mut.old, mut.new), encoding="utf-8", newline="")
        started = time.time()
        try:
            code, tail = run_tests()
        finally:
            target.write_text(original, encoding="utf-8", newline="")
        assert digest(target) == before, "restore failed"
        if code == 0:
            status = "SURVIVED"
        elif "error" in tail.lower() and "collecting" in tail.lower() or "SyntaxError" in tail:
            status = "BROKEN"
        else:
            status = "KILLED"
        failed = [ln for ln in tail.splitlines() if ln.startswith("FAILED")][:3]
        results.append({"id": mut.mid, "what": mut.what, "status": status, "code": code,
                        "secs": round(time.time() - started), "failed": failed})
        print(mut.mid, status, round(time.time() - started), failed[:1], flush=True)
    out = ROOT / ".cache" / "verdicts" / ("results_" + ("_".join(sorted(wanted)) or "all") + ".json")
    out.write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
