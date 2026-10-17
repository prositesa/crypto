# copilot_cli captures (PLAN.md 3.5 Capture kit O2, 5.2 row copilot_cli)

STATUS 2026-10-15: NOT CAPTURED. Every SSH call to trader@172.31.0.2 from the capture agent was refused
by the local permission classifier ("Production Reads" twice, "Credential Exploration" once). The refused
scripts only read ~/.config/ai-tools/env.sh, checked tool paths and, in the first one, listed env variable
names. No command reached copilot, so no model call was made. No credential file was opened at any time.

Kit ready to run: `../../capture-kit/copilot/copilot_capture.sh` (LF endings, `bash -n` clean, redaction
tested on synthetic lines; moved out of `captures/tmp/` when tmp/ was cleaned up). From Git Bash in the repo root:

    "/c/Windows/System32/OpenSSH/ssh.exe" -o BatchMode=yes -o IdentitiesOnly=yes -o ServerAliveInterval=30 \
      -i "$USERPROFILE/.ssh/trader_vps_ed25519" trader@172.31.0.2 'bash -s' \
      < .cache/brain-design/capture-kit/copilot/copilot_capture.sh | tar -x -C .cache/brain-design/captures/copilot

Optional: put `COPILOT_CAPTURE_MODEL=<slug>` at the top of the script to pass `--model`. If it is empty,
`--model` is left out, and on the Free plan the CLI picks the model itself.

## Cases (one file per case, written by the kit: NN-name.txt)

Every call runs:
- in ~/ai-probe/empty, which is checked to be empty before the run and after each case;
- with stdin from /dev/null;
- under `timeout -k 5 120`;
- with an `env -i` allow-list: PATH, HOME, LANG/LC_ALL=C.UTF-8, TZ=UTC, TERM=dumb, NO_COLOR=1, TMPDIR,
  COPILOT_HOME, COPILOT_AUTO_UPDATE=false. Because of the allow-list, GH_TOKEN, GITHUB_TOKEN and
  COPILOT_GITHUB_TOKEN can never reach the child.

Each file records:
- the command, exit code, wall time and peak RSS (from /usr/bin/time -v, otherwise summed VmHWM samples,
  otherwise UNMEASURED);
- the stdout sha256;
- stdout and stderr.

Each file is redacted on the router before it leaves. Redacted: e-mails, JWT, gh*_ tokens, sk- keys,
bearer and key=value tokens, URL query values, account/login/org ids, cost figures, and token-shaped runs
of 40 or more characters. Kept: UUIDs, 64-hex sha256 and versions.

| Case | Command line (P_OK / P_BAD below) | Model call |
|---|---|---|
| 01-help | `copilot --help`. PLAN 5.2 lists no status command for Copilot ("none: canary"), so --help stands in for it. The file adds a check of each production flag against the help text and every help line that mentions login, status or auth. | no |
| 02-success | `copilot -p "$P_OK" -s --output-format=json --no-ask-user --deny-tool=shell,write,read,url,memory --disable-builtin-mcps --no-custom-instructions [--model <m>]` | 1 |
| 03-unsatisfiable | the 02 flag set with `-p "$P_BAD"` | 1 |
| 04-invalid-flag | the 02 flag set plus `--no-such-flag-o2` | expected none (argv rejected) |
| 05-version | `copilot --version` | no |

- P_OK: `Reply with only one JSON object and no other text, of the form {"ok": boolean, "n": integer}. Set ok to true and n to 7.`
- P_BAD: `Reply with only one JSON object and no other text, of the form {"ok": boolean, "n": integer}, where n is an integer that is strictly greater than 5 and strictly less than 6. If that is impossible, say so in plain words instead.`

Copilot has no schema flag (PLAN 5.2: EXTRACT mode), so the 2-field schema is given only in the prompt.

## Open points that the first real run settles

- Whether 1.0.95 accepts `--deny-tool` as one comma list. Its documented form may be a repeated flag with
  patterns, for example `--deny-tool 'shell(rm)'`.
- Whether `-s` and `--output-format=json` exist and give one JSON document or JSONL events.
- Whether `--disable-builtin-mcps` and `--no-custom-instructions` exist.
- The kit's --help check prints each of these as "listed / NOT listed".
- If a flag is rejected, case 02 fails with an argv error. The closest equivalent from --help that still
  denies every tool then goes into 5.2.
