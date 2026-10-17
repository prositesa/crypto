# grok captures (O2, PLAN.md sections 3.5 and 5.2)

- Captured: 2026-10-15, 13:54Z to 14:21Z, by the grok capture agent.
- Host: trader-vps router container (Debian 13, aarch64, kernel 5.6.3), user `trader`.
- CLI: Grok Build `grok 1.0.52 (0920c8169e27)`, binary `~/.local/lib/node_modules/@xai-official/grok/bin/grok-native`.
- Account model list: only `grok-4.7` (also the default), so every model call used `-m grok-4.7`.
- Model calls used: 5 of the 5 allowed (02, 02b, 02c, 03a, 03b). The other cases make no model call.
- Redaction: e-mails, account or organisation ids, bearer and JWT-like tokens, key-shaped strings (sk-, xai-, gh*_), URL query values, base64url runs of 40+ characters with a digit, and hex runs of 32+ characters (except sha1 and sha256 lengths) become `<redacted:kind>`. Session and request UUIDs stay. Each file has a `redactions:` line. The only hit was a W3C traceparent in 02c-debuglines. Cost figures are NOT redacted: the task's list leaves them out. PLAN 3.5 would replace them.
- Raw unredacted text stays on the router under `~/ai-probe/captures/grok-*/raw/` (mode 700). The two `--debug-file` logs were reduced to short, token-free lines and then deleted. No credential file was opened, listed or copied.

## How every call ran

- cwd `~/ai-probe/empty`. The harness refuses to run unless the directory is empty, and it was still empty after every call.
- stdin `/dev/null`.
- Outer `timeout -k 5 <secs>`.
- Environment: the PLAN 5.2 allow-list, nothing inherited:

```
env -i PATH=$HOME/.local/bin:/usr/bin:/bin HOME=/home/trader LANG=C.UTF-8 LC_ALL=C.UTF-8 TZ=UTC \
    TERM=dumb NO_COLOR=1 TMPDIR=<capture dir>/tmp GROK_DISABLE_AUTOUPDATER=1 GROK_MEMORY=0
```

- Peak RSS: `/usr/bin/time` is absent. The harness instead read VmHWM from `/proc/<pid>/status` for every descendant of `timeout`, about every 0.05 s. Calls that ended before the first sample are marked UNMEASURED.

## Cases

| File | Case | Model call | Exit | Wall | Peak RSS (VmHWM) | Result |
|---|---|---|---|---|---|---|
| 01-status-models.txt | 1 status: `grok models` | no | 0 | 0.74 s | 37,756 kB | "You are logged in with grok.com.", default model grok-4.7 |
| 01b-status-inspect.txt | 1b `grok inspect --json` | no | 0 | 0.13 s | 29,072 kB | local configuration discovery, 15.7 KB JSON |
| 02-success.txt | 2 success, PLAN 5.2 flags | yes (1) | 0 | 2.80 s | 106,456 kB | `structuredOutput` {"ok":true,"n":7341}, input_tokens 8932 |
| 02b-tool-discovery.txt (+ -debuglines) | 2b = case 2 + `--debug-file` | yes (2) | 0 | 9.68 s | 120,464 kB | {"ok":true,"n":7342}; override line lists the denylist |
| 02c-strict-tools.txt (+ -debuglines) | 2c strict tool lockdown candidate | yes (3) | 0 | 2.99 s | 121,488 kB | {"ok":true,"n":7343}, input_tokens 4464 (half of case 2) |
| 03a-schema-conflict.txt | 3a: prompt and schema conflict | yes (4) | 0 | 9.82 s | 102,356 kB | the schema wins: {"ok":false,"n":0}, exit 0 |
| 03b-schema-unsatisfiable.txt | 3b: schema no value can satisfy | yes (5) | 124 | 120.16 s | 110,220 kB | no output at all; killed by the outer timeout |
| 04-invalid-flag.txt | 4 unknown flag | no (clap) | 2 | 0.07 s | UNMEASURED | `error: unexpected argument '--no-such-flag' found` |
| 04b-invalid-value.txt | 4b invalid value | no (clap) | 2 | 0.07 s | UNMEASURED | `error: invalid value 'yaml' for '--output-format <OUTPUT_FORMAT>'` |
| 05-version.txt | 5 `grok --version` | no | 0 | 0.12 s | UNMEASURED | `grok 1.0.52 (0920c8169e27)` |
| 05b-version-json.txt | 5b `grok version --json` | no | 0 | 0.13 s | UNMEASURED | `{"currentVersion":"1.0.52 (0920c8169e27)","channel":"unknown"}` |
| 05c-version-wrapper.txt | 5c `--version` under the PLAN wrapper | no | 0 | 0.12 s | UNMEASURED | setpriv `--pdeathsig KILL --no-new-privs` + prlimit run fine |

