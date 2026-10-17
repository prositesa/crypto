### 6.B EXACT TEXT: P5 AMENDMENT 5 (append to .cache/p5-design/PLAN.md, replacing the placeholder at :2057-2058)

========================================================================
P5 AMENDMENT 5 2026-10-16 (the user): THE SAFE BOX. THE SIGNING GATE, THE ENDPOINT ALLOW-LIST AND THE VAULT BOUNDARY
========================================================================
Source: docs/spec/readme-answers.md rows "Full freedom for the bot and the brains" (:171), "What 'isolated' means for the bot's own code" (:172), "SAFE BOX" (:173) and "Kraken added as a fourth exchange" (:174). Design: .cache/si-design/PLAN.md sections 4.1-4.8 and 6 (hardened 2026-10-16, section 11 there); P4 AMENDMENT 8.

Scope:
- This text REPLACES the placeholder "P5 AMENDMENT 5 2026-10-16 (the user): THE SAFE BOX, PLACEHOLDER".
- It applies before E0. It binds sections 2, 4.1-4.5, 6, 7.6 and 13; tasks E0-E19; hardening H1-H5 and V; and the AMENDMENT 1, 3 and 4 items named below.
- Order: safe-box tasks SI0-SI5 of that plan land before E7 (SI5 needs E6), SI6 before E8, SI7 and SI8 around E16 (SI8 needs the E16 GO LIVE package). SI9 (the switch-over) comes after E17 and before E19; it does not wait for P17 FN18, which adds sbox's seccomp later.
- Order execution, reconciliation and protective orders become CORE-class code that the self-improvement pipeline changes automatically. The vault, the signers, the authenticated connections, the endpoint allow-list and the ceiling guard form the SAFE BOX, which changes only with his approval.

**1. PROCESS BOUNDARY.** This replaces section 2's "core (uid 1001) is the only process with the vault key and the signer".
- **Where sbox runs.** A new container, trader-sbox, uses the same image with ROLE=sbox, at 172.31.2.2/24 on its own bridge, with memory-high 640 MiB and memory-max 768 MiB (ESTIMATE, measured in SI10), restart-policy on-failure with restart-interval 30 s, and a RouterOS healthcheck. start-trader.rsc starts it first and waits up to 60 s for it to be healthy; core still waits for READY at E13 S0. RouterOS restarts the container when PID 1 exits or memory-max terminates it; the in-container supervisor restarts the sbox process.
- **What only sbox holds.** Its process sbox (uid 1010, nologin) receives the vault key on fd 3 from its supervisor. It is the ONLY process with:
  - the vault;
  - the exchange signers: Binance Ed25519, Bybit RSA-2048 (HMAC fallback), OKX HMAC with passphrase, Kraken HMAC-SHA512;
  - the SMTP app password;
  - the private CA key;
  - the sealed-intake keys;
  - the authenticated private WebSocket sessions and the Binance listenKey.

  It alone sends signed requests.
- **What core holds.** Core (uid 1001) holds NO secret: no fd 3, no TRADER_VAULT_KEY env (the trader-vps entrypoint exits 78 if one is present), no API key id, no listenKey, no signer, no logged-on session, and no import of signing primitives.
- **Where the safe-box code lives.** In package src/trader_safebox, in its own root-owned slot /data/sb/releases/<sv>, hash-checked at start and installed only by the trader-sbox supervisor against an approval token, by the slot protocol of .cache/si-design/PLAN.md 4.13.
- **Files.** /data/vault moves to /data/sb/state (sbox 0700).
- **The socket.** core reaches sbox only through /run/trader-sbox/sbox.sock:
  - a shared nvme1 folder (mounted read-only in trader-vps, which is not relied on as a boundary); the peer is checked at accept, with per-uid connection quotas, a 64 KiB frame cap and a 1 s frame deadline;
  - peer authentication PA-1 (SO_PEERCRED with identical uid maps, brain P0), or PA-2 (pinned per-peer keys) or PA-3 (TLS with pinned client keys) as the P0 result decides.
