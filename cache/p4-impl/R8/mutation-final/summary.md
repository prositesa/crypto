# R8 final mutation review

27/27 mutants killed: 18 original and 9 focused regression mutants.
Initial selected baseline: 46 parametrized cases passed; strengthened guard-release baseline: 2 cases passed.

Multiplier-only omission R8-M68 first survived the default-policy test. The custom .25 multiplier / seven-trade policy case now kills it. The patch was applied to the isolated copy; the parent independently added the same patch to main. Initial evidence is preserved in first-pass-results.json and original logs.

| ID | Result | Matches | Failures | Errors | Byte-exact restored |
|---|---|---:|---:|---:|---|
| R8-M50 | killed | 1 | 1 | 0 | True |
| R8-M51 | killed | 1 | 6 | 0 | True |
| R8-M52 | killed | 1 | 1 | 0 | True |
| R8-M53 | killed | 1 | 9 | 0 | True |
| R8-M54 | killed | 1 | 1 | 0 | True |
| R8-M55 | killed | 1 | 7 | 0 | True |
| R8-M56 | killed | 1 | 6 | 0 | True |
| R8-M57 | killed | 1 | 1 | 0 | True |
| R8-M57b | killed | 1 | 3 | 0 | True |
| R8-M58 | killed | 1 | 1 | 0 | True |
| R8-M59 | killed | 1 | 1 | 0 | True |
| R8-M60 | killed | 1 | 1 | 0 | True |
| R8-M61 | killed | 1 | 1 | 0 | True |
| R8-M62 | killed | 1 | 1 | 0 | True |
| R8-M63 | killed | 1 | 1 | 0 | True |
| R8-M64 | killed | 1 | 1 | 0 | True |
| R8-M65 | killed | 1 | 1 | 0 | True |
| R8-M66 | killed | 1 | 1 | 0 | True |
| R8-M67 | killed | 1 | 2 | 0 | True |
| R8-M68 | killed | 1 | 1 | 0 | True |
| R8-M69 | killed | 1 | 1 | 0 | True |
| R8-M70 | killed | 1 | 1 | 0 | True |
| R8-M71 | killed | 1 | 1 | 0 | True |
| R8-M72 | killed | 1 | 2 | 0 | True |
| R8-M73 | killed | 1 | 1 | 0 | True |
| R8-M74 | killed | 1 | 1 | 0 | True |
| R8-M75 | killed | 1 | 1 | 0 | True |

Summary: {"killed": 27, "survived": 0, "target_mismatch": 0, "infrastructure_error": 0}.
Copy restored: True; main mutation source unchanged: True.
No missing source/test targets or collection/infrastructure errors. Every kill exits 1 with at least one test failure and zero errors.
Per-mutant logs/JUnit XML and exact test-strengthening.patch are beside results.json.
