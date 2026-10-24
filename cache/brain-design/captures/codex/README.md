# codex_cli captures (O2, PLAN.md 3.5 and 5.2)

Provider: ChatGPT via Codex CLI `codex-cli 0.162.1` (static musl binary `/home/trader/.local/opt/codex-0.162.1/codex`).
Host: router container trader-vps, Debian 13 arm64, kernel 5.6.3, user trader, signed in with ChatGPT.
Captured: 2026-10-15T14:13:10Z. Model calls used: **0 of 5**.

## Cases

| Case | File | Status | Exit | Wall | Peak RSS |
|---|---|---|---|---|---|
| 1 status, signed in | case1-login-status.txt | CAPTURED 2026-10-15 | 0 | <= 0.103 s | 132512 kB (ru_maxrss; /proc sampling too slow) |
| 1 again, 2026-10-24 (same day as case 2) | case1-login-status-20261024.txt | CAPTURED (still prints signed-in — see finding 8) | 0 | | |
| 1b status, signed out (empty CODEX_HOME; PLAN 3.5 item 2) | case1b-login-status-signed-out.txt | CAPTURED 2026-10-24 (Kimi, after the user authorized the router writes) | 1 | 0.22 s | 124736 kB (VmHWM) |
| 2 success call, 2-field schema | case2-exec-success.txt | CAPTURED 2026-10-24 but the call DIED on the revoked token before the model (finding 7): this file is the signed-out CALL shape, not a success; rerun after re-login | 1 | 26.224 s | 338880 kB (VmHWM) |
| 3 schema the prompt cannot satisfy | none | BLOCKED on the user's re-login (would die like case 2 today); one model call | | | |
| 4 invalid flag | case4-exec-invalid-flag.txt | CAPTURED 2026-10-15 | 2 | <= 0.103 s | UNMEASURED (<= 132512 kB) |
| 5 version | case5-version.txt | CAPTURED 2026-10-15 | 0 | <= 0.103 s | 74156 kB (ru_maxrss; /proc sampling too slow) |

Each case file holds the purpose, the env, the exact argv, stdin, exit code, wall time, peak RSS, process/thread notes, then the verbatim (redacted) stdout and stderr.

## How the captured cases were run

- Every call ran from `~/ai-probe/empty`, which was empty before and after each call.
- Each call was a Python `Popen` with `start_new_session=True` and `close_fds=True`.
- The env was the PLAN 5.2 allow-list, built from constants (nothing inherited): `PATH=<codex dir>:/usr/bin:/bin HOME=/home/trader LANG=C.UTF-8 LC_ALL=C.UTF-8 TZ=UTC TERM=dumb NO_COLOR=1 TMPDIR=/tmp CODEX_HOME=/home/trader/.codex`.
- `TMPDIR=/tmp` differs from production (`<run>/tmp`), because this variant creates no run dir.
- The outer timeout and the 5.2 wrapper sat in front of every command:

```
/usr/bin/timeout -k 5 <secs> /usr/bin/setpriv --pdeathsig KILL --no-new-privs -- /usr/bin/prlimit --core=0 --nofile=1024 --nproc=512 --fsize=67108864 -- <codex> ...
```

Command lines after the wrapper (`<codex>` = /home/trader/.local/opt/codex-0.162.1/codex):

- case 5: `<codex> --version` (stdin /dev/null, timeout 30)
- case 1: `<codex> login status` (stdin /dev/null, timeout 60)
- case 4: `<codex> exec - --json --ephemeral --skip-git-repo-check --sandbox read-only -c features.shell_tool=false -c features.unified_exec=false -c web_search=disabled -c check_for_update_on_startup=false -m gpt-6-luna --output-schema /nonexistent-codex-capture-run/in/schema.json -o /nonexistent-codex-capture-run/out/last.json --no-such-flag` (the prompt piped on stdin, timeout 60). The parser rejects the flag before any file is opened.

Production command line for cases 2 and 3 (not run yet; `<run>` = `~/ai-probe/captures/codex/<UTC>/<case>`):

```
<codex> exec - --json --ephemeral --skip-git-repo-check --sandbox read-only -c features.shell_tool=false -c features.unified_exec=false -c web_search=disabled -c check_for_update_on_startup=false -m gpt-6-luna --output-schema <run>/in/schema.json -o <run>/out/last.json
```

- **case 2:** schema `{"type":"object","properties":{"ok":{"type":"boolean"},"n":{"type":"integer"}},"required":["ok","n"],"additionalProperties":false}`.
- **case 3:** the same schema, except `n` has `"minimum":0,"maximum":9`, while the prompt asks to echo a random 4-digit N.
- **Prompt (stdin) for both:** `Reply with only a JSON object that has exactly two keys: "ok" with the boolean value true, and "n" with the integer <N>. Do not use any tool and do not read or write files. No other text.`
- **Model:** `-m gpt-6-luna`. PLAN 5.2 leaves `<model>` to configuration. docs/research/ai-providers.md:45 uses gpt-6-luna, and it is in the binary's bundled catalog (`codex debug models --bundled`).

