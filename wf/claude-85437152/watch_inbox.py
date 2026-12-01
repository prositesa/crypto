"""Wait for a new or changed HANDOFF line addressed to Claude on origin/main, then exit with it.

usage: python -I watch_inbox.py --once        print the unread batch now; exit 0 if any, 1 if none, 2 if git failed
       python -I watch_inbox.py --loop [S]    wait (every S s, default 90) for an unread batch, print, exit 0
       add --recipient codex-p6              use the isolated P6 recipient/state, not Claude's inbox
       add --recipient codex-p9              use the isolated P9 recipient/state
       python -I watch_inbox.py --ack         mark EXACTLY the printed batch (inbox_new.json) as seen
       python -I watch_inbox.py --seed       mark every current line seen (never to hide unread requests)
Rules (Root's ACK-race findings of 2026-11-07, lesson 30): the printed batch is IMMUTABLE until its --ack;
a later poll or --once returns the same batch and adds nothing; newer lines come in the next batch;
--ack never fetches. Every state step (seen reload, batch exists/read/write, ack, clear) runs inside one
short OS file-lock transaction with no Git or network while locked, and every state file is written to
a temporary file and atomically replaced. A failed git fetch/show is an error (stderr; retried in
--loop, exit 2 in --once), never an empty inbox.
"""
import hashlib, json, os, re, subprocess, sys, time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO = "C:/Users/NSDAA/CRYPTO"
recipient = "claude"
if "--recipient" in sys.argv:
    place = sys.argv.index("--recipient") + 1
    if place >= len(sys.argv) or sys.argv[place] not in {"claude", "codex-p6", "codex-p9"}:
        raise SystemExit("--recipient requires claude, codex-p6 or codex-p9")
    recipient = sys.argv[place]
STATE = Path(REPO) / "_wf" / "claude-85437152" / {
    "claude": "inbox", "codex-p6": "inbox-codex-p6", "codex-p9": "inbox-codex-p9"
}[recipient]
STATE.mkdir(parents=True, exist_ok=True)
SEEN, NEW, NEW_JSON, LOCK = STATE / "seen.txt", STATE / "inbox_new.txt", STATE / "inbox_new.json", STATE / ".lock"
PATTERN = re.compile(r"TO CLAUDE|RELEASED TO CLAUDE|Claude ?85437152[:,]|FOR CLAUDE|MERGE ACK (GIVEN|TRUE|for)|ACK(ED)? (for|PR)", re.I)
# Own lines never wake the watcher: messages Claude wrote to Codex and work-board rows whose owner cell starts
# with Claude (requests to Claude arrive as ANSWER/TO CLAUDE lines in Now, not inside Claude's own rows).
OWN = re.compile(r"^- \*\*TO CODEX 01a187fc, FROM|^- \*\*(TO ROOT FROM|ANSWER [^*]*TO ROOT \(CLAUDE)|^\| [^|]*\| Claude ?85437152 (/ win-naji|integration)"
                 # Claude's own plain or bold lines: '- ANSWER <date> <time> UTC TO ROOT FROM CLAUDE 85437152:' and
                 # '- TO ROOT[/CODEX] 01a187fc [AND ...] FROM CLAUDE 85437152 (...)'; the author is named before the first colon.
                 r"|^- (\*\*)?(ANSWER [0-9-]+ [0-9:]+ UTC )?TO [^:]*?FROM CLAUDE 85437152\b")
if recipient == "codex-p6":
    PATTERN = re.compile(r"\bTO P6\b|\b(?:HANDOVER )?TO CODEX\b[^:]*\b01a20b61\b", re.I)
    OWN = re.compile(r"(?!)")
elif recipient == "codex-p9":
    PATTERN = re.compile(r"\bTO P9\b|\bTO CODEX\b[^:]*\b(?:01a23055|01a22ec2)\b", re.I)
    OWN = re.compile(r"(?!)")
NL = chr(10)
LOCK_WAIT_S = 30


class SourceUnavailable(Exception):
    pass


