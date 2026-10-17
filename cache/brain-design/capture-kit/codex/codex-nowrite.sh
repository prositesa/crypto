#!/usr/bin/env bash
# codex capture, no-write variant: cases 5 (version), 1 (login status) and 4 (invalid flag) only.
# Nothing is created on the router by this script: no capture dir, no schema file, no -o file.
# Outputs are held in memory, redacted, and printed (plain for review, then base64 per case).
set -u
. "$HOME/.config/ai-tools/env.sh"
CB=$(readlink -f -- "$(command -v codex)")
python3 -I - "$CB" << 'PY'
import base64, json, os, re, resource, shlex, subprocess, sys, threading, time

CB = sys.argv[1]
HOME = os.environ["HOME"]
EMPTY = os.path.join(HOME, "ai-probe", "empty")
BINDIR = os.path.dirname(CB)
WRAP = ["/usr/bin/setpriv", "--pdeathsig", "KILL", "--no-new-privs", "--",
        "/usr/bin/prlimit", "--core=0", "--nofile=1024", "--nproc=512", "--fsize=67108864", "--"]
PROMPT = ('Reply with only a JSON object that has exactly two keys: "ok" with the boolean value true, '
          'and "n" with the integer 4821. Do not use any tool and do not read or write files. No other text.\n')
NOFILE = "/nonexistent-codex-capture-run"


def entries(d):
    try:
        return sorted(os.listdir(d))
    except OSError as e:
        return ["<error %s>" % e]


def trader_threads():
    uid, n = os.getuid(), 0
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                if os.stat("/proc/" + p).st_uid == uid:
                    n += len(os.listdir("/proc/%s/task" % p))
            except OSError:
                pass
    return n


def children_map():
    ch = {}
    for q in os.listdir("/proc"):
        if not q.isdigit():
            continue
        try:
            with open("/proc/%s/stat" % q) as f:
                s = f.read()
            ppid = int(s[s.rfind(")") + 2:].split()[1])
        except (OSError, IndexError, ValueError):
            continue
        ch.setdefault(ppid, []).append(int(q))
    return ch


def status(pid):
    d = {}
    try:
        with open("/proc/%d/status" % pid) as f:
            for line in f:
                k, _, v = line.partition(":")
                d[k] = v.strip()
    except OSError:
        return None
    return d


def kb(s, k):
    v = s.get(k)
    return int(v.split()[0]) if v else 0


def drain(pipe, buf):
    while True:
        b = pipe.read(65536)
        if not b:
            break
        buf.append(b)


