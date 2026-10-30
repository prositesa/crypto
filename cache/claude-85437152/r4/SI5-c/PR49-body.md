SafeBox task SI5 (.cache/si-design/PLAN.md SI5, 4.4, 4.5 G13/G14 (6)/G18 and the fail-closed table, 4.18, 6.D Clock; E7/SI5 ABI v1 in p5-design PLAN 2376-2422). Slices SI5-a (gate server, journal, clock, weight, ledger, selftest, sbx), SI5-b (venue IO half) and SI5-c (the rest of SI5, below).

Based on codex/p5-e2-order-state (PR #20: FakeBinance and the Core keyless gate.write client). The diff shrinks once PR #20 merges.

## SI5-c built

- **sbox.sock verbs** (`gate/verbs.py`, served with gate.write and stream.attach by `relay.serve_sbox`):
  - `write.status {client_id, tx2_boot_id}`: from the journal's PLACEMENT rows only, so a later CANCEL or AMEND row never hides the placement's answer; NEVER_SENT only on the same boot id.
  - `gate.read`: sbox builds the GET itself (exact READ rows keep their method); a WRITE row id is REFUSED GUARD.ALLOWLIST with zero bytes, recorded SUSPECT and GUARD_DISAGREE (URGENT); costed and capped by G18's CORE lane; at most 4 in flight per peer.
  - `gate.replace_stop`: a `MoveGuard` decides the whole move once (G14 (6)); the SI5 stub refuses every move it cannot prove (GUARD.LIVE_OFF, zero bytes) until SI6. With a proven move: the new stop first, the old stop cancelled only after the placement is acknowledged (Kraken: sendStatus placed, else REPLACE_UNVERIFIED and nothing cancelled); both steps on the BACKSTOP lane, one lock per (venue, symbol).
  - `halt`, `venue.stop` (portal, deploy, root; core only forwarding his live.stop/emergency.stop or core.sock venue.stop), `status` (word, HALT, release_suspect).
  - `tls.portal_leaf` (`gate/portal.py`): root only by the matrix; P-256 CSR proof of possession; sbox builds CN=trader-portal, SAN IP:172.31.0.2, CA:FALSE critical, digitalSignature critical, serverAuth, notBefore now-5 min, 365 days; 1 per 24 h; ledger receipt; PORTAL_LEAF_DUE (URGENT) at notAfter-21 days.
- **HALT, venue switch, SBOX_UNSTABLE** (`gate/stops.py`): state restored from the ledger at start; `LatchGuard` refuses risk increases with GUARD.HALT / VENUE_STOPPED / LATCHED (the SBOX_UNSTABLE hour, all venues); risk-reducing requests are never refused by them; categorical guard codes keep their own code.
- **web.sock** (`gate/web.py`): sbweb 1012 with pid != 0 only, outside the sbox.sock quotas; the device cookie (sha256 in sbox.db.device) is checked before every verb, SECURITY_EVENT on a mismatch; view (venue section; others answer available=false until SI7/SI8), halt, venue.stop, si.freeze, release.rollback_parent (trigger R3 published in status).
- **attest.sock and sbgk.sock** (`gate/rootsock.py`): closed handler tables keyed to the matrix rows (handlers are SI6A's and the gatekeeper's).
- **PA-2** (`gate/peerauth.py`, admission, listener): the image switch `PEER_AUTH={uid,key}` (uid today); 32-byte nonce, signed hello over nonce || socket path || peer id, bounded handshake threads; offers read and pins written with SF-1 (`fsio`); a changed key is never pinned (PEER_KEY_CHANGED + SI_FREEZE); the entrypoint's 0600 keys and 0644 offer; the signed PEER_PINS export and sictl's check (bad signature or lower seq refused).
- **Incremental decoder** (`gate/decoder.py`): raw_decode one element at a time, GIL yield every 0.3 ms, gc.collect before and gc.freeze/disable during a reload, only kept fields, documents refused whole on a defect.
- **Venue IO in sbx** (`gate/venueio.py`, `gate/timeprobe.py`, `websock.private_streams`): with a key source sbx composes the TLS connector, spares, pools, dispatcher, signed reader, the keyless time probe and the private sessions; sbx serves sbox.sock verbs, root.sock, web.sock and attest.sock.
- **Bench**: `python -I -m trader_safebox.gate.bench` (socket hop, gate order, journal, a WAL commit per write, HMAC and Ed25519 signing, with 1 Hz markPrice and both reloads in the window).
- **M09 decided**: the per-host cap (3) applies to PROTECT too (PLAN.md:546-547: PROTECT reserves 2 of 12 threads and first place in the queue, not a 4th connection to a host). Killing test added; no product change. Evidence `.cache/claude-85437152/r4/SI5-c/M09-decision.json`.

## Tests added (SI5-c)

Verbs on served leases; web.sock device check; portal leaf; PA-2 pins/handshake/PEER_PINS; decoder; the peer matrix of all five sockets on real kernel uids (fixture gains sbweb 1012 and attestd 1120); the 2,000-connection flood with HALT from the portal and web.sock and a backstop write; kill -9 at each gate.write step then write.status; the static host-literal test; 1,000 terminal DELETEs (fapi/dapi) against FakeBinance with a 5 ms round trip; the Kraken 1015 hold; the gate.read weight-40/200 loop; M09; the perf assertion.

## Checks

Linux gate image, pytest legs on `tests/safebox/gate`, `tests/safebox/frozen/test_boundary.py`, `tests/architecture/{test_tripwires,test_import_contracts_sb,test_venue_static}.py` (logs `.cache/claude-85437152/r4/SI5-c/`):

- Leg A, full set (A2, after the first fixes): 739 passed, 3 failed + 1 error, all fixed afterwards and re-run on the changed-input files only (A3-A5).
- Leg A5 (system, web/pins/leaf, sbx, boundary, tripwires): 236 passed, 1 failed: the perf assertion (p99 1.890 ms OK, **p999 9.498 ms > 6 ms**).
- Leg B, full set (B1, final source): **739 passed, 3 failed**: the perf assertion (p99 2.272 ms OK, **p999 7.127 ms > 6 ms**) and two SI5-b websock tests (WsFake `subscribed` not set within 10 s).
- Leg B, `test_websock.py` alone (B2): 43 passed, 1 failed (a third websock test, same symptom). The failing websock test differs on every run (A1 OKX login, B1 Bybit and keepalive-hold, B2 keepalive-refused; A2 all passed): a pre-existing SI5-b flake under load, not fixed here.
- The perf bench as its own process in the same image (`python -I -m trader_safebox.gate.bench`): p99 1.55-2.30 ms, p999 3.68-5.11 ms on four runs. Under the legs the laptop's Docker was contended (another gate container at 100% CPU), and p999 went over. **The perf assertion is RED under contention; not relabelled.** A quiet-machine run (or SI10 on the router) is needed.
- M09 mutant (`if True:` for the PROTECT per-host cap) run against its new test in leg A: killed (4 started where 3 may).
- Windows: ruff format, ruff check and mypy --strict clean on `src/trader_safebox` and `tests/safebox/gate`; MANIFEST rows and scope grants updated in the same commits.

## Left (not claimed)

- The U8 zero-gap bridge and cancel-first branch of gate.replace_stop, and the real MoveGuard (SI6 with the guard view).
- Multiplexed request ids (16 gate.write in flight on one connection); today each connection serves its frames in order and core uses up to 6 connections.
- Most web.sock sections and verbs (SI7/SI8), the gk.sock hand-off of si.freeze (gatekeeper), trust-repin on root.sock, the sbgk process itself.
- G13 costing of Kraken reads; the Binance time probe is costed at the allow-list's default read weight (no DOC row for /fapi/v1/time yet).
- The router figure of the perf target (SI10) and the container-level peer matrix (SI9).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