- **The peer matrix** is pinned in .cache/si-design/PLAN.md 4.4, as data (peers.toml) and in a frozen test:
  - core 1001: gate.write, gate.replace_stop, gate.read, write.status, stream.attach, authority.register, guard.facts, guard.leverage_bound, ceilings.get, charter.get, step.request, step.lower, step.reset, mail.send, backup.public_key, status; halt and venue.stop only when forwarding his live.stop, emergency.stop or core.sock venue.stop;
  - portal 1002: guard.facts, ceilings.get, charter.get, status, halt, venue.stop, approvals.list, link.open;
  - sictl 1007: guard.facts, ceilings.get, status, mail.send, plus its release verbs and policy.get on sbgk.sock;
  - deploy 1003: ceilings.get, status, halt, venue.stop, plus its release verbs on sbgk.sock;
  - root: halt, venue.stop, status;
  - sbweb 1012: no verb on sbox.sock; the human-act verbs on /run/sbox-local/web.sock only (a private socket in trader-sbox's own filesystem, peer uid 1012 with a pid inside sbox's PID namespace);
  - anyone else: closed at accept.
- No verb signs arbitrary bytes or returns a secret, a signature, a signed query, a listenKey or a session.
- **Egress.** The exchanges see signed traffic only from 172.31.2.2. The fixed-IP relay's policy route covers that address, and the earlier relay rule for 172.31.0.2 is removed, so no other container leaves from the relay IP. This replaces the MV split-egress addendum's 172.31.0.3.

**2. THE SIGNING GATE.**
- **Requests are structured.** Core builds every write and every signed read as a WriteRequest {venue, segment, endpoint_id, params, client_id, intent_id, envelope}, never as a URL, a query or bytes. sbox builds the canonical bytes from its row schema, signs exactly those and sends them itself. Signed reads are GET-only: gate.read never builds a WRITE row and takes no method from the caller.
- **The write path** keeps this plan's write-ahead order:
  1. tx1 RESERVE (fsync);
  2. tx2 MARK_SENT (fsync), meaning "handed to the signing gate"; the row stores the kernel boot id (tx2_boot_id);
  3. gate.write. sbox runs the allow-list and the guard, writes its journal row (write(2) before the bytes leave; fdatasync every 1 s), signs, and sends on a single-use connection (the pre-opened GENERAL or PROTECT spare when one is ready; each request on its own sender thread).
  - No fsync is added on the fast path, so P10 L-1 stays at exactly 2.
- **Outcomes** (E1 classify_write_outcome):

  | gate.write result | Outcome |
  |---|---|
  | REFUSED(GUARD.*), categorical kind | NOT_SENT with EXCH.GATE_REFUSED and the guard code. Zero bytes sent; never retried. Feeds P4 GUARD_DISAGREE |
  | REFUSED(GUARD.*), race kind | NOT_SENT. Never retried as the same dispatch, except GUARD.RATE: it carries retry_after_ms, and core retries a PROTECT, CLOSE, REDUCE or emergency close once, as attempt+1 under N2/N4, inside protect.verify_deadline_ms |
  | NOT_READY(CLOCK) | NOT_SENT; core re-sends a risk-reducing request at once and re-plans a risk-increasing one |
  | FAULT CONNECT | NOT_SENT |
  | FAULT WRITE or READ | INDETERMINATE |
  | SENT | classified by the venue adapter's write-outcome classifier on status and body |
  | sbox.sock error before the frame was fully written | NOT_SENT |
  | no answer within exec.gate.write_timeout_ms after the frame was written | INDETERMINATE |

  - INDETERMINATE is resolved first by write.status {client_id, tx2_boot_id}: NEVER_SENT means NOT_SENT (answered only when the boot id matches); SENT means classify; UNKNOWN means a venue query by client id (O16/O17). After a host reboot, N7 and S3/S6 stay as written: every SENT row is resolved by venue query, and no NEVER_SENT from before the reboot is acted on.
  - The UNKNOWN horizon is computed conservatively from the tx2 time + recvWindow + the clock bound + the gate timeout. It is tightened by the sign_ts that SENT returns.