## Exact command lines

Nothing in these commands needed redaction. The model-call cases use these values:

```
PROMPT='Reply with only a JSON object that has exactly two keys: "ok" with the boolean value true, and "n" with the integer <N>. Do not use any tool and do not read or write files. No other text.'
         # N = 7341 (cases 2, 3a, 3b, 4, 4b), 7342 (2b), 7343 (2c)
SCHEMA='{"type":"object","properties":{"ok":{"type":"boolean"},"n":{"type":"integer"}},"required":["ok","n"],"additionalProperties":false}'
DIS='run_terminal_cmd,read_file,grep,list_dir,search_replace,write_file,web_search,web_fetch,Agent'   # the ai-probe list
E=/home/trader/ai-probe/empty
```

```
# 1 / 1b / 5 / 5b
timeout -k 5 60 grok models
timeout -k 5 60 grok inspect --json
timeout -k 5 60 grok --version
timeout -k 5 60 grok version --json
# 5c
timeout -k 5 60 /usr/bin/setpriv --pdeathsig KILL --no-new-privs -- /usr/bin/prlimit --core=0 --nofile=1024 \
    --nproc=512 --fsize=67108864 -- grok --version
# 2 (the PLAN 5.2 grok_cli row, flag for flag)
timeout -k 5 120 grok --no-auto-update --cwd "$E" -p "$PROMPT" --output-format json --json-schema "$SCHEMA" \
    -m grok-4.7 --max-turns 1 --disable-web-search --no-subagents --no-plan --disallowed-tools "$DIS"
# 2b = 2 plus:  --debug-file <capture dir>/tmp/grok-debug.log
# 2c
timeout -k 5 120 grok --no-auto-update --cwd "$E" -p "$PROMPT" --output-format json --json-schema "$SCHEMA" \
    -m grok-4.7 --max-turns 1 --disable-web-search --no-subagents --no-plan --tools todo_write \
    --disallowed-tools run_terminal_cmd,grep,read_file,search_replace,list_dir,web_search,web_fetch,todo_write,task,write_file,Agent \
    --debug-file <capture dir>/tmp/grok-debug.log
# 3a: as 2 with --json-schema
#   '{"type":"object","properties":{"ok":{"type":"boolean","const":false},"n":{"type":"integer","maximum":100}},"required":["ok","n"],"additionalProperties":false}'
# 3b: as 2 with --json-schema
#   '{"type":"object","properties":{"ok":{"type":"boolean"},"n":{"type":"integer","minimum":10,"maximum":5}},"required":["ok","n"],"additionalProperties":false}'
# 4:  as 2 (timeout 60) plus --no-such-flag
# 4b: as 2 (timeout 60) with --output-format yaml
```

Each case file also gives the full command as `printf %q` output.

## Findings for B5, B13 and the parser authors

1. **There is no auth-status command.** `grok login` accepts only `--oauth` and `--device-auth`. `grok models` signs in, prints "You are logged in with grok.com.", the default model and the list, and exits 0 without a model call. It can replace "none: canary" in PLAN 5.2. Its signed-out text was not captured. The binary contains "No cached credentials found. Run `grok login` first." (UNVERIFIED as the actual output).
2. **Every PLAN 5.2 grok flag is accepted by 1.0.52.** `--no-auto-update` is hidden: it is missing from `--help` and from clap's usage line, but it parses.
3. **The json output is one object with these keys:**
   - `text` (the answer as a JSON string) and `structuredOutput` (the parsed object);
   - `stopReason` ("end_turn"), `sessionId` and `requestId` (UUIDv7);
   - `cwd`;
   - `thought` (a reasoning summary; never use it as the answer);
   - `usage` {input_tokens, cache_read_input_tokens, cache_creation_input_tokens, output_tokens, reasoning_tokens, total_tokens};
   - `num_turns`, `total_cost_usd`, `total_cost_usd_ticks`;
   - `modelUsage` {<model>: {inputTokens, outputTokens, cacheReadInputTokens, cacheCreationInputTokens, modelCalls, costUSD}}.

   stderr is empty on success.
4. **The schema is enforced by constrained decoding, and the schema beats the prompt (3a).**
   - The prompt asked for ok=true, n=7341. The schema allowed only ok=false, n<=100. The CLI returned {"ok":false,"n":0} with exit 0. The prompt-versus-schema conflict is silent: exit code and schema validity cannot reveal it.
   - Reasoning tokens rose from 81 to 945 and wall time to 9.8 s.
   - The runner should check content (for example the echoed `n`), not only the schema.
