# Brain plan: verification of UNVERIFIED facts (lane D, 2026-10-23)

Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md (backup of its original bytes: backup/PLAN.md).
Method: every line containing UNVERIFIED plus every item of section 12 (lines 1467-1491) was researched on official sources only (vendor docs, help centers, official repos and issue trackers, the Linux man-pages project); access date 2026-10-23. Router, account and live-call facts are NOT WEB-VERIFIABLE and name the step that settles them; where the repo already holds router evidence (O2 captures of 2026-10-15) it is cited as REPO.

| ID | Fact | Verdict | Plan lines | File |
|---|---|---|---|---|
| D01 | RouterOS 7.24.5: DNS names in address lists | VERIFIED | 72, 238, 1486 | D01-routeros-address-list-dns.md |
| D02 | RouterOS 7.24.5: connection-state in filter add | VERIFIED | 239, 247, 1486 | D02-routeros-connection-state.md |
| D03 | RouterOS 7.24.5: envlist vs envlists | VERIFIED | 70, 71, 269, 271, 297-298, 1486 | D03-routeros-envlists.md |
| D04 | RouterOS 7.24.5: container dns= semantics | VERIFIED | 271, 1486 | D04-routeros-container-dns.md |
| D05 | RouterOS 7.24.5: value formats (sizes, times, signals) | VERIFIED | 212, 271-272 | D05-routeros-value-formats.md |
| D06 | RouterOS 7.24.5: cpu-list format | NOT WEB-VERIFIABLE | 212, 280, 282, 1486 | D06-routeros-cpu-list.md |
| D07 | RouterOS 7.24.5: /container/shell argument form | VERIFIED | 291, 302, 307, 1486 | D07-routeros-container-shell.md |
| D08 | Identical uid maps across RouterOS containers | NOT WEB-VERIFIABLE | 188, 1469 | D08-routeros-uid-maps.md |
| D09 | The 0.1.2 tar is still on nvme1 | NOT WEB-VERIFIABLE | 84 | D09-router-0-1-2-tar.md |
| D10 | Container kernel version (older than 5.8) | VERIFIED | 66, 86, 1488 | D10-routeros-kernel-version.md |
| D11 | Container page size (64 KiB pages break Copilot's ripgrep) | NOT WEB-VERIFIABLE | 86, 1488 | D11-container-page-size.md |
| D12 | Claude 2.1.292 Bun binary SIGILL on the CCR2116 (issue #79425) | CONTRADICTED | 66, 86, 1470 | D12-claude-bun-sigill.md |
| D13 | Claude CLI production flags exist | VERIFIED | 415, 1471 | D13-claude-flags-exist.md |
| D14 | Claude: `--tools ""` with --json-schema and --system-prompt-file | NOT WEB-VERIFIABLE | 415, 1472 | D14-claude-tools-empty-with-schema.md |
| D15 | Claude: does --restricted keep the subscription login | NOT WEB-VERIFIABLE | 415, 1473 | D15-claude-restricted-login.md |
| D16 | Claude: max-turns value (1 or 2) | VERIFIED | 415, 1474 | D16-claude-max-turns.md |
| D17 | Claude: login URL hosts | VERIFIED | 838, 1475 | D17-claude-login-hosts.md |
| D18 | agy: file credential store, file name, survival across restart | NOT WEB-VERIFIABLE | 66, 1478 | D18-agy-credential-file.md |
| D19 | agy: does `agy -p` need a PTY | VERIFIED | 416, 1479 | D19-agy-pty.md |
| D20 | agy: quota and auth texts | NOT WEB-VERIFIABLE | 1480 | D20-agy-quota-auth-texts.md |
| D21 | agy: interactive login menu keys | NOT WEB-VERIFIABLE | 416, 1481 | D21-agy-login-menu-keys.md |
| D22 | Codex: does the read-only sandbox start in the container | NOT WEB-VERIFIABLE | 1245, 1483 | D22-codex-readonly-sandbox.md |
| D23 | Codex: musl segfault #14474 at 0.162.1 | NOT WEB-VERIFIABLE | 1245, 1483 | D23-codex-musl-segfault.md |
| D24 | Grok, Copilot, Kimi: flag names | VERIFIED | 418-420, 1484 | D24-grok-copilot-kimi-flags.md |
| D25 | Grok, Copilot, Kimi: JSON shapes, exit codes, quota and sign-in texts | NOT WEB-VERIFIABLE | 1484 | D25-grok-copilot-kimi-shapes.md |
| D26 | Grok, Copilot, Kimi logout commands | VERIFIED | 1460 | D26-logout-commands.md |
| D27 | setpriv --pdeathsig and prlimit in the RouterOS container | NOT WEB-VERIFIABLE | 408, 1485 | D27-setpriv-pdeathsig-prlimit.md |
| D28 | Bun/Node start-up about 1-3 s CPU per call | NOT WEB-VERIFIABLE | 1400, 1487 | D28-bun-node-startup-cpu.md |
| D29 | Per-call RSS: cap 1536 MiB, typical 0.3-0.5 GiB | NOT WEB-VERIFIABLE | 1401, 1487 | D29-per-call-rss.md |
| D30 | Latency per call and local model speed | NOT WEB-VERIFIABLE | 86, 1487 | D30-latency-local-model.md |
| D31 | Copilot Pro: 1,500 credits a month | VERIFIED | 1420 | D31-copilot-pro-credits.md |
| D32 | Copilot Pro: one call every 2-4 h | NOT WEB-VERIFIABLE | 1420 | D32-copilot-call-cadence.md |
| D33 | import-linter: unknown module names | CONTRADICTED | 980, 1489 | D33-import-linter-missing-modules.md |
| D34 | Does test_layout pin the trader_domain module list | NOT WEB-VERIFIABLE | 1490 | D34-test-layout-module-pin.md |
| D35 | Binance address coverage of the DNS address list | CONTRADICTED | 241-245, 254, 1491 | D35-binance-address-coverage.md |
| X1 | Incidental: read-only container mounts exist on 7.24 | CONTRADICTED | 70 (not marked UNVERIFIED); AMENDMENT 6 line 1565 | X1-routeros-readonly-mounts.md |
| X2 | Incidental: Grok memory switch | STILL UNVERIFIED | 66, 418 (not marked UNVERIFIED) | X2-grok-memory-flag.md |

Totals over D01-D35: CONTRADICTED 3, NOT WEB-VERIFIABLE 18, VERIFIED 14.
X1-X2 are incidental findings on lines not marked UNVERIFIED.
