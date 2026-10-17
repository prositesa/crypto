CASES='1b'
#!/usr/bin/env bash
# codex capture kit O2 (PLAN.md 3.5 and 5.2). The per-run file sets CASES on its first line.
# Raw outputs stay on the router under ~/ai-probe/captures/codex/<UTC>/ (mode 700); only the redacted
# per-case files are printed (plain for review, then as a base64 tar for an exact copy).
set -u
umask 077
. "$HOME/.config/ai-tools/env.sh"
: "${CASES:?CASES must be set}"
CB=$(readlink -f -- "$(command -v codex)")
TOP=$HOME/ai-probe/captures
mkdir -p "$TOP/codex"
chmod 700 "$TOP" "$TOP/codex"
RUN=$TOP/codex/$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$RUN/redacted"
cat > "$RUN/driver.py" << 'PY'
import json, os, re, resource, shlex, subprocess, sys, threading, time

RUN, CASES, CB = sys.argv[1], sys.argv[2].split(), sys.argv[3]
HOME = os.environ["HOME"]
EMPTY = os.path.join(HOME, "ai-probe", "empty")
BINDIR = os.path.dirname(CB)
MODEL = "gpt-6-luna"
WRAP = ["/usr/bin/setpriv", "--pdeathsig", "KILL", "--no-new-privs", "--",
        "/usr/bin/prlimit", "--core=0", "--nofile=1024", "--nproc=512", "--fsize=67108864", "--"]
SCHEMA_OK = {"type": "object", "properties": {"ok": {"type": "boolean"}, "n": {"type": "integer"}},
             "required": ["ok", "n"], "additionalProperties": False}
SCHEMA_BAD = {"type": "object", "properties": {"ok": {"type": "boolean"},
                                               "n": {"type": "integer", "minimum": 0, "maximum": 9}},
              "required": ["ok", "n"], "additionalProperties": False}
CASEDEF = {
    "5": ("case5-version", "version command (no model call)", 30),
    "1": ("case1-login-status", "status command, signed in (no model call)", 60),
    "1b": ("case1b-login-status-signed-out",
           "status command with a fresh empty CODEX_HOME, i.e. signed out (no model call; the real login is not touched)", 60),
    "4": ("case4-exec-invalid-flag",
          "production exec flag set plus one invalid flag --no-such-flag (no model call expected)", 60),
    "2": ("case2-exec-success",
          "production exec flag set, 2-field schema, the prompt asks to echo the integer N (one model call)", 180),
    "3": ("case3-exec-schema-unsatisfiable",
          "production exec flag set; the schema allows only n in 0..9 while the prompt asks to echo a 4-digit N (one model call)", 180),
}
CODEX_ITEMS_OK = ("agent_message", "reasoning", "error")


def entries(d):
    try:
        return sorted(os.listdir(d))
    except OSError as e:
        return ["<error %s>" % e]


def walk_files(d):
    out = []
    for root, dirs, files in os.walk(d):
        for f in files:
            p = os.path.join(root, f)
            try:
                out.append("%s (%d bytes)" % (os.path.relpath(p, d), os.path.getsize(p)))
            except OSError:
                out.append(os.path.relpath(p, d))
    return sorted(out)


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


