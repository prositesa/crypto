Add the original Core market subscription transport: one authenticated native Core.sock channel, matching ACK, contiguous future updates, original peer/source/path checks and bounded partial-frame retirement. It remains separate from the scalar read and does not add public HTTP or paired STREAM authority.

The admission repair keeps initial native currentness inside the original known-cleanup fence. Concurrent-next refusal preserves the existing read. A genuine original EventSubscription EOF is distinguished from a missing socket path; primary errors and once-only cleanup debt remain intact.

Validation on 6efe7b84e7609ac5085ba05e4aeeb33fff899fa4:

- Configured Ruff/format/strict Mypy passed. Independent source delta review closed (69c57593); the original current pre-gate passed with129 affected paths and complete source/index identity (b7413e04).
- Original845 diagnostic:134 passed, CLEAN, no skips or deselection (ac1f86c3). This is16 new/failed cases plus118 concretely affected existing cases; original FIRST120 and FAILED67 RED receipts remain preserved separately.

Draft remains open for paired HTTP STREAM/full payload integration, current whole affected gates, native UID/cohort/default/TLS qualification, final integrated review, verified merge and release. This bounded transport result does not close Phase6.

Superseded by [#217](https://github.com/prositesa/crypto/pull/217). The complete PR head `bee1fdcffb66d59313ff56eb0e9c705226a266b7` is an ancestor of the preserved coherent candidate `5cdea2aeada31db43c075ac6bb3cbe732872edf9`. Its commits and branch remain retained. This closes the superseded review lane; whole Phase 6 tests, native acceptance and release/deployment remain open in #217. No merge to main or acceptance is implied.
