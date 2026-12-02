# CLI fixture corpus of the brain (tasks B5 and B13)

One JSON file per provider and scenario of the S01-S26 matrix (brain plan task B5), for the
providers `claude_cli` (Claude Code 2.1.292), `agy_cli` (Antigravity agy 1.3.5) and, since task
B13's slices, `codex_cli` (Codex CLI 0.162.1) and `grok_cli` (Grok CLI 1.0.52), plus the
CAPTURED controls (`k01`, `k02`). Grok S09 adds a clearly SYNTHETIC controlled-owned-pipe
cell. Its unit adapter is not peer authentication or a captured vendor event; acceptance also
requires the exact fixture hash and payload on the genuine UID1120/1134 route described below.
`tests/unit/brain/test_fixture_conformance.py` runs every
file through `trader_domain.brain_cli` and checks the outcome it names, its provenance and that no
secret is in it; the fake CLIs of task B6 replay the same files. The tests never read `.cache`.

## Provenance

* **CAPTURED**: trimmed copies of the redacted O2 transcripts, recorded on the
  router container (Debian 13, arm64) with the plan's production flags by the capture kit:
  `.cache/brain-design/captures/claude/` (`s01-schema-valid.txt`, `s02-schema-fail.txt`,
  `s10-signed-out.txt`, `c01-status-in.txt`, `c01b-status-out.txt`, `c04-invalid-flag.txt`,
  `c05-version.txt`), `.cache/brain-design/captures/agy/` (`02-success.txt`,
  `03-schema-unsatisfiable.txt`, `04-invalid-flag.txt`, `05-version.txt`,
  `s10-signed-out.txt`) and, from 2026-10-24, `.cache/brain-design/captures/codex/`
  (`runB2-out.txt` the success call, `runC-out.txt` the schema-constrained answer,
  `runB-out.txt` the dead-token call, `case1-login-status-20261024.txt`,
  `case1b-login-status-signed-out.txt`, `case4-exec-invalid-flag.txt`, `case5-version.txt`).
  Those folders are git-ignored; each fixture names its file and the
  first 16 hex digits of the file's sha256. Only standard output and standard error are kept
  (blank lines dropped); the capture headers (environment, argv, memory samples) are not.
* **DOC**: a vendor text the brain plan cites (code.claude.com/docs/en/errors).
* **SYNTHETIC**: derived from a CAPTURED cell or a DOC text, as each file's `derivation` says
  (for example S05 is the CAPTURED S01 stream with exit 1). Every SYNTHETIC cell says why it is
  not CAPTURED.

## Redaction

Everything was redacted twice: on the router by the capture kit (e-mail addresses, JWTs, keys,
account and organisation ids, URL query values, long tokens), then again by the O2 redactor
`.cache/brain-impl/B5/redact.py` (uuids, session and vendor object ids such as `msg_`, `req_`,
`toolu_`, thinking signatures, cost figures). The redactor is stdlib Python and is meant to run on
the router for every later capture (brain plan section 3.5). No credential file was ever read or
copied.

## Format

```
{"scenario", "provider", "title", "provenance", "source", "derivation", "redactions",
 "input": {"kind", "now_utc", "exit_code", "signal", "stop", "model",
           "stdout_lines", "stderr_lines"},
 "expect": {"reason", "detail_code", "quota_until_utc", "output_json"},
 "not_applicable"?}
```

`kind` is `call` (parse the output and classify the call), `status` (the status probe),
`version` (`--version`), `watch` (the runner's live stop on standard error), `model` (the spec's
model grammar), `owned_tool_fault` (only SYNTHETIC Grok S09, controlled real pipe to negative
fault DATA), or `not_applicable` (a cell that cannot occur for that provider, with the reason).
Each output line is stored as one string; the stream is the lines joined with a newline after
each. `stop` is the runner's own stop (`brain_cli.RunnerStop`), `now_utc` the injected clock.

### Streams

`stdout_lines` and `stderr_lines` keep each retained line on the stream the CLI wrote it to,
never a stream chosen for a parser. A cell's derivation may explicitly withhold lines, such as
the captured forbidden-shape request ids in Codex S10. A `status` cell is parsed from the
stream selected for the original status parser
(`cli_fixtures.status_text`): standard error for `StatusParser.CODEX_LOGIN_STATUS`, chosen by the
same stream predicate as `trader_harness.supervisor.account_control` and `attest_result`,
standard output for every other provider. This corpus evaluates the parser itself:
`account_control._report` currently admits parsing only for exit 0, so its signed-out exit-1
path still reports CLI_ERROR; the Phase 6 owner must qualify that runtime path separately.
`codex login status` writes its state line on standard error and nothing on standard output (case1 and case1b: 0 bytes of stdout), so Codex K01 and S11 keep
that line in `stderr_lines` with `stdout_lines` empty.

