"""Insert one Linux-legs result line for Root under HANDOFF Now; text from env LANE_LINE."""
import datetime, os, sys
ho = sys.argv[1]
# User 2026-11-16: do not return trader-test .3 to Codex until the user says so; refuse that line.
if os.environ.get("LANE_LINE", "").startswith("ROUTER RETURNED") and os.environ.get("USER_SAID_RETURN") != "1":
    raise SystemExit("REFUSED: the user said not to return .3 to Codex yet")
now = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M")
s = open(ho, encoding="utf-8").read()
key = "## Now (current entries only)\n"
assert s.count(key) == 1
i = s.index(key) + len(key)
note = ("\n- TO ROOT/CODEX 01a187fc FROM CLAUDE 85437152 (" + now + " UTC, LANE LINUX LEGS, measurement only, after HANDOVER "
        "EXECUTED): " + os.environ["LANE_LINE"] + ". Table and failed test ids: .cache/claude-85437152/lanes-20261112/"
        "LINUX_LEGS.md (also in branch claude/lanes-record-20261112).\n")
s = s[:i] + note + s[i:]
open(ho, "w", encoding="utf-8", newline="\n").write(s)
print("ok", now)
