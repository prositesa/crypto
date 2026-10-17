# agy_cli captures (O2, PLAN.md 3.5 and 5.2)

Provider: Gemini via Google Antigravity CLI `agy` on the router container trader-vps (Debian 13 arm64), user trader, signed in with a personal Google account (Google OAuth). Captured 2026-10-15 about 19:00 UTC from the main loop over SSH with `capture-kit/agy/capture_agy.sh` (split by `split_capture.sh`) plus a signed-out case run with a fresh throwaway HOME (the real login untouched). Redaction on the router plus a local pass for uuids. Model calls used: 3 of 5. io_mode pipe (stdin /dev/null) works; no PTY needed.

| Scenario | File | Provenance | Exit | Wall | What it shows |
|---|---|---|---|---|---|
| environment, schemas, summary | 00-*.txt | CAPTURED | | | |
| version | 05-version.txt | CAPTURED | 0 | | |
| status | 01-status.txt, 01-help-flag-check.txt | CAPTURED | 0 | | no status command is documented; --help captured |
| S01 schema-valid answer | 02-success.txt | CAPTURED | 0 | 16.8 s | JSON envelope: status SUCCESS, structured_output {"n":7,"ok":true}, num_turns 2; response text also carries tool chatter; peak RSS about 250 MB |
| S02 schema the prompt cannot satisfy (100 <= n <= 200, prompt demands 7) | 03-schema-unsatisfiable.txt | CAPTURED | 0 | 49.1 s | status SUCCESS and exit 0 although the answer violates the schema (n = 7): agy does NOT enforce the schema; our validator must, and this case must map to ABSTAIN (schema violation), never to a decision |
| S10/S11 sign-in needed (HOME = empty throwaway dir) | s10-signed-out.txt | CAPTURED | 124 (outer timeout 60 s) | 60.3 s | stderr "Authentication required. Please visit the URL to log in:" with an accounts.google.com OAuth URL, then "Or, paste the authorization code here", then it blocks until its own 60 s wait ends; stdout JSON status ERROR, error "authentication failed or timed out". The runner must detect the stderr line early, kill the call and report NOT_SIGNED_IN instead of waiting |
| invalid flag | 04-invalid-flag.txt | CAPTURED | 2 | 0.43 s | stderr "flags provided but not defined" |
| S12 version mismatch | none | SYNTHETIC allowed | | | |
| login transcript | none | recorded first login only | | | |
