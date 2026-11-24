"""Claude pre-call metadata checks and probe report, brain plan B6 and Phase 7 (AR-P-07).

Owner document: .cache/brain-design/PLAN.md (B5/B6).
Filled in: Phase 7 (AR-P-07), Claude pre-call metadata assertions (``prep``) and the L0/L1
probe report (``status``).

Only pure, local functions live here: ``prep`` judges account metadata and the child environment
(the reference oracle of the privileged pre-call check), ``status`` turns the parsed
``--version`` and ``auth status`` texts into the runner's status report. Brain AMENDMENT 6 leaves
actual CLI execution, credential custody, official sign-in and attestation with the privileged
backend. This package does not establish a valid subscription or production readiness.
"""
