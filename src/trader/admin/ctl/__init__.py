"""The command line of Phase 2: key and secret commands plus the read-only ``exchange`` commands.

Owner document: ARCHITECTURE.md AR-P-02 and AR-R-01 (the satellite ``trader_ctl`` may import
    neither ``trader`` nor ``cryptography`` nor ``win32cred``, so until ``AdminApi`` exists in
    Phase 5 the commands run inside the core package), SECURITY.md SC-D03 (hidden prompt, Vault),
    DEPLOYMENT_DESKTOP.md DP-W2 and DP-W10 (the user creates the exchange key; which permissions it
    carries follows the key model, ``sec.exchange_key.model``; the health check prints the name,
    the measured value and the fix).
Filled in: Phase 2 (AR-P-02). Phase 5 (AR-P-05) adds the minimal ``trader_ctl`` that forwards the
    same verbs over AdminApi.

Layout:

* ``wiring``   the interface to the outside world (``ExchangeWiring``) that the commands use;
* ``render``   plain-text rendering of the preflight reports (ASCII only, no secret);
* ``exchange`` the ``exchange ping`` and ``exchange status`` commands and their exit codes;
* ``app``      the dispatcher over the ``key``, ``secret`` and ``exchange`` groups;
* ``real_wiring`` and ``entry`` the composition root: Windows Vault, transport, Binance adapter;
* ``__main__`` runs ``python -m trader.admin.ctl <group> <command> ...``.
"""
