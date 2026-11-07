# P6 foundation exact-head source matrix

READ ONLY. All merge/phase readiness flags are false. No gates or tests executed.

| PR | Exact head | Source disposition |
|---|---|---|
| 48 | 47f53d8a3 | TRAIN_BUILD_CANDIDATE_NOT_MERGE_READY |
| 106 | 943ba460c | CONTAINED_IN_PR142 |
| 128 | 7d2dbf420 | CONTAINED_IN_PR142 |
| 131 | 8bc0a96ed | CONTAINED_IN_PR142 |
| 135 | 2650c4837 | CONTAINED_IN_PR142 |
| 136 | 60be41a2c | UNCONTAINED_SOURCE_INTEGRATION_REQUIRED |
| 140 | def99b3c1 | CONTAINED_IN_PR142 |
| 142 | cc4451e7e | SOURCE_FIX_REQUIRED_BEFORE_PREGATE |
| 25 | 9df9162e5 | CONTAINED_IN_PR48 |
| 51 | c7fb61eb9 | CONTAINED_IN_PR48 |
| 68 | 1628d9875 | UNCONTAINED_SOURCE_STATIC_QUALIFICATION_REQUIRED |
| 124 | 18a7654e6 | UNCONTAINED_TRAIN_BUILD_CANDIDATE_AFTER_PR48 |
| 150 | 662da30e8 | CONTAINED_IN_PR48 |

PR150 merged into PR48, not main. Its merge c04f7 is contained only in the captured48 parent.

Current142/F history definition and fixture both have five arguments; six is needed only with the newer six-argument producer union. Current142 has six stale brain pins; F does not contain those tests.

Build order: accepted F basis → current48 (contains25/51/150) →124 and136 →142 carrier (contains106/128/131/135/140; repair pins) → unique68 after current supervisor/static qualification → one coherent required foundation gate/review/release. No duplicate child merges, no old gate replay, no acceptance transfer.

Full path/reference/pin/ancestry and source debt details: SOURCE_READINESS_CONTAINMENT_MATRIX_UID.json.
