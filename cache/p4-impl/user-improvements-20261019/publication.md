# Publication preservation audit

Pinned `origin/sync-state` commit `21cd7167d6dae2c3667d4df506e59669bedc9936`. **23/24 requested artifacts exist and match local bytes exactly.** Local read-only Git object inspection; no fetch/sync/ref changes, tests or mutants.

**Incomplete publication:** `cache/p4-impl/user-improvements-20261019/merged-independent-review.json` exists remotely but differs from current local bytes. Local SHA `d0b95e8ebd86fd59b42c6bab2a02a4db1add3e9fb207c9cdea650e9cebc6d314`; pinned remote SHA `5ed7bb49c63acab66a4569729d8732661d79ac8f3e00c5cd84284f8e5e5c86dc` (both5947bytes). Only annex line refs differ: remote280/281/282 versus local283/284/285. All other parsed fields match. Publish the current local review, then recheck this one artifact at a new pin; no audit/source bytes were changed here.

The179 supplied groups remain exact in merged rows, absent36 remains absent, original3 audit hashes match integration/review metadata, original merged-history bytes and errata links remain preserved, and v7 rubric binds catalogue99fec7 with56 runnable rows+2 equivalents. Previous20 payload/memory proofs were not rerun.

| Artifact | Bytes | SHA256 |
| --- | ---: | --- |
| .cache/p4-impl/user-improvements-20261019/requested.tsv | 21301 | `6639153033f642f117e11cbc28782424488ae4a98a5839f3a008a3ada6d7158c` |
| .cache/p4-impl/user-improvements-20261019/audit-001-060.json | 216418 | `4abd0a34304d12089bb47c33d913a629c7200eaf0931ce43577751d47402b559` |
| .cache/p4-impl/user-improvements-20261019/audit-001-060.md | 18267 | `461aec0d21106bfda09f469983e37d5cb38f1604e2d315b0e79f6e263166b4fd` |
| .cache/p4-impl/user-improvements-20261019/audit-061-120.json | 173484 | `ce3906e9bbb1edef85a3aeaed19f8742528f50965f11ae5607cf0ed157fe4c0a` |
| .cache/p4-impl/user-improvements-20261019/audit-061-120.md | 7661 | `d4d649401cc2970b0e0c057c3cce4c96fc88f92f25d6d6d8f6a9d9014f3acccf` |
| .cache/p4-impl/user-improvements-20261019/audit-121-180.json | 113886 | `8b9441684c8b849a57cf0d342e87001fd5acf14c6fa60ba7ccf6765662a72f9f` |
| .cache/p4-impl/user-improvements-20261019/audit-121-180.md | 4531 | `ba253ad48d7423acd4f691fc6f4137a6928f755682360beac5ae532ca2b9e8cd` |
| .cache/p4-impl/user-improvements-20261019/history/integration-audit-initial-cd3f6656.json | 665410 | `cd3f66565429729b0d613cdc1fb5eca643860e4176b006209d76113407ccd3b5` |
| .cache/p4-impl/user-improvements-20261019/merged-reference-corrections.json | 13762 | `9121e2c1914905b192b9a8aeeb0fae39bc0bbce60b77c62be8013b2c7c5873bd` |
| .cache/p4-impl/user-improvements-20261019/integration-audit.json | 737602 | `a895267bea2d3778076886a76d962783f13c4a9bbb08e94e5f5f84b6f9fa3ce2` |
| .cache/p4-impl/user-improvements-20261019/merged-independent-review.json | 5947 | `5ed7bb49c63acab66a4569729d8732661d79ac8f3e00c5cd84284f8e5e5c86dc` |
| .cache/p4-impl/user-improvements-20261019/merged-independent-review.md | 6195 | `2c2da083a65204c15da9e8210081f6bb445dca666d6e30529a58585efef28d22` |
| .cache/p4-impl/R10/resume-20261019/mutation-primary-oracle-rubric-v6.json | 155415 | `5bed071c9931dd744bd804938c4b1fe943f067200dfcf507ece7301b761f6056` |
| .cache/p4-impl/R10/resume-20261019/mutation-primary-oracle-rubric-v6.md | 59254 | `69dc0fac7d18efc0d945ebb3c2e630d4ced40284eea8778672eb3d51d2a418ef` |
| .cache/p4-impl/R10/resume-20261019/mutation-primary-oracle-rubric-v7.json | 157502 | `de774569bdd3ec45ae62fb6d1ba36370fa03f44379607ee7979cf6d49076a4a1` |
| .cache/p4-impl/R10/resume-20261019/mutation-primary-oracle-rubric-v7.md | 58697 | `780e248755c74d6ada60e604b55f944ca898e15087172524c98f5eea502e83d3` |
| .cache/p4-impl/R10/resume-20261019/r10-mutation-catalogue-design-v7.json | 302818 | `99fec7bb21433e90d1b0227fd84875bc861bce06e155ff985b1eb7a60e130abc` |
| .cache/p4-impl/R10/resume-20261019/mutation-catalogue-v7-refresh.json | 10124 | `be1d9aaf647e3cfd2f352d67ad198aeae88abcc703fed061f4b6a147d31f55f5` |
| .cache/p4-impl/R10/resume-20261019/final-two-controls-independent-review.json | 9853 | `71e33ab9a042e3a6a59b7d53ef5da7615bc1d5f7cf8a29145830597ccade2be5` |
| .cache/p4-impl/R10/resume-20261019/final-two-controls-independent-review.md | 2714 | `8d9c14393943c5bda7ab68f9e4423c7e20796a4619069d1a57382faffd4a35ec` |
| .cache/p4-impl/R10/resume-20261019/control-gap-repairs-linux.json | 172233 | `fea79bf5ad42b40f7c415c10b122a24aec4f7d4c817760bff2b9132782d0932d` |
| .cache/p4-impl/R10/resume-20261019/control-gap-repairs-linux.xml | 19522 | `346bce5e131e5b15f8bcc7c90ffe82dfeb798526174153029c7b176d7c3249e7` |
| .cache/p4-impl/R10/resume-20261019/control-gap-repairs-linux.log | 299 | `eb2bf9fda01cf575bbf917040f7e2ef7a880581555ec1f6dde3f934ee8ce9cbb` |
| .cache/p4-impl/R10/resume-20261019/control-gap-repairs-statics.json | 3291 | `72256a11aa9273ee8e44285f613f58e58c96c00aa46ce41a35e5b0607a63ac34` |

End ref: `21cd7167d6dae2c3667d4df506e59669bedc9936`. All object comparisons used the immutable start pin above.

This new publication report itself was created after that pin; its own publication is left to the parent synchronizer after review.
