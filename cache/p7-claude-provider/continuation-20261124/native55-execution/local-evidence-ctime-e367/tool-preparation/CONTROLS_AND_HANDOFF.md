# Finite consumer314032 rebind: preparation only

The actual shared tool remains SHA256
`ee47b284a7eea863125a82a07b21bf0ea04906a6fbf62d41b52a5e0a14d665ed`.
`FINITE_CONSUMER_314032.full-index.patch` changes only
`ARCHIVED_PIN_CONSUMER_SHA`, from
`4d6860330ff4eb56da5117f3a04ffe1422fe1102d419ba2052478646e6f34e41` to
`314032b2d0664a188e83effa53edf184a1a943ef3909fa13629b7167ad4cf157`.
Candidate tool SHA256:
`e6e5fadc11c6a72a6a7b4fca14ec96363eb727267b67009c53a0a6696d384628`.
All other raw bytes and AST, predicates, historical81dd/80573/8bcc bindings,
once-per-job historical verification, current lookups and existing guards stay
identical. Private-index apply and raw inverse are proved. No shared tool was
edited and no controls, review, qualification, product tests or SSH ran here.

The proposed consumer is actually adopted in
`dcd66fa6561e22b641e307cc4d10576fff30549a`; **its same privileged exact-source
review is pending at preparation. Do not install this policy until that actual
source obtains CLOSED0.** Source adoption alone is not review. Then the same
tool owner must apply the bounded rebind and obtain actual controls/review before
official affected qualification. This packet supplies no source lease or approval.

## Actual existing C12 driver and original command

Driver:
`C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/check_historical_pin_tool_v4.py`
SHA256 `99246c837c06dc95beeb67999e602f39e7f2c031e97cad0ee47b6f7eae55d9fa`.
The existing driver extracts the actual shared policy functions and the complete
four-node5b scan AST. Its positive uses actual committed Git bytes and actual
historical Git objects, not a mirror implementation or unreviewed CACHE bytes.
Its original command is documented here; it was not executed:

```text
C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/check_historical_pin_tool_v4.py
```

Previous actual result:
`.cache/integration/p6-cli-disposition-adoption-01a20b61/historical-pin-tool-v4-measured-parent/ACTUAL-TOOL-CONTROLS.json`.
Its SHA256 is bound in PROOF.json. That GREEN C12 result applies only to the
previous ee47/4d686 tool/consumer, not to this candidate.

Each existing case reads the scanned raw consumer exactly once:

| Existing C12 case | stale failures | archival notes | history reads |
|---|---:|---:|---:|
| both-real-archival-inputs-on-actual-reviewed-consumer | 0 | 2 | 2 |
| previous-qualified-cc65-consumer-is-not-current-reviewed-source | 2 | 0 | 0 |
| previous-consumer-with-direct-metadata-clock | 2 | 0 | 0 |
| previous-consumer-with-wrong-outer-interpreter | 2 | 0 | 0 |
| same-old-pins-in-an-ordinary-current-consumer | 2 | 0 | 0 |
| changed-consumer-code | 2 | 0 | 0 |
| decoded-equivalent-but-different-raw-consumer | 2 | 0 | 0 |
| missing-original-gate | 2 | 0 | 1 |
| wrong-original-gate | 2 | 0 | 1 |
| missing-original-cli | 2 | 0 | 2 |
| wrong-original-cli | 2 | 0 | 2 |
| wrong-stale-subject | 2 | 0 | 0 |

## Old E367 negative through the existing interface

`scan_case` already accepts `raw=` and checks failures, notes, historical reads
and the single raw read. After actual source CLOSED0, the owner can add this
case using that existing interface; no new API or test framework is needed:

```python
scan_case(
    "previous-e367-consumer-before-local-evidence-ctime-repair",
    raw=git_object("e36773bbba3a79642f21e4544bee3b059f586bd0", CONSUMER),
    failures=2, notes=0, reads=0,
)
```

E367 is the old 4d686 consumer and must no longer qualify for the exact314032
archival exception. This is a prepared control suggestion, not an executed result
or a new general testing obligation. The existing cc65 negative stays unchanged.

The original v4 hardcodes E367 in both RAW and CURRENT, and its previous output
directory is retained. Running it unchanged with the candidate policy must refuse
at `Require actual reviewed committed consumer bytes`; it cannot establish the
new positive. After actual DCD source CLOSED0, use the existing versioned-driver
pattern: bind both RAW and CURRENT to the exact reviewed adopted commit and use a
fresh owned OUT. Preserve the actual AST extraction, historical objects, raw SHA
guard, all twelve existing assertions, their read counts, and no-overwrite guard.
The optional E367 call above then adds its negative. No adapted driver, new CLI
interface or new runtime result is supplied by this CACHE packet.