- **Signed reads:** gate.read, one call, returning status, rate headers and body; costed by the gate's IP-weight lanes (G18).
- **User streams:** the private streams of all four venues, the Binance user stream included, are opened, authenticated and subscribed by sbox, and core reads their inbound frames through stream.attach. sbox sends no frame other than its own login, subscribe, ping and listenKey keepalive. Core never holds a listenKey.
- **Why sessions stay in sbox (DOC):** an authenticated OKX /ws/v5/private accepts order operations (.cache/mv-design/okx-v5/okx-docs-v5-en.txt:15174-15183); the Bybit auth over "GET/realtime" + expires is the same auth form as the /v5/trade order socket; Binance session.logon makes a session that needs no further signature; a listenKey is a bearer capability for reading his account stream.
- **The ceiling guard:** GR-1 of .cache/si-design/PLAN.md 4.5, as summarised in P4 AMENDMENT 8. Risk-reducing requests are refused only by the allow-list, core's share of the reduce-only rate budget (retryable) or the protection floor.

**3. ENDPOINT ALLOW-LIST.**
- The authoritative rows live in trader_safebox/data/allowlist/<venue>.json:
  - Binance: exactly 4.4 and 4.5, with marginType ISOLATED only, leverage 1..50, risk-increasing orders LIMIT with a price, MARKET only reduce-only, algo orders reduce-only or closePosition only, and STOP-type algos with workingType MARK_PRICE and priceProtect false;
  - Bybit and OKX: per MV17, MV18 and the mode setup of MV22 (toward one-way or net and isolated, only while flat), with mark triggers required on stop-loss rows;
  - Kraken: per .cache/kr-design. Every Kraken write is refused until pinned.
  - Signed reads: GET only under the listed prefixes; non-GET reads only as exact READ rows (today Kraken POST orders/status).
