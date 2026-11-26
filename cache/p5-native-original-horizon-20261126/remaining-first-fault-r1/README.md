# One bounded missing-fault classification packet

This is diagnostic preparation, not a product repair or native acceptance.
Actual ce056 native2 remains RED2/139.4s, archive
`37da23b0eada2295892e0335843ad9f3c41effc5f92d7935dbc068332b9a34a9`.
Its original case1/2 and index are retained and hash-bound in `manifest.json`.

## Two explicit file bases — apply separate patches

`root.patch` targets current Root receiver fixture, base7fd05f6, before SHA
`69c470d38297ad851f0082aa49fb9c658517b3f1c18f2574d1fb9ab17fb2efe2`.
`observer.patch` targets the existing W fill-protection observer, base
`be74971dc894951696837b3a930b110237924415`, before SHA
`c99b638bd96156a49728831fa657dcf54fe4b84fb7a0790256c27616b87290d2`.

Root must ordinary-merge current product/fixture fixes into W, then contextually
apply ONLY the small observer guard catch. Do not overlay the old whole observer
module onto Root: its baseline predates the current recording-deadline control.
The composite `candidate.patch` is for review/inverse proof, not direct adoption
against one common repository base. Existing complete prepare/persist/response
intervals remain untouched. Root owns the ONE composed original-case batch.

## Exact missing facts

Case1 contains only the public cover/flat debt plus faulthandler stacks; no actual
`protection_cause` rows are emitted. Guard.run_due catches an original `_run`
exception and replaces its outward representation with GUARD_JOB_FAULT. Existing
observer `guard` did not record that original exception. It now catches Exception
only, invokes the existing fault-safe `observe(failed_call, "guard.run", error)`,
then bare-reraises the SAME original error. The original await occurs once with
the same Task/owner/args; successful returns and the metadata tail stay identical.
Existing failed_call frames, tag, row cap and observer fault handling are reused.
No new profiler, target, timer, row kind or query is introduced.

Case2 reached the existing retry callback and timed out, so positive setup was
reached. Its compound deadline message cannot distinguish missing new canaries,
a closed symbol gate or closed global permission. The receiver now latches the
SAME original deadline Clock read and retains only the last original loop's
LinkFacts and already-read symbol/global verdicts. Only when that original
deadline assert fails does its message classify those bounded DATA through the
existing symbol/global projection helpers. Short-circuited/unreached snapshots
are explicitly UNKNOWN. No Clock/query/publisher/quality reevaluation occurs at
failure; diagnostic failure falls back to UNKNOWN without replacing the original
deadline refusal. Original canary, publisher, symbol-then-global short circuit,
sleep and deadline behavior stay.

No missing predicate, CPU cause, scheduler cause, performance gain or cure is
guessed from stack samples. No product, SOURCE5, PPS, deadline, risk, freshness,
money, FULL/recovery or lifecycle rule changes.

## Static and custody evidence

AST/Ruff/formatter and strict Mypy are GREEN separately against the two declared
bases. `static02/report.json` reuses the unchanged W success from static01; the
first Root annotation error is retained, corrected to the existing domain type.
Manifest proves original call-site counts, unchanged arrival predicate, failure-
only message evaluation, exact original guard await/success tail and bare error
custody. Whole2module inverse bytes/AST are exact; forward/reverse checks return0.
Actual Root/W files remain unchanged. This helper executed no product runtime.

Root patch SHA256: `c438d1cca0fae08255f067dd9a577d643b7ac4c12b2095bde45d87312077f26a`.
Observer patch SHA256: `436e2dc9d9b39475f58348002d1350a9052cd0ddb493213036a97990311cde0e`.
Composite SHA256: `524568c9fbbac70929bd2f71b5e41c1fa7654e3e9b09890a97112b17ebc58d6d`.
