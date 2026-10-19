# Independent read review: Binance observability design only

Reviewed design SHA256
`e99f400ff0a43a570ef9275b86ed7588c47055aba98851fd4ce3effb097ff72d`.
No source/test edit, router call, performance test, deployment or acceptance
claim from this review. No blocker to the stated bounded design scope.

The design retains plaintext callback scope, one stable process observation
object, fixed13 symbol counters, fixed histograms and one slowest record per
category. It preserves first-window initialization prefix and reconnect work,
marks observer faults incomplete and distinguishes semantic top offers from
transport frames/written rows. These scope limits are appropriate.

Concrete implementation obligation sent to the owner: shield BOTH the initial
clock read before delegation and the final clock/stat update. A start-clock
exception must not bypass the original callback/flush; a finally-metrics error
must not replace its returned value or escaped ValueError/CancelledError object.
Delegate exactly once with the original data object and original flush timestamp;
preserve cancellation and the existing OSError throttle/cadence. Test these
fault branches, not only successful timing updates.

Additional interpretation limit sent to the owner: callback and flusher timing
does not profile `_decode`, Feed.handle, Sink.top buffering/serialization, or
diagnostic JSON encoding/write cost. Both categories being short cannot exclude
semantic ready-queue processing or serialization as contributors. TLS aggregation
before data_received is also excluded. Within-window correlation is not a causal
per-timer attribution.

The owner acknowledged both points and will include them in the shadow candidate
and tests. Stable counters/reset must keep object references valid across windows
and reconnects. Events crossing a nominal ten-second deadline must have an
explicit assignment convention and retain their complete cost; no startup or
slow sample may disappear during reset. Faulted/missing rows cannot establish
continuous live coverage.

Unknown live overhead remains material near the observed13k/s saturated windows.
Paired AB/BA parser models and a paced run with observed Sink/flusher enabled are
needed before rollout. Ordinary-Sink replay would exclude the new instrumentation
overhead. Existing violations,20ms/.7core thresholds and the24h/60day evidence
requirements remain unchanged. This design supplies observation, not a claimed
performance fix or Binance shard decision.
