from pathlib import Path

p = Path(__file__).resolve().parent.parent.parent / "PLAN.md"
t = p.read_text(encoding="utf-8")
reps = [
    # 4.3 packages
    ("- Size ESTIMATE: 6,000-8,000 lines including bench and si; the hot path (sbox) is about 4,500.",
     "- Size ESTIMATE: 7,500-10,000 lines including bench, si and attestd; the hot path (sbox) is about 5,500."),
    ("| wire.py, codes.py | the sbox.sock and sbgk.sock frame schemas v1; GUARD.* codes |",
     "| wire.py, codes.py | the sbox.sock, web.sock and sbgk.sock frame schemas v1; GUARD.* codes (the _RACE codes included) |\n| fsio.py | rule SF-1 (safe reads and writes of shared folders) |\n| data/peers.toml, data/egress.toml | the verb and peer matrix of every socket and sbox's egress hosts, as data that sbgk diffs (4.4, 4.9) |"),
    ("| gate/ | the sbox.sock server and peer matrix; a stdlib http.client TLS sender (single-use write connections, one spare per write host, no automatic retry); exchange clock estimators; the journal; listenKey; the private WebSocket relays |",
     "| gate/ | the sbox.sock server with admission control and the peer modes PA-1/PA-2; web.sock, root.sock and gk.sock; a stdlib http.client TLS sender (single-use write connections, a GENERAL and a PROTECT spare per write host, sender pools, no automatic retry); the G13 buckets and G18 weight lanes; exchange clock estimators; the journal; sbox's own listenKey; the private WebSocket relays of all four venues; attest.py |"),
    ("| guard/ | rules.py (GR-1, pure, Decimal); view.py (its own signed reads and streams); market.py (its own public mark and ticker view); authority.py; latches.py; steps.py (climb ladders); backstops.py; canary.py |",
     "| guard/ | rules.py (GR-1, pure, Decimal); cover.py (VALID_STOP, cover, S*_pos); accounting.py (A_v, GV-0); view.py (its own signed reads and streams); market.py (its own public mark, funding and ticker view, in its own thread); leverage.py (L_g and the tier tables); authority.py; latches.py; steps.py (per-venue climb ladders); backstops.py (B1-B4); canary.py (with the drill set) |"),
    ("| consent/ | LIVE consent, HALT, venue switches, manual sessions, the ceiling store, the charter-core store |",
     "| consent/ | LIVE consent (with the ceiling-hash rebinding), HALT, venue_switch records, manual sessions, the ceiling store, the charter-core store, permission states |"),
    ("| mail/ | the SMTP sender (replaces P17 notify/smtp.py); Arabic templates; the sanitizer |",
     "| mail/ | the SMTP sender (replaces P17 notify/smtp.py); mail identity; closed Arabic templates; the budgets; the sanitizer |"),
    ("| approve/ | approval codes; devices and pairing; the sbweb server and its frozen static assets |",
     "| approve/ | approval fingerprints; devices, pairing and the anti-phishing phrase; the sbweb server and its frozen static assets |\n| attestd/ | the decision-CLI attestor that runs in trader-brain as uid 1120, with data/deciders.toml (4.7); installed there from link/sbrel |"),
    ("| si/ | classify.py, data/paths.toml, tripwires.py, ratchet.py, data/policy.toml, data/metrics.toml, mirror.py, data/coders.toml, shadow_compare.py, data/review_checklist.txt, data/injection_patterns.txt |",
     "| si/ | classify.py and classify_child.py, data/paths.toml, tripwires.py, ratchet.py, pins.py, data/policy.toml, data/policy_rehearsal.toml, data/metrics.toml (the hard-guard metrics only), mirror.py, data/coders.toml, shadow_compare.py, data/review_checklist.txt, data/injection_patterns.txt |"),
    ("| bench/ | the router judge: snapshot, PytestRecorder, observe/compare and fingerprints (moved from scripts/linux_gate.py); shards; the flake rule; the mutation driver; the bundle builder; SI-CERT |",
     "| bench/ | the router judge: snapshot, PytestRecorder, observe/compare and fingerprints (moved from scripts/linux_gate.py); shards; the flake rule; the pause point; the judge child for safe-box candidates; the TASK renderer (task.py); the mutation driver; the bundle builder; SI-CERT |"),
    ("| data/MANIFEST.toml | the sha256 of every safe-box file, every frozen test file and every safe-box lock row |",
     "| data/MANIFEST.toml | the sha256 of every safe-box file, every frozen test file (with its kind INVARIANT or PIN and its bound data) and every safe-box lock row |"),
    ("- risk_ceilings.py: CeilingKey, CeilingView, GuardFacts and the pure fence functions fence_form, fence_risk and fence_leverage;",
     "- risk_ceilings.py: CeilingKey, CeilingView, GuardFacts and the pure fence functions fence_form, fence_risk, fence_funding and fence_leverage, plus paper_guard_facts;"),
    ("- src/trader/si/ (sictl);",
     "- src/trader/si/ (sictl), with src/trader/si/data/metrics.toml (the non-hard-guard metric catalogue);"),
    ("- the deploy/router entrypoint and supervisor tables for ROLE=sbox and ROLE=workshop;\n- the trader_release.py SI verbs;\n- routeros/sbox.rsc and workshop.rsc.",
     "- the deploy/router entrypoint and supervisor tables for ROLE=sbox and ROLE=workshop;\n- the trader-brain supervisor's CLI spawn and fd-handoff helper and the link/sbrel reader;\n- the workshop sign-in wrapper and its ForceCommand account;\n- the trader_release.py SI verbs;\n- routeros/sbox.rsc and workshop.rsc, and the start, stop and watch script edits."),
    # 4.13 step 4 note
    ("Any failure or OOM refuses the flip. The workshop bench key is therefore not trusted for SAFE_BOX releases.",
     "Any failure or OOM refuses the flip. The bench already ran these suites earlier from /opt/sb-active; this re-run exists so that the workshop bench key is not trusted for SAFE_BOX releases."),
    # G2 key IP binding (ATK-10 part A)
    ("- GO LIVE needs a fresh OFF read on every connected venue; activating a venue needs a fresh OFF read on that venue.",
     "- GO LIVE needs a fresh OFF read on every connected venue; activating a venue needs a fresh OFF read on that venue.\n- The key check at connect, at renewal and in every permission read also reads the key's IP allow-list (ATK-10). Any entry other than the fixed relay IP/32, or an unbound key, is a FAIL (no longer a WARN) on every venue: the key is not activated, or that venue is blocked as for a fingerprint change. A key captured outside sbox therefore cannot sign from any address the bot controls."),
    # digest gap figure (QR-12 D)
    ("| Daily digest line | \"التطوير الذاتي أمس: نُشر {n}، قيد التجربة {m}، رجوع {k}، ينتظرك {w}، مجمّد تلقائياً منذ {d} يوم\", plus the chain heads of sbox.db and si.db (the C29 anchors) |",
     "| Daily digest line | \"التطوير الذاتي أمس: نُشر {n}، قيد التجربة {m}، رجوع {k}، ينتظرك {w}، مجمّد تلقائياً منذ {d} يوم\", the line \"أسوأ خسارة لو قفز السعر فوق كل الأوقاف الآن: {g}\" (QR-12; the same figure is on the safe-box page), plus the chain heads of sbox.db and si.db (the C29 anchors) |"),
    # SI1 clock goldens (PLAT-20)
    ("    - G8 counts distinct (venue, symbol) pairs: TWAP slices and an ADD do not raise the count.",
     "    - G8 counts distinct (venue, symbol) pairs: TWAP slices and an ADD do not raise the count;\n    - clock: with a boot clock 90 days ahead or 1 day behind the exchange-corrected clock, no step up, latch clear or approval is accepted, and the 7-day pace and the 86,400 s rest are measured on the corrected clock (PLAT-20)."),
    # 4.19
    ("| Brain plan | runner lockdown; the discussion protocol; quorum C22; armings; DRILL consent; the B7 budgets; the B11 sign-in flows (reused for the workshop coders); BRAIN_CHARTER_V1 |",
     "| Brain plan | runner lockdown (runners on the new uids 1131-1139, decision CLIs run by attestd); the discussion protocol; quorum C22; the risk veto B4; armings; DRILL consent; the B7 budgets; the B11 sign-in flows (trading CLIs only; the workshop coders sign in through the workshop's signin account); BRAIN_CHARTER_V1 |"),
    ("| Phase 5 | the dispatch write-ahead order (tx1, tx2); classify_write_outcome; write.status for recovery; Recon, protection and E13 S0-S11; PaperVenue (E15); LiveGate and lva_ (E16); AdminApi (E17); OWN_CLIENT_ID_RE |",
     "| Phase 5 | the dispatch write-ahead order (tx1, tx2 with the boot id); classify_write_outcome; write.status for recovery; Recon (D14 with GUARD_BACKSTOP), protection and E13 S0-S11; PaperVenue (E15); LiveGate and lva_ (E16); AdminApi (E17); OWN_CLIENT_ID_RE |"),
    ("| KR | the Kraken tables (pending) |",
     "| KR | the Kraken tables and safe-box rows (KR-W1.., the read rule, B1), pinned by kr-design |"),
    ("- to P4 and P5: GuardFacts, the gate and the codes;",
     "- to P4 and P5: GuardFacts, PaperGuardFacts, the gate, guard.leverage_bound and the codes;"),
    # 4.15
    ("**New package path** (automatic outside the safe box, readme :173). A coder runs `si-bench dep`. mirror uid 1211 then applies the safe-box rules in trader_safebox/si/mirror.py:",
     "**New package path** (automatic outside the safe box, readme :173). A coder runs `si-bench dep`. mirror uid 1211 then applies the safe-box rules in trader_safebox/si/mirror.py (it treats fetched wheels as zip data and never imports or runs them; job venvs are installed from the mirror only inside loopback-only namespaces):"),
    # 4.14
    ("   - The coder's TASK is generated by code from validated fields, never from brain prose.",
     "   - The coder's TASK is generated by the bench (safe-box code, bench/task.py) from fields it re-validates itself, never from brain prose. Everything that arrives over si.sock is treated as attacker-controlled (F4)."),
    ("5. **Least authority.**\n   - Coders hold no key, have no exchange route and see no safe-box paths.\n   - Web tools, MCP, hooks and project settings are off. For Claude Code: `--setting-sources user` or `--safe-mode`, `--strict-mcp-config` with an empty config, limited `--tools`, `--permission-prompts none`, `--no-session-persistence`. The equivalents for the other CLIs are captured in SI19 (U5).\n   - Reviewers have no tools.",
     "5. **Least authority** (ATK-09, PLAT-02).\n   - Coders hold no trading key, have no exchange route and see no safe-box paths; candidate code they write runs only in loopback-only namespaces.\n   - Web tools, MCP, hooks and project settings are off. For Claude Code: `--setting-sources user` or `--safe-mode`, `--strict-mcp-config` with an empty config, limited `--tools`, `--permission-prompts none`, `--no-session-persistence`.\n   - Blocking the read of its own sign-in is the PRIMARY defence. Claude Code gets a root-owned managed-settings file in the image with permissions.blockReadsOutsideWorkingDirectories true; deny rules Read(~/.claude/**), Edit(~/.claude/**), Read(//proc/**) and Read(//etc/**); and the Bash tool allowed only as `Bash(si-bench *)` (permission mode dontAsk).\n   - A coder profile is accepted only if the CLI itself enforces a deny-by-default tool set, without any OS sandbox: read and edit tools confined to the clone; no shell tool, or only the exact prefix `si-bench`. A CLI whose only command confinement is an OS sandbox runs edit-only (Codex: `-c features.shell_tool=false -c features.unified_exec=false`, as brain C14), and the bench runs its tests between attempts. A CLI that cannot drop its shell is review-only or disabled. A sandbox-bypass flag is never passed.\n   - SI19's live probe proves it per CLI and version (a scripted session told to print or copy its own credential file and /proc/self/environ must fail); the F5 exit scan is the backstop. The equivalents for the other CLIs are captured in SI19 (U5).\n   - Reviewers have no tools."),
    ("8. **E-mails to him.** Facts come from templates. The single AI-summary slot passes the sanitizer (4.17), and approval cards carry no AI persuasion.",
     "8. **E-mails to him.** Facts come from closed templates. The single AI_TEXT slot exists only on the CORE deployment e-mail and the weekly report, and passes the sanitizer (4.17). SAFE_BOX approval cards and their e-mails carry NO AI prose at all: no summary, no reviewer notes, no recommendation (4.13 step 2)."),
    # 5.1 laws
    ("   - No real order in any test, drill or rehearsal. The only exception is DR-9, which is his own act on his yes.",
     "   - No real order in any test, drill or rehearsal. The only exceptions are the automatic DR-9 / MV29 drills after GO LIVE, at the venue minimum under a brain DRILL consent, and the drill set of a post-GO LIVE canary (4.13). SI28's rehearsal uses loopback fakes only (CA-24)."),
    ("   - Never in code, tests, logs, portal JSON, SSE, e-mails, prompts, workshop inputs or diffs. Tests use canaries.",
     "   - Never in code, tests, logs, portal JSON, SSE, e-mails, prompts, workshop inputs or diffs. Tests use canaries. A Binance listenKey and the coders' CLI sign-ins count as secrets here (ATK-21, ATK-09); no code, pairing token or approval secret is ever e-mailed (row :180)."),
    ("   - He types the vault key, the SMTP password and exchange secrets himself, at the hidden prompts of /container/shell trader-sbox. Exchange keys can also go through the sealed key flow of the safe-box page.",
     "   - He types the vault key, the SMTP password (`trader-safebox mail set`) and exchange secrets himself, at the hidden prompts of /container/shell trader-sbox. Exchange keys can also go through the sealed key flow of the safe-box page, which shows his phrase."),
    ("   - Frozen test files carry the header line `# FROZEN: safe-box invariant` and are listed in MANIFEST.",
     "   - Frozen test files carry the header line `# FROZEN: invariant` or `# FROZEN: pin <bound data path>` and are listed in MANIFEST with that kind (4.9)."),
    ("   - The safe-box page also requires frame-ancestors 'none' and the source-address allow-list.",
     "   - The safe-box page also requires frame-ancestors 'none', the source-address allow-list, a Host check, the device check made by sbox itself, and his phrase in the header after the device verifies."),
    # 6.0
    ("- **L-2.** Insert the SI rows into .cache/ROADMAP.md at the slots named below.",
     "- **L-2.** Insert the SI rows into .cache/ROADMAP.md at the slots named below, including SI6A and the brain-lane row \"BR-AUTH | after MERGE-A #26 and SI0, with BR-B8 #48 | main tree\" (6.C). Mark ROADMAP B2 done (evidence: CRYPTO-brain/.cache/linux-gate/BR-B2 run-0001, 2026-10-15T21:07Z, and BR-final)."),
    ("  - M§57: coding agents get a shell only inside the workshop sandbox;\n  - learning N8 and LX D3 are superseded outside the safe box.",
     "  - M§57: coding agents get a shell only inside the workshop sandbox (and only the si-bench command);\n  - M§58: the safe box's backstops B1-B4 (the user-added independent watchdog) may submit risk-reducing orders only: reduce-only or closePosition, own positions, roles gps, gfl and gfd;\n  - learning N8 and LX D3 are superseded outside the safe box."),
]
for a, b in reps:
    n = t.count(a)
    assert n == 1, (a[:80], n)
    t = t.replace(a, b)
p.write_text(t, encoding="utf-8")
print("ok", len(reps))
