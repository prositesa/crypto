# Independent native short-selftest review

2026-10-19. Read-only review of `native-selftest/attempt2/result.json`, frozen split harness `dd7c89c9535dfe9a5497c9887379f1328e5988bb0984584608fc0d6fb7823357`, production `99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a`, and the proposed selftest-duration change. No router commands or source edits were performed for this review.

## Retained result

The native0.12s attempt is RED and remains so. Both children exited0 and processed exactly the required genuine routed frames:204 majors plus516 other,720 aggregate. Received/decoded/handled/production counts and global-index hashes agree; complete2+11 symbol output and sole index ownership are present; no semantic/task/decode/handler/control/gap error. Majors CPU0.08s/0.12=0.666667core, other CPU0.11s/0.12=0.916667core. Majors had6 independent lag samples, p99=max=58.026921ms; other had4, p99=max=72.9412ms. Both real production `lag_rows` arrays were empty because their reporting interval is10s. Every reported sample, including the terminal sample, remains evidence.

`percentile` is nearest-rank. With four or six samples, ceil(0.99*n)=n, so the0.12s p99 check is effectively a maximum-sample check. This is not a representative instance of RC-KR4's ten-second loop-p99 statistic. CPU includes task launch, cold executor/file initialization, close and executor shutdown, divided by0.12s, with `/proc` CPU accounting quantization. Those are real included costs and must not be discarded. The controlled native cold-executor observation of about5.7ms is insufficient to explain58-73ms delay; it disproves the claim that executor initialization alone is the cause. No sole cause is established here.

## Decision and invariant requirements

Support changing the `--selftest` workload to exactly10s and60,000 aggregate original frames, using the existing routing/pacing/pipeline. This makes the smoke observation cover the production metric's ten-second interval and a complete genuine clip cycle. It is a newly defined selftest workload, not a retroactive pass of either failed0.12s attempt. A ten-second selftest remains insufficient for native120s acceptance or first24h live acceptance.

Required invariants:

- Keep cold initialization after the measured epoch, first snapshots, all frame processing, every lag sample/window and terminal sample, measured CPU and maxima. No prewarming or startup/snapshot/sample exclusions.
- Keep p99<=20ms, CPU<=0.7core per worker, exact counts/index-routing/semantic/drop/worker/index checks, and the existing common deadline+50ms tolerance. No optional/no-op after-check.
- Keep full120s behavior and its native-arm64 and >=11 real-production-lag-row requirements unchanged.
- Strengthen the10s selftest to require at least one actual production lag row per worker, not only the independent sampler. A missing row fails; do not extend the fixed measured interval merely to obtain it.
- Label output explicitly as a10s simultaneous selftest, with native120s and24h live acceptance still incomplete.

Focused verification should bind the final bytes and prove that `--selftest` selects10s/60,000, the10s assessment rejects missing production lag, and the existing120s controls still reject CPU0.700001, p9920.0001, omitted terminal sampling, late completion, insufficient production lag, semantic/routing loss, and nonzero child exit. Preserve exact old/new source hashes, old failed receipts and the new native after-check receipt. There is no reason to rerun unchanged broad catalogues for a selftest-duration-only change.

## Final candidate closure

Independently read and hashed final script `9bce66434ac39a5b0f9ee99a74bcded78fa210f676f8aa5bc854044f831b7d50` and focused tests `9e0695d895f520c0a4f2fc7704ba6d2d1c83250540d0b896191e192af1c36c3c`. `SELFTEST_SECONDS=10`, the explicit CLI label, and the new missing-production-lag guard implement the reviewed proposal. Existing120s native>=11 production lag rows, CPU/p99 thresholds, routing/semantic/storage/terminal/deadline controls are retained. No prewarm, task-order change, or sample exclusion was introduced.

Reviewed `split-replay-work/docker-local-checks-10s.json`, `docker-tests-10s.txt`, and full `docker-smoke-10s.txt` result. The pinned offline Linux image used read-only recorder/resume mounts, tmpfs scratch and the explicitly labeled existing websocket API stub.13 focused tests passed in3.109s. Actual two spawned workers completed the same ten-second epoch/deadline and exactly60,000/60,000 original routed frames:31,113 majors and28,887 other. Both children exited0; both received/decoded/handled/production counts and index digests match. Book partition2+11 and sole index owner are exact; no semantic/task/control/drop/ownership/gap failures. Each wrote one actual production lag row and included the terminal independent sample. CPU0.141/0.143core; maximum of independent-window and production p99 was1.518/1.498ms. The >=120s/native claim remains explicitly false for this smoke.

Cleared for harness-only synchronized deployment with native ten-second after-check, followed by the unchanged current99 source's full native simultaneous Kraken120s proof. This clearance is source/behavior review; the target after-check and120s result must still pass. Prior0.12s RED receipts, all cold costs and all live Binance exceptions remain retained. Later controlled native `strptime` first-use evidence (reported about38.975mswall versus0.0587mswarm) supports a first-use cost mechanism but does not establish the sole cause of every native/live delay and authorizes no warming or sample omission.

## Native ten-second after-check readback

Independently read `native-selftest/selftest-10s-pass/result.json`:60,000/60,000,31,113+28,887; both child exits0; no problems. CPU0.250/0.251core, p991.631/1.784ms, one real production lag row each, terminal samples present. Critically, independent sampler maxima58.146907/73.585648ms and production maxima58.028/73.475ms remain in the receipt. The new metric did not remove the cold spikes; the complete ten-second percentile is within threshold. This native selftest is PASS at its stated ten-second scope. It is not a120s acceptance result or a waiver of earlier live exceptions.