def launch(argv, env, stdin_bytes):
    meta = {"empty_before": entries(EMPTY)}
    if meta["empty_before"]:
        meta["refused"] = "%s is not empty" % EMPTY
        return meta, b"", b""
    meta["trader_threads_before"] = trader_threads()
    meta["started_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    best, peak_sum, samples, names, ob, eb = {}, 0, 0, set(), [], []
    t0 = time.monotonic()
    p = subprocess.Popen(argv, cwd=EMPTY, env=env,
                         stdin=subprocess.PIPE if stdin_bytes is not None else subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True, start_new_session=True)
    th = [threading.Thread(target=drain, args=(p.stdout, ob)), threading.Thread(target=drain, args=(p.stderr, eb))]
    for t in th:
        t.start()
    if stdin_bytes is not None:
        try:
            p.stdin.write(stdin_bytes)
            p.stdin.close()
        except BrokenPipeError:
            pass
    while p.poll() is None:
        ch, tree, stack = children_map(), [], [p.pid]
        while stack:
            x = stack.pop()
            tree.append(x)
            stack.extend(ch.get(x, []))
        tot = 0
        for x in tree:
            s = status(x)
            if not s:
                continue
            nm = s.get("Name", "?")
            names.add(nm)
            h = kb(s, "VmHWM")
            tot += kb(s, "VmRSS")
            if h > best.get(x, ("", 0))[1]:
                best[x] = (nm, h)
        peak_sum = max(peak_sum, tot)
        samples += 1
        time.sleep(0.1)
    wall = time.monotonic() - t0
    for t in th:
        t.join()
    top = max(best.values(), key=lambda v: v[1]) if best else None
    meta.update({
        "exit": p.returncode, "wall_s": round(wall, 3), "samples": samples,
        "vmhwm_peak_kb": top[1] if top else None, "vmhwm_peak_process": top[0] if top else None,
        "tree_vmrss_peak_kb": peak_sum if samples else None, "processes_seen": sorted(names),
        "ru_maxrss_children_kb": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        "ru_maxrss_launcher_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "empty_after": entries(EMPTY), "trader_threads_after": trader_threads()})
    return meta, b"".join(ob), b"".join(eb)


COUNTS = {}


def _sub(kind, rx, text, repl=None):
    def f(m):
        COUNTS[kind] = COUNTS.get(kind, 0) + 1
        return repl(m) if repl else "<redacted:%s>" % kind
    return rx.sub(f, text)


RX_JWT = re.compile(r"eyJ[A-Za-z0-9_-]{8,}(?:\.[A-Za-z0-9_-]+){0,2}")
RX_BEARER = re.compile(r"(?i)(bearer\s+)([A-Za-z0-9._~+/=-]{8,})")
RX_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
RX_KEY = re.compile(r"\b(?:sk|rk|pk)-[A-Za-z0-9_-]{12,}|\bgh[opsu]_[A-Za-z0-9]{20,}|\bxai-[A-Za-z0-9]{20,}"
                    r"|\bAIza[0-9A-Za-z_-]{30,}|\bacct_[A-Za-z0-9]{8,}")
RX_IDJSON = re.compile(r'(?i)("(?:chatgpt_)?(?:account|org|organization|workspace|user)_?id"\s*:\s*")([^"]+)(")')
RX_IDTEXT = re.compile(r"(?i)\b((?:account|org|organization|workspace|user)[ _-]?id\s*[=:]\s*)([A-Za-z0-9_-]{6,})")
RX_ORG = re.compile(r"\b(?:org|user)-[A-Za-z0-9]{16,}\b")
RX_QUERY = re.compile(r"([?&][A-Za-z0-9_.\-\[\]]+=)([^&\s\"'<>]+)")
RX_TOKEN = re.compile(r"(?<![A-Za-z0-9_-])(?=[A-Za-z0-9_-]*[A-Z])(?=[A-Za-z0-9_-]*[a-z])(?=[A-Za-z0-9_-]*[0-9])"
                      r"[A-Za-z0-9_-]{40,}(?![A-Za-z0-9_-])")


def redact(t):
    t = _sub("jwt", RX_JWT, t)
    t = _sub("bearer", RX_BEARER, t, lambda m: m.group(1) + "<redacted:bearer>")
    t = _sub("email", RX_EMAIL, t)
    t = _sub("key", RX_KEY, t)
    t = _sub("account-id", RX_IDJSON, t, lambda m: m.group(1) + "<redacted:account-id>" + m.group(3))
    t = _sub("account-id", RX_IDTEXT, t, lambda m: m.group(1) + "<redacted:account-id>")
    t = _sub("account-id", RX_ORG, t)
    t = _sub("query-value", RX_QUERY, t, lambda m: m.group(1) + "<redacted:query-value>")
    t = _sub("token", RX_TOKEN, t)
    return t


CASES = [
    ("case5-version", "version command (no model call)", 30, [CB, "--version"], None),
    ("case1-login-status", "status command, signed in (no model call)", 60, [CB, "login", "status"], None),
    ("case4-exec-invalid-flag",
     "production exec flag set plus one invalid flag --no-such-flag (rejected by the argument parser; no model "
     "call). The --output-schema and -o paths point to a run dir that is NOT created (no-write variant): the "
     "parser fails before any file is opened.", 60,
     [CB, "exec", "-", "--json", "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only",
      "-c", "features.shell_tool=false", "-c", "features.unified_exec=false",
      "-c", "web_search=disabled", "-c", "check_for_update_on_startup=false",
      "-m", "gpt-6-luna", "--output-schema", NOFILE + "/in/schema.json",
      "-o", NOFILE + "/out/last.json", "--no-such-flag"], PROMPT.encode()),
]

u = os.uname()
for name, purpose, secs, argv, stdin_bytes in CASES:
    COUNTS.clear()
    full = ["/usr/bin/timeout", "-k", "5", str(secs)] + WRAP + argv
    env = {"PATH": BINDIR + ":/usr/bin:/bin", "HOME": HOME, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
           "TZ": "UTC", "TERM": "dumb", "NO_COLOR": "1", "TMPDIR": "/tmp",
           "CODEX_HOME": os.path.join(HOME, ".codex")}
    meta, so, se = launch(full, env, stdin_bytes)
    L = []
    A = L.append
    A("# codex_cli capture: %s" % name)
    A("purpose: %s" % purpose)
    A("host: trader-vps router container, %s %s %s, user %s" % (u.sysname, u.release, u.machine,
                                                                 os.environ.get("USER", "trader")))
    A("binary: %s" % CB)
    A("started_utc: %s" % meta.get("started_utc"))
    A("cwd: %s (entries before: %d, after: %d%s)" % (
        EMPTY, len(meta["empty_before"]), len(meta.get("empty_after", [])),
        "" if not meta.get("empty_after") else "; NEW ENTRIES: " + ", ".join(meta["empty_after"])))
    if meta.get("refused"):
        A("REFUSED: %s; no call made" % meta["refused"])
    A("env (the PLAN.md 5.2 allow-list, built from constants; nothing inherited; TMPDIR=/tmp because this "
      "no-write variant creates no <run>/tmp):")
    for k, v in env.items():
        A("  %s=%s" % (k, v))
    A("command (Popen argv, start_new_session=True, close_fds=True; outer timeout = /usr/bin/timeout -k 5):")
    A("  " + shlex.join(full))
    if stdin_bytes is None:
        A("stdin: /dev/null")
    else:
        A("stdin (piped from memory):")
        A("  " + redact(stdin_bytes.decode()).rstrip("\n"))
    A("exit: %s" % meta.get("exit"))
    A("wall_s: %s" % meta.get("wall_s"))
    if meta.get("samples") and meta.get("vmhwm_peak_kb"):
        A("peak_rss: VmHWM %d kB (process %s), /proc/<pid>/status of the whole process tree sampled every "
          "0.1 s, %d samples; tree VmRSS-sum peak %d kB; cross-check getrusage(RUSAGE_CHILDREN).ru_maxrss "
          "%d kB (launcher itself %d kB); /usr/bin/time is not installed" % (
              meta["vmhwm_peak_kb"], meta["vmhwm_peak_process"], meta["samples"],
              meta["tree_vmrss_peak_kb"], meta["ru_maxrss_children_kb"], meta["ru_maxrss_launcher_kb"]))
    elif "exit" in meta:
        A("peak_rss: UNMEASURED by /proc sampling (%d samples; the process exited before a codex sample); "
          "cross-check getrusage(RUSAGE_CHILDREN).ru_maxrss %d kB, which can be the launcher's pre-exec image "
          "(launcher itself %d kB); /usr/bin/time is not installed" % (
              meta["samples"], meta["ru_maxrss_children_kb"], meta["ru_maxrss_launcher_kb"]))
    if "exit" in meta:
        A("processes seen in the tree: %s" % (", ".join(meta["processes_seen"]) or "(none sampled)"))
        A("trader threads before/after (prlimit --nproc=512 counts them): %s / %s" % (
            meta["trader_threads_before"], meta["trader_threads_after"]))
    so_r = redact(so.decode("utf-8", "replace"))
    se_r = redact(se.decode("utf-8", "replace"))
    A("===== stdout (%d bytes after redaction) =====" % len(so_r.encode()))
    L.append(so_r.rstrip("\n"))
    A("===== stderr (%d bytes after redaction) =====" % len(se_r.encode()))
    L.append(se_r.rstrip("\n"))
    A("===== end =====")
    A("redactions applied: %s" % (", ".join("%s=%d" % kv for kv in sorted(COUNTS.items())) or "none"))
    text = "\n".join(L) + "\n"
    print("=====BEGIN-VIEW %s.txt" % name)
    sys.stdout.write(text)
    print("=====END-VIEW %s.txt" % name)
    print("=====BEGIN-B64 %s.txt" % name)
    print(base64.b64encode(text.encode()).decode())
    print("=====END-B64 %s.txt" % name)
    sys.stdout.flush()
PY
