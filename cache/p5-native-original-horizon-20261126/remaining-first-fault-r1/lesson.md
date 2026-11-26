### P5-PRESERVE-FIRST-FAULT-AND-COMPOUND-REFUSAL-FACTS-20261126

Actual ce056 native2 RED2/139.4s/archive37da23b0: public cover/flat debt did not expose
the original Guard._run exception swallowed by Guard.run_due; the canary deadline
message named no failed operand. Faulthandler stacks are samples, not CPU/latency
causes. Reuse the existing observer's fault-safe failed_call before bare-reraising
the original Guard error, and classify the deadline using only last original loop
LinkFacts/already-read verdict DATA. Preserve short-circuit UNKNOWN, same Clock and
predicate/read counts, exact awaits, caps and original errors; add no timers or
freshness waiver. Static-only GREEN does not identify the missing runtime cause.
Root owns one composed original-case batch; repair only its actual first fault.
