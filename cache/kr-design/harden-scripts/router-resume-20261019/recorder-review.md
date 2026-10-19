# Recorder source review — 2026-10-19

Read-only review for the existing shared router continuation. **Ready for the approved unchanged four-file deployment**, subject to the deploy's required Linux test leg and router self-checks. Performance and first-day acceptance remain INCOMPLETE; readiness to deploy is not RC-KR4 acceptance.

## Identity and saved evidence

All four source SHA256 hashes match both `harden-scripts/deploy-proposal.json` and the accepted `RC-KR4/rev/` copies. `tape_recorder.py` also matches `RC-KR3/rev/`.

| File | SHA256 |
|---|---|
| restart-recorder.sh | aae4b17e43ebafed2e0c33ec00daf95f76c690fe80b817f6b1212a93f3518176 |
| start-recorder.sh | 50aae88d641e0d3e44ed26f94de07c1bbcc455f70b4b2a65d0eba15660071aad |
| tape_recorder.py | adc6e05314d3438db1e571e75fa71ae3ec87edfdca39ef09b07961525dc2ceca |
| xv_tops.py | 46b6253f9fb9d96ce8c0cb5a1af0280675322e27ec53c104973e24ba2f3a3859 |

Saved mutation results, reused without another mutation run: RC-KR3 `results-rev.json` has 111 KILLED, one retired (delisting unsubscribe is now required), one argued equivalent (N41: next_slot removes past instants). RC-KR4 has 104 KILLED and one retired (age pruning removed). Earlier `results-rerun.json` survivors are superseded by the explained final result, not silently ignored.

## Continuity and restart

The freshly copied router originals under `before/files/data/recorder/` are, per root's byte comparison, identical to the previous `router-copy/` evidence. The new recorder retains Binance liquidation URLs, max_size=2**22, old data folders and `{rt,m}`/`{rt,rows}` JSONL/gap shapes. Its Kraken and funding folders are additive. The interim reserve check lives in DayFiles and MetricFile; no age deletion was reintroduced. Existing historical files are appended, torn tails handled as before, finished days gzipped. New folders use worker gzip; shutdown joins those workers before the process releases its flock.

`start-recorder.sh` checks actual flocks rather than pgrep and starts one xv process per venue. `restart-recorder.sh` first verifies every holder and expected command, tolerates an old empty pid line by looking through /proc, and stops nothing if any holder is unexpected. It sends SIGTERM, waits at most 15 s for all locks, then requires recorder started plus four xv started lines. It does not kill -9 or remove tape data. A failed start stops its new processes, restores group `.sync-prev` files written within 1800 s, attempts the previous start, and exits nonzero for operator attention. Missing xv in the *old* deployment means first-deploy fallback cannot restore an old xv file, but the previous start script does not invoke xv; the old recorder still restarts. Do not call that path a successful new deployment.

The proposal intentionally attaches restart only to the LAST group entry. This differs from PLAN LA-KR6/7's every-nonhelper text: the literal plan would invoke a helper that requires xv before xv has first been installed. Keep that deviation explicit. A later update only to an earlier entry needs an explicit helper invocation through the approved deployment path or a reviewed group restart mechanism.

## Dependencies and required execution

Both Python files need the stdlib plus pinned websockets 17.2. Their offline `--selftest` checks the pin and uses temporary output with network calls replaced, no live locks and no /data writes. Shell entries use `sh -n`. Root confirmed router Python 3.14.8 and websockets 17.2 are present.

The deploy wrapper runs all recorder unittest files on pinned Linux/Python3.14 without network, but unsets START_SCRIPT_TEST. The real shell behavior tests therefore must also run once in isolated Docker with `/data` tmpfs and START_SCRIPT_TEST=1; never run them against router /data:

```powershell
docker run --rm --network none --pull=never --tmpfs /tmp --tmpfs /data -e START_SCRIPT_TEST=1 -v C:/Users/NSDAA/CRYPTO/.cache/recorder:/src:ro python:3.14-slim-trixie@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170 sh -c 'cp -r /src /tmp/w && cd /tmp/w && python -I -B -m unittest discover -s tests -t .'
C:/Python314/python.exe -I scripts/sync_state.py deploy
C:/Python314/python.exe -I scripts/sync_state.py deploy --dry-run
```

No tests were rerun by this reviewer; root owns required deployment validation. No router commands or source mutations were performed by this review.

## Remaining acceptance

PLAN LA-KR7 requires the standalone replay harness and frame artifact (or production replay mode), 120 s at 6000 Kraken and 3000 per other venue on actual arm64, loop_p99 <=20 ms and CPU <=0.7 core. The proposal explicitly says those artifacts were not built. This is an implementation debt, now being addressed separately without changing the reviewed sources. QEMU/laptop performance does not settle it. The first 24 h live lag rows and all four venues' first-day nonzero top counts remain required; the 60-day evidence clock must not be declared started until required acceptance is satisfied. Kraken private side stays NOT_CONNECTED.
