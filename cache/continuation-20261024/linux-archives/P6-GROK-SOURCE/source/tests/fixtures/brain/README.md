# CLI fixture corpus of the brain (tasks B5 and B13)

One JSON file per provider and scenario of the S01-S26 matrix (brain plan task B5), for the
providers `claude_cli` (Claude Code 2.1.292), `agy_cli` (Antigravity agy 1.3.5) and, since task
B13's Codex slice, `codex_cli` (Codex CLI 0.162.1), plus the CAPTURED controls (`k01`, `k02`).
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
