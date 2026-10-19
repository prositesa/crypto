# RC-KR2 router continuation review, 2026-10-19

Read-only review by delegated Codex reviewer in the SAME win-naji/main router claim.
No source, manifest, router file, process, branch or memory changes were made.
Root ran synchronization and claimed the task; this reviewer did not sync/commit/deploy.

## Result

READY / ALREADY RUNNING HEALTHILY. No new RC-KR2 code blocker was found.
Root's fresh router copy comparison reports all four installed payloads match the accepted
proposal. Independent read-only SSH health at 2026-10-19T12:22:30Z confirms the current
fetch and loop started AFTER those installed payloads. Do not restart or redeploy this
matching healthy group merely to reproduce prior deployment work.

## Accepted evidence reused

The current three scripts exactly match RC-KR2/rev and deploy-proposal.json. All eight
current test .py files also exactly match RC-KR2/rev/tests. results-rev.json has 82 entries,
all status=killed. Existing HANDOFF reports the accepted 153-test run and 13 restart tests.
No unchanged accepted test suite was rerun by this reviewer.

| Payload | SHA256 |
| --- | --- |
| venues.py | cb4dd7297ebaee15c5c2765fb2a86e68ee7a339a23b215262c225fd75d83527e |
| start-venues.sh | 685b46ca56df8166c77b7b4e7aa51bb86b8e14ab9219072994e1caa88e9cd7ac |
| restart-venues.sh | 34b8861e13d8b3a64563f6cb281fb19657a402e416d55ad8c9d6b2201c6f869f |
| venues.enabled | 9b7a7bd863194d84a583abb2ceebe5aea9835516e49296dc515b1bf3618f191c |

## Code / plan checks

- Kraken transport uses public GETs at futures.kraken.com; API_HEADERS contains only
  User-Agent, Accept and Accept-Encoding. There is no credential intake, signed call or
  order request in this archive. enabled is okx,bybit,kraken.
- Default Kraken pacing is 1 request/s with one worker. A refusal persists the 1/s cap;
  the first pauses 600s, the second consecutive refusal stops that venue until next run.
  Funding is first per stage and cached per symbol. Daily sync has a 20h budget.
- Reserve thresholds and daily ERROR projection are present. No age-based deletion
  was introduced; verified monthly sealing replaces already represented daily files.
- Restart helper finds exact lock-file fd holders, validates their program, SIGTERMs
  them, waits for free locks, starts required missing-venue fetches plus the loop, and
  verifies loop pid/fd without racing its flock. A failed start restores recent group
  .sync-prev files and reports failure. It never uses pgrep/pkill or SIGKILL.
- Known proposal/PLAN wording differences remain explicitly described by the existing
  proposal: restart only on the LAST group entry (partial earlier-entry updates otherwise
  do not restart), and no Kraken fetch line required after kraken.complete exists. These
  do not block an already matching healthy runtime. Future changed groups need a deliberate
  group restart after all payloads are installed, not an assumption about partial deploys.
- A failed rollback's final start is not itself fully health-verified by the helper;
  any restart failure remains an alarm requiring the lead's runtime checks. No restart
  was needed or attempted in this continuation.

## Independent read-only runtime health

Full structured receipt: venues-runtime-health.json in this directory.

- Current venues.py mtime: 2026-10-18T02:36:25.954815Z.
- PID6178 fetch bybit kraken started 2026-10-18T02:36:27.03Z.
- PID6180 loop started 2026-10-18T02:36:27.08Z.
- Kraken completed funding ledger exists (last record 2026-10-18T02:45:09Z).
- Kraken klines completed ledger appended at 2026-10-19T12:22:20Z, ten seconds before
  inspection: PF_YFIUSD January2023, 44,640 rows. Thus the initial download is progressing.
- Universe: 515 PF_ perpetuals, 207 live, 308 delisted; 449 crypto, top40.
- Entire current public venues.log is 666,561 bytes and was read (below 3MB cap):
  zero ERROR lines, zero traceback, no Kraken refusal/warning found in the selected rows.
- venues.out being empty is normal here: the application logs to venues.log and stdout
  is buffered while the long fetch runs. An empty out file alone is not a failed runtime.
- The initial bulk fetch is INCOMPLETE and kraken.complete absent; do not claim all
  history downloaded or daily sync completed merely from healthy ongoing progress.

Root separately reported the deployed venues selftest14/14, keycheck22/22 and ext4/NVMe
755GB free; this reviewer did not duplicate those accepted runtime checks.

## Exact low-impact verification commands

Run from the canonical laptop checkout when required (all commands below are read-only
on the router; deploy --dry-run does not install files):

```powershell
C:/Python314/python.exe -I scripts/sync_state.py deploy --dry-run
ssh -T -i C:/Users/NSDAA/.ssh/trader_vps_ed25519 -o BatchMode=yes trader@172.31.0.2 /data/recorder/venv/bin/python -I /data/archive/venues.py --selftest
ssh -T -i C:/Users/NSDAA/.ssh/trader_vps_ed25519 -o BatchMode=yes trader@172.31.0.2 sh -n /data/archive/start-venues.sh
ssh -T -i C:/Users/NSDAA/.ssh/trader_vps_ed25519 -o BatchMode=yes trader@172.31.0.2 sh -n /data/archive/restart-venues.sh
ssh -T -i C:/Users/NSDAA/.ssh/trader_vps_ed25519 -o BatchMode=yes trader@172.31.0.2 stat /data/archive/manifests/kraken-klines_1m.done.jsonl /data/archive/manifests/kraken-funding_1h.done.jsonl
```

If a genuinely changed RC-KR2 payload is proposed later, its mandatory laptop test leg
is `C:/Python314/python.exe -I ../sync-router/docker_unittest.py` with cwd
`C:/Users/NSDAA/CRYPTO/.cache/venues`; deploy itself runs this before installing changed
files. Do not rerun it to manufacture a new receipt for unchanged accepted files.

Sandbox SSH initially failed with Permission denied. The same read-only inspection
succeeded using the tool's reviewed unsandboxed execution. No router mutation occurred.
