# Login-screen corpus of the brain (task B6, sign-in relay)

One JSON file per provider and cell, `tests/fixtures/brain/<provider>/login/lNN-<slug>.json`, for
`claude_cli` and `agy_cli`, cells L01 to L26. Each cell is a sign-in screen as the CLI's official
sign-in shows it in a PTY, and what the sign-in screen reader `trader_domain.brain_cli.extract_login`
must make of it. `tests/unit/brain/test_login_corpus.py` runs every cell through it. The corpus is
the parity oracle of the sign-in relay's own detectors under brain AMENDMENT 6 (attestd's input
and output gates, design P78-2 D2/R7): a pinned copy of a detector must give the same view on
every cell. The files sit one folder below the B5 corpus, outside its `*/*.json` glob, so the
S01-S26 conformance run does not read them.

## Provenance

* **CAPTURED**: agy L01 is the sign-in part of the redacted O2 transcript
  `.cache/brain-design/captures/agy/s10-signed-out.txt` (the same lines as the stderr of
  `agy_cli/s10-signed-out-call.json`, before the interruption).
* **SYNTHETIC**: every other cell. No Claude login transcript exists yet (`CLAUDE_SPEC.unverified`:
  the sign-in hosts, the paste prompt and the success line are expected, not captured; the B6
  login transcript settles them), so every Claude cell says so in its derivation. Each refusal
  cell holds one kind of hostile screen: a look-alike, sub-domain, suffix-attached or
  trailing-dot host, a user part, a scheme, a port, a hidden OSC-8 link target, a password or
  passphrase prompt (English, its plural and both Arabic words), and token-shaped text, including
  long runs that each lack one character class and therefore are NOT token-shaped. L22 to L26 pin
  the bounds: a 40-character mixed run is token-shaped and a 39-character one is not, a notice
  that says "passwordless" is no password prompt, a plural "Passwords:" prompt is one, and a
  token-shaped run inside an allowed URL is not reported (the URLs are left out of the token
  check).

The tests never read `.cache`.

## Format

```
{"scenario", "provider", "title", "provenance", "source", "derivation",
 "input": {"pty_lines", "slots"},
 "expect": {"url_ok", "refusal", "refused_host", "paste_prompt", "password_prompt",
            "token_shaped", "success"}}
```

The screen is the lines joined with `\r\n` after each (a PTY writes CR LF). `expect` is the
`LoginView` the reader must give: `url_ok` is true when the screen's URL was accepted, `refusal`
the `UrlRefusal` value of the first refused URL (or null) and `refused_host` its host.

## Slots

A secret-shaped input is never stored literally: the corpus is scanned with the B5 shapes
(`FORBIDDEN_SHAPES` of `tests/unit/brain/test_fixture_conformance.py`: e-mail, JWT, prefixed
token, long base64 run and the rest). Such an input is a named slot in `pty_lines`, written
`{name}` and listed in `slots`; the test expands it at run time from parts held in the test
module. The slots are `{userinfo_url}` (an allowed host as the user part of another host, which
reads as an e-mail address), `{token_prefixed}` (a vendor-prefixed token), `{token_long_run}`
(a long run with digits, lower and upper case letters) and `{token_run_forty}` (the first 40
characters of that run, the shortest token-shaped length).

File names avoid the word "password": `.gitignore` hides files named `*password*.[jtyic]*` (JSON
among them), so such cells say `pw` instead (L11, L24, L25).
