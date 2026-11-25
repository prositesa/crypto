This candidate fixes the DefaultCA control starting Portal before its device state exists: an actual keyless UID1002 child initializes it once, then TLS restarts and Graph reopen the durable state. It also removes a redundant private Brain journal reparse while preserving strict public validation, external recovery and durable IO, and retains the current public startup and host-helper import fixes.

Current code: `33136aab3f86001f19f55d2a451760b37acb85ef`. The exact seven-path union has an independent scoped review with no open findings and the original bounded pre-gate passes Mypy7/fence0. Its selected B32/A2 runtime scope is not represented as completed whole qualification.

Validation is source-bound:
- The complete existing journal module passes 43 tests on current ordinary Linux source; DefaultCA device lifecycle diagnostics pass 6.
- The original required A1 runs pass 2 journal cases and 1 device case at their separately recorded source heads.
- The earlier native Core/Portal run reached the first TLS handshake and failed with PORTAL_TLS_DEADLINE. Its namespace remains held because cleanup was unconfirmed. No native/default/PAPER or phase acceptance is claimed.

The known owner HYG work, final whole gates, native/default/PAPER recovery, phase exits, final train and release/deployment remain open. Full evidence and remaining acceptance are recorded in the [Phase 6 report](https://github.com/prositesa/crypto/blob/73768959738008a3ae79e310128c6d67f3198fbf/docs/evidence/phase-6/report.md).