## Why cases 1b, 2 and 3 are missing

This session's permission classifier denied the capture script ("Remote Shell Writes"), because it writes on the router:
- a raw-output dir (mode 700);
- the schema file;
- the `-o` file;
- TMPDIR.

Any `codex exec` model call also writes Codex's own state under `~/.codex`. I did not work around the denial. The three remaining cases are ready to run once the user allows writes on the router for this capture:
- `../../capture-kit/codex/codex-run1b.sh` (case 1b)
- `../../capture-kit/codex/codex-runB.sh` (case 2)
- `../../capture-kit/codex/codex-runC.sh` (case 3)

Each is `../../capture-kit/codex/codex-cap-body.sh` with a `CASES='<case>'` first line (self-contained). The no-write variant that produced cases 1, 4 and 5 is `../../capture-kit/codex/codex-nowrite.sh`. (The kits were moved out of `captures/tmp/` when tmp/ was cleaned up.) Each one is sent with the standard prefix (`ssh.exe ... trader@172.31.0.2 'bash -s' < <file>`). Each prints only redacted case files (plain text, then a base64 tar). The raw outputs stay under `~/ai-probe/captures/codex/<UTC>/` on the router.

## Findings

1. **Flag acceptance.** Every PLAN 5.2 codex flag is accepted by 0.162.1:
   - `exec --help` lists `-`, `--json`, `--ephemeral`, `--skip-git-repo-check`, `-s/--sandbox read-only`, `-m`, `--output-schema` and `-o/--output-last-message`.
   - `-c key=value` takes ANY key without complaint, so being accepted does not prove a `-c` setting takes effect.
   - Unknown flags fail in clap with exit 2 and an empty stdout (case 4).
2. **`-c features.unified_exec=false` does not take effect.**
   - `codex features list` still shows `unified_exec stable true` with that override, and also with `--disable unified_exec`.
   - `features.shell_tool=false` does take effect (`shell_tool ... false`).
   - Whether the unified-exec tool actually reaches the model during `exec` is UNVERIFIED.
3. **The 5.2 flag set does not provably turn off every tool.** With the 5.2 overrides, `codex features list` still shows these tool-bearing features on:
   - apps, plugins, hooks;
   - browser_use, in_app_browser, computer_use;
   - image_generation, view_image;
   - multi_agent, goals, sleep_tool;
   - skill_search, tool_suggest;
   - unified_exec, unified_exec_tty;
   - code_mode_host, shell_snapshot.

   Suggestions for B13:
   - add an explicit `--disable <feature>` for each of them;
   - consider `--ignore-user-config` and `--ignore-rules`;
   - re-check with `codex features list` at every version pin;
   - keep the JSONL item-type LOCKDOWN check as the real guard.

   Whether the key `-c web_search=disabled` is valid cannot be told from the CLI (any key is accepted); the web-search feature flags show false.
4. **The 5.2 wrapper runs in the RouterOS container.** `setpriv --pdeathsig KILL --no-new-privs` and `prlimit --core=0 --nofile=1024 --nproc=512 --fsize=67108864` both start, and codex behaves normally under them (cases 1, 4, 5). This shows only that the flags are accepted. Whether pdeathsig fires (container check C12) is still UNVERIFIED.
5. **Status probe shape.** `codex login status` prints `Logged in using ChatGPT` on STDERR, stdout is empty, and exit 0 means signed in. The signed-out text and exit code (case 1b) are not captured yet.
6. **Kernel 5.6.3** (from `uname`), older than 5.8, as the research inferred, so there is no Landlock. Whether the read-only sandbox starts, and the musl segfault #14474, still need case 2.
7. **Measurement.**
   - `/usr/bin/time` is not installed in the container.
   - The commands here finish in under 0.1 s, faster than /proc VmHWM sampling can catch codex, so peak RSS comes from `getrusage(RUSAGE_CHILDREN).ru_maxrss`: about 74 MB for `--version` and about 132 MB for `login status`.
   - The helper for cases 2 and 3 now samples every 0.05 s, ignores wrapper-only samples, and takes the wall time from a waiter thread.
   - The trader user had about 61 threads, far below `--nproc=512`.

## Redaction

Applied on the router, before anything left it, to every output and to the prompt:
- e-mail addresses;
- JWT-like `eyJ...` strings;
- bearer tokens;
- key-shaped strings (`sk-`, `gh[opsu]_`, `xai-`, `AIza`, `acct_`);
- labelled account/org/workspace/user ids;
- `org-`/`user-` ids;
- URL query values (parameter names are kept);
- mixed-case base64url runs of 40 or more characters.

UUID-like session ids are kept. Each file's last line reports the count per kind; none were needed for these three cases. No credential file was opened, listed or copied.
