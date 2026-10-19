# Fresh genuine public WS replay inputs, 2026-10-19

Captured through trader-vps, with no API key, account access, router file writes, locks or
process restart. The capture script was sent to `python -I -B -u -` over SSH stdin;
its stdout was written directly into this local project folder. `-B` disabled import
cache writes. Only the installed xv_tops.py was read/imported; its main was not invoked.

The deployed source SHA256 was verified before collection:
`46b6253f9fb9d96ce8c0cb5a1af0280675322e27ec53c104973e24ba2f3a3859`.
Its FEEDS and subscribe_messages methods supplied the exact current NAME_TABLE13 symbol
subscriptions. websockets17.2, compression=None, Sec-WebSocket-Extensions absent on all4
connections. The four public connections ran concurrently; each read for10 seconds after
its own handshake. Overall UTC interval:12:28:29.741867–12:28:46.246849.

| Venue | Raw WS frames | Data symbols | Approx frames/s |
| --- | ---: | ---: | ---: |
| Binance | 13,781 | 13 | 1,378.0 |
| Bybit | 1,144 | 13 | 114.4 |
| OKX | 1,515 | 13 | 151.5 |
| Kraken | 15,528 | 13 | 1,552.7 |

All four data-symbol sets exactly equal their NAME_TABLE13 requested symbols. No socket
errors were recorded. Kraken contains exactly one original initial book_snapshot per
product and later deltas for every product,15,502 book/snapshot frames with integer seq
fields in all cases, and zero per-product sequence gaps. Public acknowledgements,
heartbeat/info/ticker frames remain present. No sequence, exchange time, snapshot, field
or frame was fabricated, renumbered or repaired.

Files `{binance,bybit,okx,kraken}.jsonl` hold one object per original received text frame:
`{source_index,rt_ns,mono_ns,raw}`. raw is the original string; the other fields are capture
envelope metadata. source_index begins0 and is contiguous per venue. rt_ns/mono_ns were
sampled immediately after recv. All original frame strings are retained unchanged.
The combined `capture-stream.jsonl` includes the same rows with venue/kind plus a metadata
header. The per-venue files are convenient splits, not modified exchange data.

`capture-receipt.json` records times, exact URLs and subscription strings, options,
source/capture-script/file SHA256s, counts and coverage. `capture-validation.json`
records the independently checked coverage equality, Kraken integer seq fields, per-product
snapshot/delta counts, source-index continuity and monotonic capture clock.

These are quiet-market source frames for an offline stress replay at the plan's injected
rates. This capture itself did not measure6,000/3,000msg/s performance,120s acceptance,
24h production lag, or the required first-day10-minute nonzero traffic lines.

Reproduce only when new evidence is required:

```powershell
C:/Python314/python.exe -I .cache/kr-design/harden-scripts/router-resume-20261019/capture/run_capture.py
```

The reproducibility helper currently targets these filenames. Preserve this accepted
capture before a later run; do not overwrite evidence with a replacement without keeping
the original bytes and updating the replay bundle hashes deliberately.
