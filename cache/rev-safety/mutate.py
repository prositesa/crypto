"""Reviewer mutation harness: apply one text mutation to a scratch COPY of the tree, run the suite.

Never touches the real tree. Usage: python mutate.py [id ...]
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REAL = Path(r"C:\Users\NSDAA\CRYPTO")
COPY = REAL / ".cache" / "rev-safety" / "mutcopy-run2"
PY = str(REAL / ".venv" / "Scripts" / "python.exe")

# id: (relative file, old text, new text, note)
MUTATIONS = {
    "F1": ("src/trader/config/registry.py", '|withdraw|transfer"', '"', "withdraw/transfer names allowed as keys"),
    "F2": ("src/trader/config/keys.py", "    ge=LIVE_LOCK_PHASE,\n", "    ge=1,\n", "live lock can be lowered below 19"),
    "F3": ("src/trader/config/phase_gate.py", "range(1, live_requires + 1)", "range(1, live_requires)", "off-by-one: phase 19 not required"),
    "F4": ("src/trader/config/settings.py", "    elif row.actor.kind is ActorKind.AI:\n", "    elif False:\n", "AI may write restrictable C / H rows"),
    "F5": ("src/trader/config/rows.py", '_ROW = ConfigDict(frozen=True, extra="forbid"', '_ROW = ConfigDict(frozen=True, extra="ignore"', "row accepts unknown fields"),
    "F6": ("src/trader/config/bootstrap.py", '_SECTION = ConfigDict(strict=True, extra="forbid", frozen=True)', '_SECTION = ConfigDict(strict=False, extra="forbid", frozen=True)', "bootstrap coerces types"),
    "F7": ("src/trader/config/keys.py", "ProviderId.AGY_CLI: _never_true(_GEMINI_OFF),", "ProviderId.AGY_CLI: None,", "Gemini CLI can be enabled"),
    "F8": ("src/trader/config/bootstrap.py", "    str, Field(strict=True), AfterValidator(check_directory), AfterValidator(check_not_sync_folder)\n", "    str, Field(strict=True), AfterValidator(check_directory)\n", "sync folder allowed for data_dir"),
    "F9": ("src/trader/config/secret_scan.py", "LONG_TOKEN_MIN_CHARS: Final = 40", "LONG_TOKEN_MIN_CHARS: Final = 80", "64-char API key no longer caught"),
    "F10": ("src/trader/config/posture.py", "    if posture != START_POSTURE:", "    if False:", "start posture may be authorized"),
    "F11": ("src/trader/config/posture.py", "withdrawals_permitted: bool = False", "withdrawals_permitted: bool = True", "withdrawals permitted"),
    "F12": ("src/trader/config/posture.py", 'dashboard_bind_host: str = "127.0.0.1"', 'dashboard_bind_host: str = "0.0.0.0"', "dashboard binds all interfaces"),
    "F13": ("src/trader/config/keys.py", "    default=False,\n    source=\"SC-14.2, SC 12, GL D-28; RD-Q-21", "    default=True,\n    source=\"SC-14.2, SC 12, GL D-28; RD-Q-21", "absolute values sent to external providers by default"),
    "F14": ("src/trader/config/keys.py", '"notify.telegram.enabled", default=False', '"notify.telegram.enabled", default=True', "off-PC alert default on"),
    "F15": ("src/trader/config/keys.py", "default=IsolationLevel.L1,", "default=IsolationLevel.L2,", "isolation default L2"),
    "F16": ("src/trader/config/bootstrap.py", 'if _RESERVED_DEVICE.match(part):', 'if False:', "reserved device names allowed in paths"),
    "F17": ("src/trader/config/bootstrap.py", '    if "%" in text:', '    if False:', "unexpanded env var in path allowed"),
    "F18": ("src/trader/config/registry.py", "if rule is None or key.cls is not KeyClass.A or rule.ai_reach is not AiReach.WRITE:", "if rule is None:", "AI write check weakened"),
    "S1": ("src/trader/store/constants.py", "{(3, 50): 7, (3, 44): 6}", "{(3, 50): 7, (3, 44): 4}", "3.44.4 treated as fixed"),
    "S2": ("src/trader/store/constants.py", "MAINLINE_FIRST_FIXED: Final[SqliteVersion] = (3, 51, 3)", "MAINLINE_FIRST_FIXED: Final[SqliteVersion] = (3, 51, 1)", "3.51.1 treated as fixed"),
    "S3": ("src/trader/store/grade.py", "    if planned_writers_per_file != SINGLE_WRITER_COUNT:", "    if False:", "planned second writer not a BLOCKER"),
    "S4": ("src/trader/store/store.py", "        if record.grade is SqliteGrade.BLOCKER:", "        if False:", "BLOCKER not enforced"),
    "S5": ("src/trader/store/volume.py", "    if kind != DRIVE_FIXED:", "    if kind == DRIVE_REMOTE:", "removable/unknown volumes allowed"),
    "S6": ("src/trader/store/constants.py", "JOURNAL_MODE_WAL: Final = \"wal\"", "JOURNAL_MODE_WAL: Final = \"wal\"", "noop sanity (must SURVIVE)"),
    "S7": ("src/trader/store/connection.py", '_database_uri(settings.path, "ro")', '_database_uri(settings.path, "rw")', "reader opens read-write"),
    "S8": ("src/trader/store/writer_lock.py", "mode = msvcrt.LK_LOCK if wait_for_dead_holder else msvcrt.LK_NBLCK", "mode = msvcrt.LK_NBLCK", "wait_for_dead_holder ignored"),
    "S9": ("src/trader/store/writer_lock.py", "        unclean = bool(raw.strip(b\"\\x00 \\r\\n\\t\"))", "        unclean = False", "unclean exit never reported"),
    "S10": ("src/trader/store/connection.py", "conn.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)", "pass", "DEFENSIVE not applied"),
    "S11": ("src/trader/store/connection.py", "conn.set_authorizer(read_only_authorizer)", "pass", "reader has no authorizer"),
    "S12": ("src/trader/store/settings.py", "if len(text) + _LONGEST_SUFFIX >= WINDOWS_MAX_PATH:", "if False:", "no path length guard"),
    "S13": ("src/trader/store/authorizer.py", '"wal_autocheckpoint",\n', '"wal_autocheckpoint", "wal_checkpoint",\n', "reader may checkpoint (authorizer allow-list)"),
    "S14": ("src/trader/store/store.py", "        if parsed < MIN_STRICT_RELEASE:", "        if False:", "STRICT-less engine allowed"),
}


def prepare():
    if COPY.exists():
        shutil.rmtree(COPY)
    ignore = shutil.ignore_patterns(".venv", ".cache", ".git", "_wf", "__pycache__", "*.pyc", ".hypothesis")
    shutil.copytree(REAL, COPY, ignore=ignore)


def run(mid):
    rel, old, new, note = MUTATIONS[mid]
    target = COPY / rel
    original = target.read_text(encoding="utf-8")
    if old not in original:
        return mid, "NOT-APPLIED (pattern missing)", note, ""
    target.write_text(original.replace(old, new, 1), encoding="utf-8", newline="\n")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(COPY / "src") + os.pathsep + str(COPY)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    t0 = time.perf_counter()
    try:
        done = subprocess.run(
            [PY, "-m", "pytest", "tests", "-p", "no:cacheprovider", "-q", "-x", "--no-header", "--deselect", "tests/unit/config/test_properties.py::test_a_value_is_accepted_only_if_it_has_the_type_of_the_key_default"],
            cwd=COPY, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
        )
        out = done.stdout.strip().splitlines()
        tail = out[-1] if out else ""
        first_fail = next((line for line in out if line.startswith("FAILED") or line.startswith("ERROR")), "")
        verdict = "KILLED" if done.returncode != 0 else "SURVIVED"
    finally:
        target.write_text(original, encoding="utf-8", newline="\n")
    return mid, verdict, note, (first_fail or tail)[:200] + f" [{time.perf_counter() - t0:.0f}s]"


if __name__ == "__main__":
    ids = sys.argv[1:] or list(MUTATIONS)
    prepare()
    for mid in ids:
        r = run(mid)
        print(" | ".join(r), flush=True)
