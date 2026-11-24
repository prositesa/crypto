# Literal contract guard repair, Phase7

The updated canonical pre-gate `42f09de2`/guard `d01b18e0` returned RED on
frozen `6fd22da8` because three applied CLI tests compared unpinned subject constants.
That failure is retained in the canonical cache's
`literal-guard-repair/original-red-summary.json`; the earlier tool's GREEN is historical.

The repair adds 29 independent literal assertions. All prior top-level ASTs are
unchanged except `test_intake_constants_equal_the_deploy_intake_producer`, whose
path comparison is strengthened to the independent literal `/data/releases`.
The native55 function and all product code remain unchanged. Review
`literal-pin-review.json` is PASS_SOURCE_ONLY; its stale pre-format metadata finding
was corrected against final source-proof bytes before freeze. Original metadata is retained.

| Applied test | SHA256 | New-file patch SHA256 |
|---|---|---|
| `tests/unit/deploy/test_brain_cli_install.py` | `ce2576801aa00edce6a0c12a500b8a861683ba9137e646e250312281e2764953` | `cb19b2e14d00fe1b90473633d921e8c948454cdece4d618287edadc1fb8d05ee` |
| `tests/unit/deploy/test_brain_cli_bundle_properties.py` | `a547bef3de66c7abda14c0cdab35eefc09d1c6037173f28546087739040099c4` | `b97f1e9fb61d9a9d8fb329d642d8109bcf6a721066432a4fa19a77ecc9aca692` |
| `tests/unit/deploy/test_release_tool_cli.py` | `260dd50a1307a55d4df147ba332b9793355bffcb0f14e2feb6650227b0602168` | `087613cb553bc2ad753ffb64044cce8b5a6a5cd10a291ac2ade1f24b80d4387c` |

Frozen source `10e4d2f89a342df962dc9592c120db443d112292`; tree `3eaaee21f8809d335fb97ecd2d8f406454349420`.
Canonical pre-gate completed GREEN (static) on that snapshot against `7c4d2f08`;
new Linux A/B execution is queued behind the active Phase6 whole gate.
No source review substitutes for runtime or full Phase7 acceptance.

Canonical evidence: `.cache/p7-claude-provider/continuation-20261117/literal-guard-repair/`.

Terminal pre-gate session96523 exit0, raw SHA256 `41ea29727c387d5cddaee3555b4da56370f696cbc3d840d26e14deca103e509d`.
Exact12 patch target bytes were separately proven equal to the frozen source;
all-patches-proof.json preserves the optional pathspec proof-command failure and
its corrected completion. No patch, product or frozen source changed for that retry.


2026-11-24 supersession: the former current source/count/hash rows above are historical. Approved P7-S1/S2 and the property refusal-set cross-impact now use the exact identities and retained-control accounting in [README.md](README.md). Original source review and GREEN proof stay bound to their original bytes; new runtime remains pending its receipt.