5. **An unsatisfiable schema hangs (3b).**
   - No stdout, no stderr, nothing for 120 s, then exit 124 from the outer timeout.
   - grok left on SIGTERM within about 0.2 s, so no SIGKILL was needed.
   - Treat timeout with empty output as ABSTAIN, and check schemas for satisfiability (for example minimum > maximum, an empty enum, a false const together with a required true) before any call.
   - Whether the hung call used quota is unknown.
6. **Argument errors** (4, 4b) give exit 2, clap text on stderr and empty stdout in about 73 ms, with no model call. The error text includes a "tip: a similar argument exists" line and the usage line.
7. **Tool lockdown: PLAN's denylist alone leaves optional tools in the prompt.**
   - With the ai-probe denylist (case 2), input_tokens is 8932. With `--tools todo_write` plus the full documented denylist (case 2c), it is 4464. The answer is the same.
   - The debug log of 2c says:
     - web_search, web_fetch and write_file "matched nothing" (web tools are already removed by `--disable-web-search`; write_file is not in the default profile);
     - todo_write is "recognized but not enabled";
     - the profile is `agent=grok-build-plan` even with `--no-plan`.
   - The bundled docs in the binary list these tool IDs: `run_terminal_cmd, grep, read_file, search_replace, list_dir, web_search, web_fetch, todo_write, task`. `Agent` / `Agent(type)` entries block subagents.
   - The docs also say: "When `--tools` is set, only the listed tools are available and default tool injection is disabled", and `--disallowed-tools` runs after `--tools`.
   - Recommended B13 argv: add `--tools todo_write` and the denylist `run_terminal_cmd,grep,read_file,search_replace,list_dir,web_search,web_fetch,todo_write,task,Agent`.
   - Two points are still UNVERIFIED and need a streaming-json capture:
     - the 2c log still reports `tool_count=2` in its slash-command advertisement line, and what those 2 are is unknown;
     - the turn log line says `backend_search_active=true` even with `--disable-web-search`, and whether a server-side search can still run is unknown.
8. **Memory and time.**
   - Model calls peak at 102 to 121 MB VmHWM (one process, no children). `grok models` peaks at 38 MB.
   - Successful calls take 2.8 to 9.8 s. The 1536 MiB cap in PLAN 5.2 leaves a wide margin.
9. **Processes and files.**
   - No grok process survived any call: no leader daemon was started.
   - The cwd stayed empty.
   - The number of top-level entries in `~/.grok/sessions` stayed at 2 (count only; the sessions were not opened).
10. **`grok inspect --json` shows several imports and inconsistencies.**
    - External compatibility imports are on by default: skills, rules, agents, MCPs, hooks and sessions of Cursor and Claude, and sessions of Codex.
    - It reads Claude's managed-settings path `/etc/claude-code/managed-settings.json`.
    - It ships 21 bundled skills.
    - It marks the empty cwd `projectTrusted: true`.
    - It reports channel "unknown" although config.toml says `channel = "stable"` (`version --json` agrees with "unknown").
    - In this trial container, HOME also holds ~/.claude and ~/.codex. The per-provider uid homes of the plan avoid that.
    - The config key that switches the imports off is UNVERIFIED.
11. **The PLAN 5.2 wrapper** (`setpriv --pdeathsig KILL --no-new-privs` + `prlimit`) runs inside this container (5c). This is partial evidence for C12: the flag is accepted, but delivery of the death signal itself was not tested.
12. **Hidden flags (UNVERIFIED, not run).** The binary's flag table also names `--no-ask-user`, `--storage-mode`, `--fs-read`, `--no-memory`, `--no-wait-for-background`, `--background-wait-timeout-secs` and a todo gate. `--storage-mode` may give the ephemeral headless run the plan says is missing.
13. **Every `-p` run ends with a WARN.** The 2c debug log ends with "Resident session actor exited unexpectedly; reaping as DeadFailed", even though the exit is 0. It looks harmless, but a log classifier must not treat it as a failure.
14. **The container was unreachable mid-capture.**
    - From about 13:56Z to 14:11:24Z, trader-vps did not answer: TCP 22 timed out and ping was lost, while the router at 192.168.0.1 answered.
    - Process ids were low afterwards (pid 75, 92), so the container probably restarted.
    - The cause is unknown. No grok call was running at the time: the two case-2 attempts failed at SSH connect.
