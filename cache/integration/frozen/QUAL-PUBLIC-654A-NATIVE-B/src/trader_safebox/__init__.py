"""The SAFE BOX: the signing layer and the independent ceiling guard (trader-sbox).

Purpose: the only code that touches the exchange keys, signs a request, checks every signed request
against his ceilings with the CEILING GUARD (GR-1), holds his numbers, his consents and his acts,
and sends the safe-box e-mails. The self-improvement pipeline may change and deploy the rest of the
program by itself; it can never change a byte of this package without his approval.

The trust rule: nothing outside this package is trusted. The guard decides from its OWN exchange
reads and from the request it signs, never from core.db, core configuration or any number core
computes; every peer is checked at accept; every file another container wrote is read with SF-1.
Every safe-box file has its sha256 in data/MANIFEST.toml.

The import rule: this package imports nothing from ``trader``, ``trader_domain`` or any other
``trader*`` package (contract AR-SB-01), only the standard library allow-list, ``cryptography`` and
``websockets`` (deps/locks/safebox.lock; tripwire TW2); and nothing in ``trader*`` imports it
(contract AR-SB-02). Core codes against the L0 mirror ``trader_domain.guard_wire``.

Owner document: .cache/si-design/PLAN.md (the SAFE BOX plan of 2026-10-16, hardened 2026-10-16 and
    2026-10-17): sections 4.3 to 4.9, conflicts C1, C28 and C29; docs/spec/readme-answers.md rows
    "What 'isolated' means for the bot's own code" and "SAFE BOX".
Filled in: task SI0 of the SAFE BOX plan (the skeleton, the pinned boundaries and the wire types,
    before Phase 4 task R8 and Phase 5 task E0); the later SI tasks fill the rest.
"""
