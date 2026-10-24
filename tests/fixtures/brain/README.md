# CLI fixture corpus of the brain (tasks B5 and B13)

One JSON file per provider and scenario of the S01-S26 matrix (brain plan task B5), for the
providers `claude_cli` (Claude Code 2.1.292), `agy_cli` (Antigravity agy 1.3.5) and, since task
B13's slices, `codex_cli` (Codex CLI 0.162.1) and `grok_cli` (Grok CLI 1.0.52), plus the
CAPTURED controls (`k01`, `k02`). The Grok S09 cell remains an explicit missing implementation
dependency, as described below; this corpus does not yet satisfy the full four-provider matrix.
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
model grammar) or `not_applicable` (a cell that cannot occur for that provider, with the reason).
Each output line is stored as one string; the stream is the lines joined with a newline after
each. `stop` is the runner's own stop (`brain_cli.RunnerStop`), `now_utc` the injected clock.

## Grok B13 continuation

The Grok directory contains 27 prepared cells: S01-S26 except S09, plus K01 and K02. The 83
existing Claude, Gemini and Codex JSON files remain byte-for-byte unchanged. Each Grok matrix
expectation was typed independently from the plan and capture facts. These additions have not
yet received native conformance acceptance.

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

S09 remains required as `LOCKDOWN_VIOLATION`. The captured Grok envelope exposes no tool event,
and the current runner/watch implementation does not yet provide the genuine typed bridge
needed to replay such a violation. No S09 file, CAPTURED tool event, N/A outcome or successful
answer is invented. The completeness assertion therefore expects 111 files while
the current corpus has 110; this debt must close through the actual B6 product path before
full corpus acceptance. The tests never read `.cache`.
