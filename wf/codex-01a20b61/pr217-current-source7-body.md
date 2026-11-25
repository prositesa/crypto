This candidate fixes the DefaultCA control starting Portal before its device state exists: an actual keyless UID1002 child initializes it once, then TLS restarts and Graph reopen the durable state. It also removes a redundant private Brain journal reparse while preserving strict public validation, external recovery and durable IO, and retains the current public startup and host-helper import fixes.

Current code: `1c6ce335f957223713717f71166d114ab99835e5`, with documentation head `dd5b00d725712447edc6f3834208ada9f68d7805`. The seven-path device/journal union retains its independent scoped review and original bounded static pass. Three further paths now preserve bounded child-failure diagnostics and real owned-child exit evidence when the existing strict B6 readiness assertion fails; the readiness requirement and primary error remain unchanged. Their independent review has no open findings, their two actual Linux causal cases pass, and their ordinary current integration passes the full bounded static gate (Mypy3/fence0, selected B12/A4). These selected runtime scopes remain unqualified.

Validation is source-bound:

- The complete existing journal module passes 43 tests on current ordinary Linux source; DefaultCA device lifecycle diagnostics pass 6.
- The original required A1 runs pass 2 journal cases and 1 device case at their separately recorded source heads.
- Current Core/Portal helper diagnostics pass 91 on the exact earlier seven-path source; held journal/device and causal cases are reused only within their recorded source scope.
- The earlier native Core/Portal run reached the first TLS handshake and failed with PORTAL_TLS_DEADLINE. Its namespace remains held. One guarded cleanup attempt refused before effects because an unresolved Root process remained; a subsequent precheck-only read recorded its numeric lifetime and again refused without effects. No native/default/PAPER or phase acceptance is claimed.

The known owner HYG work, final whole gates, native/default/PAPER recovery, phase exits, final train and release/deployment remain open. Full evidence and remaining acceptance are recorded in the [Phase 6 report](https://github.com/prositesa/crypto/blob/dd5b00d725712447edc6f3834208ada9f68d7805/docs/evidence/phase-6/report.md).