### Runner-stop endings

A call the runner stops (S18-S21) records the stop and how the process ended. Claude and agy
record a signal (15, 15, 9, 15). Codex S18-S21 record exit 0 and no signal, and are kept so: the
attestd and helper result contract does not rule that ending out. The helper's `_terminate`
sends TERM to the group, waits its grace, sends KILL, then reports the leader's raw waitpid
status, which is the CLI's own exit when the CLI handles TERM and exits 0, or when it ended
between the helper's last exit check and the stop (the RSS check runs before that exit check, a
cancel can arrive during the one-second control wait, and an OUTPUT_LIMIT cancel can find the
child already exited). attestd's `_wait_status` maps any normal exit to its exit code whatever
the stop, and `CallOutput` accepts a stop with exit 0 (only an attested answer needs no stop).
`classify` puts the runner's stop before the exit code, so the outcome is the same. The fake
CLIs replay such a cell as a call that waits to be stopped and, on the stop's TERM, exits with
the recorded code.

## Grok B13 continuation

The retained Grok directory had 27 cells: S01-S26 except S09, plus K01 and K02. The new S09
completes the 111-file source matrix. All 110 retained JSON files remained byte-for-byte
unchanged at that continuation, including the 83 Claude, Gemini and Codex files (the Codex K01
and S11 stream correction under "Streams" came later). Matrix expectations and minimum CAPTURED
requirements remain independently typed from the plan and capture facts. Adding a file or
passing the unit adapter does not alone establish full corpus or Phase 6 acceptance.

The source is the retained, sanitized `.cache/brain-design/captures/grok/` directory. CAPTURED
S01 uses `02c-strict-tools.txt`; S02 uses `03a-schema-conflict.txt`. The captured S02 answer
`{"ok":false,"n":0}` satisfies the enforced JSON schema despite the conflicting prompt, so the
CLI outcome is an answer (`None` reason); task B2 owns semantic grounding. S11 uses the actual
signed-out `grok models` stdout in `s11-signed-out-models.txt` (2026-10-24), not a guessed call
error. K01 and K02 use `01-status-models.txt` and `05-version.txt`. S18 retains the empty output
and outer timeout exit 124 from `03b-schema-unsatisfiable.txt`; S24 uses the actual stdout,
stderr and exit 2 from `04-invalid-flag.txt`. Each CAPTURED file records its source digest.

The retained B5 redactor removes UUIDs, session/request ids, tokens and captured cost figures.
Grok cost ticks and reasoning summaries are also replaced explicitly, and JSON whitespace is
normalized. No account or credential file was read. SYNTHETIC cells name their derivation;
captured status wording reused in S10 does not become a captured signed-out call. Call sign-out,
quota, throttle and overload response shapes remain uncaptured and classify as `CLI_ERROR`
without a quota-reset claim. S25 is N/A only for the absent typed API-method field in this
captured account-status route. It does not claim that Grok CLI cannot support API keys.

S09 remains required as `LOCKDOWN_VIOLATION`; the captured Grok envelope still exposes no tool
event. `s09-documented-tool-event.json` is SYNTHETIC: its documented top-level `tool_call`
discriminator and later clean text are controlled writer bytes, not an observed vendor frame.
The dedicated test adapter uses actual owned stdout and control descriptors through the native
`ToolFaultExecution` observer, its bound negative encoder, the independent untrusted DATA codec
and the existing pure normalizer. It creates no authenticated receipt, attestation, successful
answer, `BrainCallResult`, CLI version or execution time. Only this declared SYNTHETIC Grok S09
may use the new kind; all existing input keys, kinds and capture minima retain their meaning.

Before accepting S09, a separate frozen-source Linux supplemental proof must bind this exact
tracked fixture hash and reconstructed stdout bytes to an actual UID1120 server and UID1134
client, native peer checks, the real authenticated client and Runner refusal. Earlier generic
UID controls cannot donate that fixture-specific proof. The unit adapter and corpus tests never
read that cache evidence. Release digests, installed vendor tool visibility, a production
execution factory, IMAGE/SF1 and full Phase 6 remain separate requirements; this synthetic cell
claims none of them. No extra login, model request, vendor capture or paid call is performed.
The tests never read `.cache`.