- This plan's WRITE_TABLE (E8) and the MV17 and MV18 tables stay as core's request BUILDERS. They are pinned as SUBSETS by tests/security/test_write_path_confinement.py.
- **Refused by name**, in addition to 4.4:
  - every /sapi write; every spot path or category;
  - every transfer, withdraw, convert, sub-account, asset, earn, lending or loan path;
  - Bybit /v5/user/* writes; OKX /api/v5/asset/*, /users/*, /finance/* and close-position;
  - Kraken POST /derivatives/api/v3/withdrawal;
  - batch, cancel-all, mass-cancel and cancel-all-after or countdownCancelAll;
  - priceMatch on entries;
  - positionSide other than BOTH.
- **Transport.** Core's transports keep write_targets = {} on every venue for good. Core sends no signed request and no non-GET request to an exchange host (static rule plus container check C-SB4).

**4. WITHDRAWAL LOCK, LIVE CONSENT, HALT, VENUE SWITCHES.**
- **Withdrawal lock.** sbox polls each key's permissions: Binance GET /sapi/v1/account/apiRestrictions; Bybit /v5/user/query-api; OKX account config; Kraken per kr-design. It polls every 900 s (every 30 s after boot and after a failed read), and before GO LIVE and any activation.
  - A withdrawal, transfer or non-futures write permission SEEN ON any key refuses every risk-increasing write on every venue; NTC.WITHDRAWAL_PERMISSION_DETECTED mirrors it, and reductions pass. The other venues resume on his one tap "the other exchanges are fine" on the safe-box page; the venue that read ON resumes only after a fresh OFF read and his START there.
  - An UNKNOWN state (no successful read for 1,800 s, or an auth refusal or unparsable answer) refuses risk-increasing writes on THAT venue only. It maps to that venue's NTC.EXCHANGE_DEGRADED and clears by itself on the next OFF read.
- **LIVE consent.** The GO LIVE press happens on the safe-box page (tcp/844): the package computed by sbox from its own reads (below), and one press.
  - sbox records the consent with consent_id and ceiling_set_sha256 (the hash of his ceilings and other class-H numbers at that moment), and the active safe-box release sha256 as his approved baseline (recorded, not displayed).
  - His Save on the safe-box page writes ceiling_set and rebinds consent.ceiling_set_sha256 to the new hash in the same sbox.db transaction. The consent stays on, the receipt names the old and new hashes, and per readme :170 there is no new GO LIVE press, whether the Save tightens or loosens.
  - Core mints the lva_ (AMENDMENT 3) from sbox's consent record. The lva_ binds consent_id instead of a limit-set hash frozen at GO LIVE.
  - LiveGate condition (2) is the lva_ plus GuardFacts.live_on. LiveGate condition (3) and P4 D-15(b) become: CeilingView.sha256 == GuardFacts.ceiling_set_sha256 == the consent record's current ceiling_set_sha256. tighter_or_equal is no longer checked against a GO LIVE-time set; core working limits (class W) and guard steps (G17) are excluded from it, because both are bounded by the ceilings.
  - Voiding rules: STOP LIVE, an account or key change, enableWithdrawals or a WITHDRAW event, a DB or audit failure, and the total-loss stop keep their meaning. "A loosening of his limits" now means only a CeilingView whose sha256 differs from the consent record's current hash (an unattested change). A Save he makes on the safe-box page never voids the lva_.
  - The core.sock verb live.go is removed.
- **The GO LIVE package** (E16): the exchange per venue; the masked account; the balance from sbox's reads; risk per trade, maximum exposure and leverage as his ceilings and the current guard steps; the daily loss ceiling and step; the withdrawal permission. Core's recon state is shown as a labelled core fact, and the press is accepted only while core reports recon MATCH. golive_package.py stays core's display copy, with a parity test against sbox's package. The press also requires the policy profile PRODUCTION.
- **STOP LIVE and Emergency Stop.** He can press them on the portal, through core.sock (including the C-15 path `ssh deploy@172.31.0.2 emergency stop`), or from the root shell. Each press does two things at once:
  - it calls live.stop or emergency.stop on core.sock: E16 and 7.7 apply (ENTRY_GATE_CANCEL on LIVE; protection and reduce-only management continue; core keeps running);
  - it calls halt in sbox. HALT is global: G3 refuses risk-increasing writes on every venue, and risk-reducing requests still pass.
  - STOP LIVE voids the lva_ (AMENDMENT 3). HALT and the void lva_ clear together, and only by his GO LIVE press on the safe-box page.
- **Per-venue STOP and Stop all** (readme :161, :174) call venue.stop {v or ALL}, which sets venue_switch STOPPED for that venue or every venue. They never set HALT and never void the lva_ (MV-M23). That venue's open positions stay protected and managed until they close. A STOPPED venue returns only by its START, or START ALL, on the safe-box page; no GO LIVE is needed (readme :161).
- **The other human-only trips of P4 AMENDMENT 4** (ENGINE_FAULT, an unresolved reconciliation, a liquidation, withdrawals enabled, a key or account change, the total-loss stop) are not HALT. They are guard facts (G2, G11) and core trips, cleared by his START or resume on the safe-box page (M4 human_resumes).
- **First connect.** The switch turns ON by itself after a successful first connect (MV22 :1707): sbox's key.activate sets venue_switch STARTED. No START press is needed after a first connect or after GO LIVE.

**5. TASKS TOUCHED.**
- **E0:**
  - contracts AR-SB-01 (trader_safebox imports no trader*), AR-SB-02 (no trader* module imports trader_safebox; the temporary grant TMP-SB-L6 is pinned until SI9) and AR-SB-03 (outside trader_safebox, no import of cryptography signing or AEAD primitives, smtplib or the vault);
  - test_exec_static gains "no module outside trader_safebox signs or builds a signature, APIKey, Authent or listenKey header";
  - test_no_withdraw_path also scans the union of the gate allow-list.
- **E1:**
  - venue_models.py gains GateEnvelope, built from the P4 AMENDMENT 8 ApprovedOrderIntent fields (origin, reference_symbol, authority_ref and kind, declared stop, worst_entry_price, target_leverage, margin_type, ceiling_set_sha256, guard_facts_sha256, facts_seq, mark_event_ms, bracket_sha256), plus GateOutcome and GateRefusal;
  - OWN_CLIENT_ID_RE appends the roles gps (guard protect stop), gfl (guard flatten) and gfd (guard funding); client_id() never mints them (classify-only roles);
  - append-only codes: EXCH.GATE_REFUSED, NTC.GATE_DOWN, NTC.SAFEBOX_KEY_MISSING, NTC.GUARD_BACKSTOP, NTC.RELAY_PATH.
- **E2:** plan_dispatch builds the envelope. Risk-increasing plans are LIMIT-priced at worst_entry_price or better. A protective plan never sends a stop looser than the declared stop, and every protective stop uses the VALID_STOP form of .cache/si-design/PLAN.md 4.5 (Binance STOP_MARKET, MARK_PRICE, priceProtect false; Bybit Market, MarkPrice, reduceOnly and closeOnTrigger; OKX slOrdPx -1, mark; Kraken stp, mark, no limit).
- **E3:**
  - recon_model.py gains the ownership class GUARD_BACKSTOP for the roles gps, gfl and gfd; ReadSet gains sbox_sent_cids;
  - D14 does not apply to a gps, gfl or gfd order whose cid is in sbox_sent_cids: a gps order is adopted as the position's protective stop in the protection join (RC-P07 still removes duplicates by id); a gfl or gfd order is adopted as a reduce-only close, and its fills explain D2; all report NTC.GUARD_BACKSTOP, with no DURABILITY_VIOLATION, no EXCHANGE_FAULT input, no HALTED and no N13 sweep;
  - a guard-role cid that sbox reports as NEVER_SENT or UNKNOWN, or that cannot be checked, stays under D14 (fail closed);
  - tests: a gps stop with no core journal row and sbox SENT is adopted with NTC.GUARD_BACKSTOP and no trip; a gfl fill with no core journal row explains the position change; a gps cid that sbox reports NEVER_SENT gives D14;
  - mutations: "gps treated as D14"; "gps exempted without sbox SENT".
- **E4:** dispatch rows gain gate_request_sha256, sign_ts and tx2_boot_id. sbox state never enters core.db.
- **E5:** the EmergencyJournal is unchanged. Emergency mode signs only through the gate. With the gate down it records NTC.GATE_DOWN and exits HALTED; exchange-side stops and the guard's backstops remain.
- **E6:** FakeBinance (and FakeBybit, FakeOKX, FakeKraken) also serve the safe box's loopback suites, including the rehearsal origins of SI28-F.
- **E7:**
  - the production write transport is NOT built in core. Core's write path ends at SignedVenueClient (trader/adapters/base/sbox_client.py) over sbox.sock;
  - signing.py, RequestSigner and HttpRequestSigner (AMENDMENT 4, MV5) leave core's runtime and live in trader_safebox;
  - the stale keep-alive measurement and the CONNECT = NOT_SENT and WRITE/READ = INDETERMINATE rules are implemented in the gate's own client (SI5), with the same tests;
  - the canary-key test applies to sbox.
- **E8:**
  - BinanceTradeFace and BinanceReconReads (and the MV17 and MV18 faces) build WriteRequests and call the gate; signed reads go through gate.read by read_id or path, never naming a WRITE row;
  - trade_transport_settings builds core settings with no write target;
  - license.py and LiveLockOpen stay in core: no write is even requested without them;
  - LG-6 is extended: with phase_gate rows 1..5 only, gate.write is never called.
- **E9:** the Binance user stream and the Bybit, OKX and Kraken private streams all come through stream.attach; core never obtains a listenKey; DELETE stays refused.
- **E10:** SimExchange gains the gate fault switches GATE_REFUSED(kind), GATE_DOWN, NOT_READY(CLOCK) and write.status UNKNOWN, and accepts a price script that drives the four fakes (SI28-F).
- **E11:** dispatch follows section 2. The RateGovernor stays in core, reads the rate headers the gate returns, and sits below the gate's caps (G13 order buckets with core's 50% share; G18's CORE lane at rate.ip_weight_fraction 0.5). A categorical GUARD refusal is never retried; a GUARD.RATE refusal of a PROTECT, CLOSE, REDUCE or emergency close is retried once as above; NOT_READY is retried. The kill-test crash points gain CP-SBX (sbox killed after the send and before the reply).
- **E12:**
  - placement is unchanged, with the VALID_STOP forms of E2;
  - PROTECT, TAKE_PROFIT, TRAIL, REDUCE and CLOSE pass the guard except G1, core's G13 share (retryable) and G14;
  - a move of protection uses gate.replace_stop; a plain cancel of cover passes only when, after it, VALID_STOP cover at or tighter than S*_pos still covers the whole quantity, or a whole-position reduce-only close signed by sbox is in flight, or the position is flat (the protection floor);
  - a looser stop, or a cancel that removes whole cover, is risk-increasing and needs the full Risk chain and authority;
  - settings writes carry a SETTING envelope, with ISOLATED only and modes only toward the required ones while flat;
  - the keys protect.working_type and protect.price_protect become frozen mirrors of the safe-box pin (MARK_PRICE and false); they are no longer HUMAN rows, and changing them is a safe-box change.
- **E13:**
  - start step S0 "vault state" becomes "safe-box state": READY, KEY_MISSING, HALT or LIVE_OFF, with UNRESTORED reported PER VENUE in VenueGuardFacts. The box is READY once the vault and clock are ready; UNRESTORED blocks only that venue's risk-increasing requests; signed reads and risk-reducing writes are never held by it;
  - OperatingFacts.withdrawal_permission_detected = the guard fact ON (not UNKNOWN) OR this plan's own poll ON (made through gate.read). When core's own poll fails, it maps to the existing self-clearing NETWORK_DOWN or EXCHANGE_DEGRADED (7.8);
  - NTC.GUARD_BLOCKED with reason PERMISSION_UNKNOWN(v) is an entry gate on v that clears by itself;
  - before deciding D14, Recon calls write.status for every gps, gfl or gfd cid that has no journal row and fills ReadSet.sbox_sent_cids;
  - sbox's view differences are reported in recon.report and are rollback trigger S1.
- **E14:**
  - the gate refuses MARKET risk-increasing orders, so exec.entry.market_as_capped_ioc is fixed true on LIVE and PAPER, so that paper measures what live does;
  - the maximum-slippage cap stays in core;
  - every TWAP slice and every IOC or FOK cap is priced at core's reference ± cap, inside the guard's one-sided band up to band_tol_bps. A G12 PRICE_BAND refusal is a race: NOT_SENT, never retried as the same dispatch; the next slice or a new intent reprices from a fresh reference. Resting GTD and GTX entries after DR-9-V (MV29) are not price-banded by the guard;
  - the AMENDMENT 1 WebSocket-API secondary order path is NOT built in core; it is a later safe-box candidate that needs his approval;
  - connection failover is sbox's spare connection (P10 K7 and OP13 move into the gate).
- **E15 and E18:** unchanged and keyless. PaperVenue never reaches sbox; PAPER uses PaperGuardFacts (P4 AMENDMENT 8 R10).
- **E16:**
  - LiveGate condition (2) also needs GuardFacts.live_on; condition (3) per section 4;
  - the GO LIVE page of the portal becomes a link to the safe-box page; golive_package.py is core's display copy with a parity test against sbox's package;
  - STOP LIVE goes to sbox and to core from any peer (section 4);
  - with sbox down, emergency mode reports, relies on the exchange-side stops and on RouterOS and the supervisor restarting sbox.
- **E17:**
  - limits.set for the keys of P4 AMENDMENT 8 M1 is refused on core.sock with "edit on the safe-box page";
  - risk.resume for HUMAN-only trips leaves core.sock;
  - MV22 verbs after SI9: venue.trading.set {on} and venue.trading.set_all {on}, venue.account.confirm_change, venue.disconnect and every venue.key.* verb are removed from core.sock and from the admin_wire schemas, and their behaviour is served by sbweb. venue.trading.set {off} and venue.trading.set_all {off} stay on core.sock (peers 0, 1002 and 1003, one click): they set core's local OFF at once and send venue.stop {v or ALL} to sbox. venue.close_all, venue.status, venue.recheck and venue.drill.retry stay unchanged. Core keeps no writable ON state: MV E1 and entries_allowed read "switch ON" as GuardFacts.venue_switch == STARTED with no local OFF newer than that record;
  - SMTP sending moves to sbox (mail.send), and P17 notify/smtp.py is retargeted to trader_safebox/mail;
  - the peer matrix adds sbox.sock;
  - new read verb safebox.status;
  - "no plaintext-credential verb" (AMENDMENT 4) stays.
- **E19:**
  - kill tests add sbox: kill -9 before gate.write, during it, and after the send but before the reply;
  - the kill point CP-PWR "host power cut within 1 s after the send": the dispatch ends FILLED by venue query, with no NOT_SENT and no second attempt;
  - live_writes_enabled is measured at the gate's egress spy;
  - new exit key categorical_gate_refusals = 0 in every campaign;
  - container checks C-SB1..C-SB10 (C-SB3 without its seccomp clause until P17 FN18).
- **H1** adds the duplicate-order adversary through gate.write: spare-connection reuse, refused-then-resent, a GUARD.RATE retry racing the original.
- **H2** adds CP-SBX, CP-PWR and write.status UNKNOWN across a boot-id change.
- **H3** adds the gate adversary: envelope mismatch, parameter smuggling, a write smuggled as a read, unicode and encoding tricks, oversize frames, peer spoofing (vps root as uid 1012), mail.send imitating a safe-box e-mail, timing.
- **H4** adds sbox view differences and the GUARD_BACKSTOP adoption of gps, gfl and gfd orders.
- **H5** adds the gate mutations. **V** adds: "no signer, no vault and no listenKey in any core module; core sends no signed or non-GET request to an exchange host".
- **AMENDMENT 4 items moved into the safe box:** the MV9 and MV10 signers, the MV22 sealed intake and key generation, and the venue key permission check. vau_ minting stays in core but requires sbox's VENUE_ACCOUNT baseline and is triggered by sbox's key.activate.

**6. KEYS** (section 13; class H, AI NEVER, HUMAN rows only, "proposed default, to be calibrated by evidence"):
- exec.gate.write_timeout_ms 6000;
- exec.gate.read_timeout_ms 6000;
- exec.entry.market_as_capped_ioc is fixed true and no longer adjustable;
- protect.working_type and protect.price_protect become frozen mirrors of the safe-box pin (E12);
- exec.write.spare_per_host and exec.write.spare_max_age_s retire from core (P10 AMENDMENT 3); the gate's constants replace them.
- guard.* values are NOT core configuration; they live in the safe box.

**7. LATENCY.**
- Laptop (2026-10-16, two independent measurements): Ed25519 sign about 30 us p50; RSA-2048 about 0.5 ms; HMAC about 2 us; a guard-like check 12-30 us.
- On the router the gate adds at most 3 ms p99 and 6 ms p99.9 per Ed25519 or HMAC write including the socket hop (signing and checks × 5-6.3; the asyncio Unix-socket hop at 9-15×). Bybit's RSA costs about 3-5 ms wherever it is signed. Both are measured in SI5 and SI10, and P10 OP13 gains a two-process perf mode.
- The brain AMENDMENT 4 target "below 1 ms at p99" applies to core-side local work (lookup, trigger, RiskGate). The gate is part of the P10 K6 (b) router budget of 25 ms frame-to-bytes.

**8. MUST NOT.**
- Never add a verb that returns secret material, a signature, signed bytes or a listenKey.
- Never let core build signed URLs, queries or bodies.
- Never import trader* in trader_safebox.
- Never build a WebSocket order path in core.
- Never add a safe-box dependency without his approval.

**9. UNCHANGED.**
- AMENDMENTS 1-4, except where sections 4 and 5 above move GO LIVE, limits.set, the key verbs, SMTP and the WebSocket API path.
- Idempotency, protection first, the exchange as the source of truth, and no dead-man switch.