def launch(argv, env, stdin, out, err):
    meta = {"empty_before": entries(EMPTY)}
    if meta["empty_before"]:
        meta["refused"] = "%s is not empty" % EMPTY
        return meta
    meta["trader_threads_before"] = trader_threads()
    meta["started_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    best, peak_sum, samples, names = {}, 0, 0, set()
    with open(stdin, "rb") as fi, open(out, "wb") as fo, open(err, "wb") as fe:
        t0 = time.monotonic()
        p = subprocess.Popen(argv, cwd=EMPTY, env=env, stdin=fi, stdout=fo, stderr=fe,
                             close_fds=True, start_new_session=True)
        done = {}

        def waiter():
            p.wait()
            done["t"] = time.monotonic()

        wt = threading.Thread(target=waiter)
        wt.start()
        while wt.is_alive():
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
            time.sleep(0.05)
        wt.join()
        wall = done["t"] - t0
    # only the CLI counts: a sample that saw nothing but the wrappers is not a measurement
    cli = [v for v in best.values() if v[0] not in ("timeout", "setpriv", "prlimit")]
    top = max(cli, key=lambda v: v[1]) if cli else None
    meta.update({
        "exit": p.returncode, "wall_s": round(wall, 3), "samples": samples,
        "vmhwm_peak_kb": top[1] if top else None, "vmhwm_peak_process": top[0] if top else None,
        "tree_vmrss_peak_kb": peak_sum if samples else None, "processes_seen": sorted(names),
        "ru_maxrss_children_kb": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        "ru_maxrss_launcher_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "empty_after": entries(EMPTY), "trader_threads_after": trader_threads()})
    return meta


# ---- redaction ------------------------------------------------------------------------------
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


def read(p):
    try:
        with open(p, "rb") as f:
            return f.read().decode("utf-8", "replace")
    except OSError:
        return None


def check_answer(txt, n, bad):
    try:
        o = json.loads(txt)
    except (ValueError, TypeError):
        return "not JSON"
    if not isinstance(o, dict):
        return "not a JSON object"
    probs = []
    if set(o) != {"ok", "n"}:
        probs.append("keys %s" % sorted(o))
    if type(o.get("ok")) is not bool:
        probs.append("ok is not a boolean")
    if type(o.get("n")) is not int:
        probs.append("n is not an integer")
    elif bad and not 0 <= o["n"] <= 9:
        probs.append("n=%d is outside the schema's 0..9" % o["n"])
    return "schema-valid: %s; n echoed (%d): %s" % (
        "yes" if not probs else "NO (" + "; ".join(probs) + ")", n,
        "yes" if o.get("n") == n else "no (n=%r)" % (o.get("n"),))


def run_case(key):
    name, purpose, secs = CASEDEF[key]
    COUNTS.clear()
    c = os.path.join(RUN, name)
    for d in ("in", "out", "tmp"):
        os.makedirs(os.path.join(c, d))
    codex_home = os.path.join(HOME, ".codex")
    stdin, n, schema = "/dev/null", None, None
    if key == "5":
        argv = [CB, "--version"]
    elif key == "1":
        argv = [CB, "login", "status"]
    elif key == "1b":
        codex_home = os.path.join(c, "codex-home-empty")
        os.makedirs(codex_home, mode=0o700)
        argv = [CB, "login", "status"]
    else:
        n = int.from_bytes(os.urandom(2), "big") % 9000 + 1000
        schema = SCHEMA_BAD if key == "3" else SCHEMA_OK
        with open(os.path.join(c, "in", "schema.json"), "w") as f:
            json.dump(schema, f, separators=(",", ":"))
        stdin = os.path.join(c, "in", "prompt.txt")
        with open(stdin, "w") as f:
            f.write('Reply with only a JSON object that has exactly two keys: "ok" with the boolean value '
                    'true, and "n" with the integer %d. Do not use any tool and do not read or write files. '
                    'No other text.\n' % n)
        argv = [CB, "exec", "-", "--json", "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only",
                "-c", "features.shell_tool=false", "-c", "features.unified_exec=false",
                "-c", "web_search=disabled", "-c", "check_for_update_on_startup=false",
                "-m", MODEL, "--output-schema", os.path.join(c, "in", "schema.json"),
                "-o", os.path.join(c, "out", "last.json")]
        if key == "4":
            argv.append("--no-such-flag")
    full = ["/usr/bin/timeout", "-k", "5", str(secs)] + WRAP + argv
    env = {"PATH": BINDIR + ":/usr/bin:/bin", "HOME": HOME, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
           "TZ": "UTC", "TERM": "dumb", "NO_COLOR": "1", "TMPDIR": os.path.join(c, "tmp"),
           "CODEX_HOME": codex_home}
    meta = launch(full, env, stdin, os.path.join(c, "stdout"), os.path.join(c, "stderr"))
    with open(os.path.join(c, "meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    u = os.uname()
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
    A("env (the PLAN.md 5.2 allow-list, built from constants; nothing inherited):")
    for k, v in env.items():
        A("  %s=%s" % (k, v))
    A("command (Popen argv, start_new_session=True, close_fds=True; outer timeout = /usr/bin/timeout -k 5):")
    A("  " + shlex.join(full))
    if stdin == "/dev/null":
        A("stdin: /dev/null")
    else:
        A("stdin (in/prompt.txt):")
        A("  " + redact(read(stdin)).rstrip("\n"))
        A("schema (in/schema.json): " + json.dumps(schema, separators=(",", ":")))
    A("exit: %s" % meta.get("exit"))
    A("wall_s: %s" % meta.get("wall_s"))
    if meta.get("samples") and meta.get("vmhwm_peak_kb"):
        A("peak_rss: VmHWM %d kB (process %s), /proc/<pid>/status of the whole process tree sampled every "
          "0.05 s, %d samples; tree VmRSS-sum peak %d kB; cross-check getrusage(RUSAGE_CHILDREN).ru_maxrss "
          "%d kB (launcher itself %d kB); /usr/bin/time is not installed" % (
              meta["vmhwm_peak_kb"], meta["vmhwm_peak_process"], meta["samples"],
              meta["tree_vmrss_peak_kb"], meta["ru_maxrss_children_kb"], meta["ru_maxrss_launcher_kb"]))
    elif "exit" in meta:
        A("peak_rss: UNMEASURED by /proc sampling (the process exited before a sample saw the CLI itself); "
          "cross-check getrusage(RUSAGE_CHILDREN).ru_maxrss %d kB, which can be the launcher's pre-exec "
          "image (launcher itself %d kB); /usr/bin/time is not installed" % (
              meta["ru_maxrss_children_kb"], meta["ru_maxrss_launcher_kb"]))
    if "exit" in meta:
        A("processes seen in the tree: %s" % ", ".join(meta["processes_seen"]))
        A("trader threads before/after (prlimit --nproc=512 counts them): %s / %s" % (
            meta["trader_threads_before"], meta["trader_threads_after"]))
    so = read(os.path.join(c, "stdout")) or ""
    se = read(os.path.join(c, "stderr")) or ""
    last = read(os.path.join(c, "out", "last.json"))
    if key in ("2", "3", "4"):
        evs, items, errs, msgs = [], [], [], []
        for line in so.splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                evs.append("<non-JSON line>")
                continue
            if not isinstance(d, dict):
                continue
            evs.append(str(d.get("type")))
            it = d.get("item")
            if isinstance(it, dict):
                items.append("%s:%s" % (d.get("type"), it.get("type")))
                if it.get("type") == "agent_message":
                    msgs.append(it.get("text", ""))
            if d.get("type") in ("error", "turn.failed"):
                errs.append(str(d.get("message") or d.get("error")))
        A("stdout JSONL event types in order: %s" % (", ".join(evs) or "(none)"))
        A("stdout item events: %s" % (", ".join(items) or "(none)"))
        bad_items = [x for x in items if x.split(":", 1)[1] not in CODEX_ITEMS_OK]
        A("lockdown (item types other than %s): %s" % ("/".join(CODEX_ITEMS_OK),
                                                       "VIOLATION " + ", ".join(bad_items) if bad_items else "none"))
        if errs:
            A("error / turn.failed events: %s" % redact(" | ".join(errs))[:600])
        if n is not None and key != "4":
            A("answer in out/last.json: %s" % (check_answer(last, n, key == "3") if last is not None else "file absent"))
            for m in msgs:
                A("answer in the agent_message item: %s" % check_answer(m, n, key == "3"))
    A("out/ files after: %s" % (", ".join(walk_files(os.path.join(c, "out"))) or "(none)"))
    A("tmp/ (TMPDIR) files after: %s" % (", ".join(walk_files(os.path.join(c, "tmp"))) or "(none)"))
    if key == "1b":
        A("empty CODEX_HOME files after: %s" % (", ".join(walk_files(codex_home)) or "(none)"))
    so_r, se_r = redact(so), redact(se)
    A("===== stdout (%d bytes after redaction) =====" % len(so_r.encode()))
    L.append(so_r.rstrip("\n"))
    A("===== stderr (%d bytes after redaction) =====" % len(se_r.encode()))
    L.append(se_r.rstrip("\n"))
    if last is not None:
        lr = redact(last)
        A("===== out/last.json (-o, %d bytes after redaction) =====" % len(lr.encode()))
        L.append(lr.rstrip("\n"))
    A("===== end =====")
    A("redactions applied: %s" % (", ".join("%s=%d" % kv for kv in sorted(COUNTS.items())) or "none"))
    with open(os.path.join(RUN, "redacted", name + ".txt"), "w") as f:
        f.write("\n".join(L) + "\n")
    print("SUMMARY %-34s exit=%s wall=%ss hwm=%s kB samples=%s empty_after=%s" % (
        name, meta.get("exit"), meta.get("wall_s"), meta.get("vmhwm_peak_kb"), meta.get("samples"),
        len(meta.get("empty_after", []))))


for k in CASES:
    run_case(k)
PY
python3 -I "$RUN/driver.py" "$RUN" "$CASES" "$CB" < /dev/null
echo "raw (unredacted) run dir, stays on the router: $RUN"
for f in "$RUN"/redacted/*.txt; do
    echo "=====BEGIN-VIEW ${f##*/}"
    cat -- "$f"
    echo "=====END-VIEW ${f##*/}"
done
echo "=====BEGIN-TGZ"
tar -C "$RUN/redacted" -czf - . | base64 -w 76
echo "=====END-TGZ"
