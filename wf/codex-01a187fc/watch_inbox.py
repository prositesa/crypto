"""Codex/Root inbox: new or changed HANDOFF lines addressed to Codex on origin/main.

usage: python -I watch_inbox.py --seed       record the current lines as seen (first run only)
       python -I watch_inbox.py --once       print new lines now; exit 0 if any, 1 if none
       python -I watch_inbox.py --loop [S]   wait (every S s, default 90) until something new, print, exit 0
       python -I watch_inbox.py --ack        after answering: mark the current lines as seen
A copy of Claude's _wf/claude-85437152/watch_inbox.py with Codex's names; state in ./inbox/.
"""
import hashlib, re, subprocess, sys, time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO = "C:/Users/NSDAA/CRYPTO"
STATE = Path(REPO) / "_wf" / "codex-01a187fc" / "inbox"
STATE.mkdir(parents=True, exist_ok=True)
SEEN, NEW = STATE / "seen.txt", STATE / "inbox_new.txt"
PATTERN = re.compile(r"TO CODEX|TO ROOT|FOR ROOT|FOR CODEX|RELEASED TO (CODEX|ROOT)|ANSWER [^:]* TO ROOT|MERGE ACK", re.I)
OWN = re.compile(r"^- \*\*ROOT|^- \*\*P[0-9]+ .*\(Root|^\| [^|]*\| Root ?01a187fc")

def lines():
    subprocess.run(["git", "-C", REPO, "fetch", "-q", "origin", "main"], capture_output=True)
    text = subprocess.run(["git", "-C", REPO, "show", "origin/main:docs/HANDOFF.md"], capture_output=True, text=True, encoding="utf-8").stdout
    return [l for l in text.splitlines() if PATTERN.search(l) and not OWN.search(l)]

def h(line):
    return hashlib.sha256(line.encode("utf-8")).hexdigest()[:20]

seen = set(SEEN.read_text(encoding="utf-8").split()) if SEEN.exists() else set()
if "--seed" in sys.argv or "--ack" in sys.argv:
    SEEN.write_text("\n".join(sorted(seen | {h(l) for l in lines()})), encoding="utf-8")
    print("seen updated"); sys.exit(0)
loop = "--loop" in sys.argv
interval = int(sys.argv[sys.argv.index("--loop") + 1]) if loop and len(sys.argv) > sys.argv.index("--loop") + 1 else 90
while True:
    new = [l for l in lines() if h(l) not in seen]
    if new:
        NEW.write_text("\n".join(new), encoding="utf-8")
        print(f"{len(new)} new or changed line(s) addressed to Codex/Root:")
        for l in new: print("-", l[:700])
        sys.exit(0)
    if not loop:
        print("nothing new"); sys.exit(1)
    time.sleep(interval)
