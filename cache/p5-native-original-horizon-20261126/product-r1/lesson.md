### P5-ONCE-IN-FULL-TRANSITION-VALIDATION-20261126

Actual complete caller measurement on original native protection source7e4d ended
RED1/91.84s, archive9a440f1203368d5d8099edee92f708553c2136cf41e197847660059f4fea8d81:
prepare35.945ms, persist2057.942ms elapsed, response0.203ms; one each, no drops/errors.
Only1896.639ms remained at the original operation-clock capture, RTT9.939ms/faultNONE.
This establishes persist as the dominant reached elapsed stage, not fsync/CPU attribution.
The repository first encoded/decoded/copied its own typed transition in a separate Writer
job, Source then re-encoded original/copy for equality, while the actual FULL job still
ran the complete canonical/semantic encoder before SQL. Remove the redundant own-DATA
copy job and equality encodings; keep the actual durable boundary, physical replay,
money/FULL/recovery/Task/deadline guards. Existing exact work/prefix tests become3jobs/
zero copy-decodes while durable malformed-byte/refusal/rollback oracles stay. Source-only
AST/Ruff/strictMypy3 GREEN; changed-source native and overall gains remain Root-owned and
unproved until actual acceptance. Rule: move real byte validation to its one durable
boundary; offloading duplicate validation to another job does not remove its latency.

Pre-runtime review F1: updating only the SQL trace left a stale publish4 counter
and a duplicate old-head PRAGMA/anchor pair. R1 corrects all three representations
to the actual3job lifecycle; source bytes remain identical to2083. The source-only
packet consistency check now compares documented jobs, call counts, detailed
prefix version counts, old/new anchor pairs and unchanged common/prefix SQL totals.
Rule: when a Writer job is removed, update the counter and full prefix event list
with its SQL trace; ordinary static typing alone cannot prove those causal pins.
