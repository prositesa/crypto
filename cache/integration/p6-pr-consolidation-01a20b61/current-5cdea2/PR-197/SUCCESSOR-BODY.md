Adds only `POST /api/v1/brains/{provider}/disable`, with the explicit settings SHA already exposed by the authenticated provider GET. The request maps to the original `AdminWriteV2` provider-disable operation and its existing HUMAN journal-before-effect owner.

The client rechecks the original security owner, current cookie and stored-hash CSRF after the final native connection await, obtains the device digest from that same custody, then encodes and writes without an await gap. Valid correlated Core refusals map to 409 with the existing fixed public refusal body; CURRENT/APPLIED map to 200. Unknown sends are never retried. Original read/pair behavior and native UID/path/peer/FD/cleanup checks remain in place.

The change adds finite WRITE source declarations, original reply-type rechecks across cleanup, two explicitly owned native callsites and four POST method-data contexts. The fixture adapts only the original read/disable role expectations as ordinary-UID DATA; it establishes no production UID or deployment acceptance.

Validation:

- Exact seven-file Ruff, format and strict Mypy passed (`2452744c`).
- AST/source and whole-byte inverse proofs preserve the existing 52 HTTP cases and original Core read; the existing 19/13 mutation payloads and refusal oracles remain intact.
- 54 new literal cases are authored and **not executed**. Parent integrated review, original pre-gate and released native runtime checks remain pending.
- Original scanner measured 12 findings (`9a268ed4`); the final narrow source delta preserves their exact AST operands (`9cdf6373`). This is evidence reuse, not another scanner execution.

Source is frozen at checkpoint `024f5344`; exact paths, hashes, retained failures and next actions are recorded in `docs/HANDOFF.md`. This draft is not merge-ready and does not close Phase 6 or authorize provider, paid, LIVE or router actions.

Superseded by [#217](https://github.com/prositesa/crypto/pull/217). The complete PR head `03f7e539c7ea5eeb6714d3ed790bf7017d6cfc08` is an ancestor of the preserved coherent candidate `5cdea2aeada31db43c075ac6bb3cbe732872edf9`. Its commits and branch remain retained. This closes the superseded review lane; whole Phase 6 tests, native acceptance and release/deployment remain open in #217. No merge to main or acceptance is implied.
