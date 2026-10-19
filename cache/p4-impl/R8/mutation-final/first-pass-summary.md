# R8 mutation review

Catalogue: 27 mutants; baseline 46 cases passed.
Python: Python 3.14.8; isolated copied source import verified.

| ID | Result | Target matches | Failures | Errors | Restored |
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
| R8-M67 | killed | 1 | 1 | 0 | True |
| R8-M68 | survived | 1 | 0 | 0 | True |
| R8-M69 | killed | 1 | 1 | 0 | True |
| R8-M70 | killed | 1 | 1 | 0 | True |
| R8-M71 | killed | 1 | 1 | 0 | True |
| R8-M72 | killed | 1 | 2 | 0 | True |
| R8-M73 | killed | 1 | 1 | 0 | True |
| R8-M74 | killed | 1 | 1 | 0 | True |
| R8-M75 | killed | 1 | 1 | 0 | True |

Summary: {"killed": 26, "survived": 1, "target_mismatch": 0, "infrastructure_error": 0}.
Missing source/test files: [] / [].
Copy restored byte-exact: True.
Main mutation target sources unchanged during review: True.

Each mutant has its own captured pytest log and JUnit XML beside results.json.
A killed mutant must exit 1 with at least one failing test and zero errors; collection/infrastructure errors do not count as kills.