def lines():
    """Fetch and read HANDOFF; runs OUTSIDE the state lock."""
    fetch = subprocess.run(["git", "-C", REPO, "fetch", "-q", "origin", "main"], capture_output=True, text=True, encoding="utf-8")
    if fetch.returncode != 0:
        raise SourceUnavailable(f"git fetch failed: {fetch.stderr.strip()[:300]}")
    show = subprocess.run(["git", "-C", REPO, "show", "origin/main:docs/HANDOFF.md"], capture_output=True, text=True, encoding="utf-8")
    if show.returncode != 0 or not show.stdout.strip():
        raise SourceUnavailable(f"git show failed: {show.stderr.strip()[:300]}")
    return [l for l in show.stdout.splitlines() if PATTERN.search(l) and not OWN.search(l)]


def h(line):
    return hashlib.sha256(line.encode("utf-8")).hexdigest()[:20]


def atomic_write(path, text):
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


class StateLock:
    """One OS-level exclusive lock file for the whole state transaction (O_CREAT|O_EXCL)."""

    def __enter__(self):
        deadline = time.monotonic() + LOCK_WAIT_S
        while True:
            try:
                self.fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self.fd, str(os.getpid()).encode())
                return self
            except FileExistsError:
                if time.monotonic() > deadline:
                    raise SystemExit(f"inbox state lock busy for {LOCK_WAIT_S} s ({LOCK}); not broken automatically")
                time.sleep(0.05)

    def __exit__(self, *exc):
        os.close(self.fd)
        os.unlink(LOCK)


def read_seen():
    return set(SEEN.read_text(encoding="utf-8").split()) if SEEN.exists() else set()


def poll(current):
    """Inside the lock: the unread batch, immutable until its ack."""
    with StateLock():
        if NEW_JSON.exists():
            return NEW.read_text(encoding="utf-8").split(NL), True
        seen = read_seen()
        new = [l for l in current if h(l) not in seen]
        if new:
            atomic_write(NEW, NL.join(new))
            atomic_write(NEW_JSON, json.dumps([h(l) for l in new]))
        return new, False


if "--ack" in sys.argv:
    with StateLock():
        if not NEW_JSON.exists():
            print("nothing to ack (no inbox_new.json)")
            sys.exit(0)
        batch = json.loads(NEW_JSON.read_text(encoding="utf-8"))
        atomic_write(SEEN, NL.join(sorted(read_seen() | set(batch))))
        NEW_JSON.unlink()
        if NEW.exists():
            NEW.unlink()
    print(f"acked exactly the {len(batch)} line(s) of the printed batch; later arrivals stay unread")
    sys.exit(0)
if "--seed" in sys.argv:
    current = lines()
    with StateLock():
        atomic_write(SEEN, NL.join(sorted(read_seen() | {h(l) for l in current})))
    print("seen updated (seed)")
    sys.exit(0)
interval = 90
if "--loop" in sys.argv and len(sys.argv) > sys.argv.index("--loop") + 1 and sys.argv[sys.argv.index("--loop") + 1].isdigit():
    interval = int(sys.argv[sys.argv.index("--loop") + 1])
if "--interval" in sys.argv:
    interval = int(sys.argv[sys.argv.index("--interval") + 1])
once = "--once" in sys.argv
while True:
    try:
        current = lines()
    except SourceUnavailable as error:
        print(f"inbox source unavailable: {error}", file=sys.stderr)
        if once:
            sys.exit(2)
        time.sleep(interval)
        continue
    batch, pending = poll(current)
    if batch:
        head = "line(s) of the UNACKED batch" if pending else "new or changed line(s)"
        label = {"claude": "Claude", "codex-p6": "Codex P6", "codex-p9": "Codex P9"}[recipient]
        print(f"{len(batch)} {head} addressed to {label} (answer, then --ack):")
        for l in batch:
            print("-", l[:600])
        sys.exit(0)
    if once:
        print("nothing new")
        sys.exit(1)
    time.sleep(interval)
