"""Grok Build CLI provider.

Owner document: AI_PROVIDERS.md and the brain plan of 2026-10-15
(.cache/brain-design/PLAN.md, B6 and task B13, Grok slice).
Filled in: Phase 8 (AR-P-08, GROK-P8-20261109), bounded pre-call metadata assertions (``prep``)
and the L0/L1 probe report (``status``).

Only pure, local functions live here: ``prep`` judges account metadata and the supplied child
environment, ``status`` turns the ``--version`` and ``models`` texts the runner hands it into
the runner's status report. Parsers, provider specs and captured fixtures are shared existing
components. This package does not install an execution backend, read a credential or prove a
working subscription: a probe that passed still waits for its canary.
"""
