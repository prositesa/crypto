"""Wait for a new or changed HANDOFF line addressed to Claude on origin/main, then exit with it.

usage: python -I watch_inbox.py [--seed] [--interval S]
Every S seconds (default 90) it fetches origin/main and reads docs/HANDOFF.md. Lines that address
Claude (TO CLAUDE, RELEASED TO CLAUDE, Claude85437152:, MERGE ACK ...) are hashed; a hash not in
the seen file is new. --seed records the current lines as seen and exits. Otherwise the script
exits 0 as soon as something new appears, printing those lines and saving them to inbox_new.txt
beside the seen file, so the waiting assistant is woken by its own background-task notification.
The seen file is updated only when the reader re-runs with --ack after handling the lines.
"""
import hashlib, re, subprocess, sys, time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO = "C:/Users/NSDAA/CRYPTO"
STATE = Path(REPO) / "_wf" / "claude-85437152" / "inbox"
STATE.mkdir(parents=True, exist_ok=True)
SEEN, NEW = STATE / "seen.txt", STATE / "inbox_new.txt"
PATTERN = re.compile(r"TO CLAUDE|RELEASED TO CLAUDE|Claude ?85437152[:,]|FOR CLAUDE|MERGE ACK (GIVEN|TRUE|for)|ACK(ED)? (for|PR)", re.I)
OWN = re.compile(r"^- \*\*TO CODEX 01a187fc, FROM|^\| [^|]*\| Claude 85437152 / win-naji")

def lines():
    subprocess.run(["git", "-C", REPO, "fetch", "-q", "origin", "main"], capture_output=True)
    text = subprocess.run(["git", "-C", REPO, "show", "origin/main:docs/HANDOFF.md"], capture_output=True, text=True, encoding="utf-8").stdout
    return [l for l in text.splitlines() if PATTERN.search(l) and not OWN.search(l)]

def h(line):
    return hashlib.sha256(line.encode("utf-8")).hexdigest()[:20]

seen = set(SEEN.read_text(encoding="utf-8").split()) if SEEN.exists() else set()
if "--seed" in sys.argv or "--ack" in sys.argv:
    SEEN.write_text("\n".join(sorted(seen | {h(l) for l in lines()})), encoding="utf-8")
    print("seen updated")
    sys.exit(0)
interval = int(sys.argv[sys.argv.index("--interval") + 1]) if "--interval" in sys.argv else 90
while True:
    new = [l for l in lines() if h(l) not in seen]
    if new:
        NEW.write_text("\n".join(new), encoding="utf-8")
        print(f"{len(new)} new or changed line(s) addressed to Claude:")
        for l in new:
            print("-", l[:600])
        sys.exit(0)
    time.sleep(interval)
