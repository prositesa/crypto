"""The command line: the keyless ``exchange``, ``market`` and ``risk`` commands.

Owner document: ARCHITECTURE.md AR-P-02 and AR-R-01 (the satellite ``trader_ctl`` may import
    neither ``trader`` nor ``cryptography`` nor any vault module, AR-B-01-NOCRED, so until
    ``AdminApi`` exists in Phase 5 the commands run inside the core package), SECURITY.md SC-D03
    (hidden prompt, Vault), DEPLOYMENT_DESKTOP.md DP-W2 and DP-W10 (the user creates the exchange
    key; which permissions it carries follows the key model, ``sec.exchange_key.model``; the
    health check prints the name, the measured value and the fix), MARKET_INTELLIGENCE.md
    section 3 (the market data hub that the ``market`` commands run as diagnostic clients).
Filled in: Phase 2 (AR-P-02). Phase 3 (AR-P-03) adds the ``market`` group, public data only. Phase 5
    (AR-P-05) adds the minimal ``trader_ctl`` that forwards the same verbs over AdminApi. Phase 6
    (P6R-08, SI9 single key custody) retires the ``key`` and ``secret`` groups and the signed
    ``exchange status``: Core holds no key, vault or signing path; the keys live in the SafeBox.

Layout:

* ``wiring``   the interface to the outside world (``ExchangeWiring``) that the commands use;
* ``render``   plain-text rendering of the preflight reports (ASCII only, no secret);
* ``exchange`` the ``exchange ping`` command and its exit codes;
* ``app``      the dispatcher over the ``exchange`` group (``run``) and over the ``market`` group
               (``run_market``), both with a keyless context;
* ``real_wiring`` and ``entry`` the composition root: the transport and the keyless Binance
               adapter;
* ``__main__`` runs ``python -I -m trader.admin.ctl <group> <command> ...`` (on the router through
               the root-only wrapper ``trader-ctl``, Linux port task L9).

The ``market`` group (Phase 3) is a set of thin diagnostic clients of the market data hub; it holds
no key, builds no Vault and shares no state with the ``exchange`` commands:

* ``market``             the dispatcher: ``universe``, ``check``, ``watch``, ``book``, ``candles``
                         and ``bootstrap``, their plan line, their exit codes;
* ``market_args``        the arguments of every command (a usage error echoes nothing);
* ``market_plan``        the sentence that says what a run will ask of the exchange, before it asks;
* ``market_observe``     ``market watch`` (blocks every few seconds, Ctrl+C gives the verdict) and
                         ``market book`` (how a local book was joined to its snapshot);
* ``market_history``     ``market candles`` (closed bars, holes, the stream against REST) and
                         ``market bootstrap`` (the plan of the history reads, and running it);
* ``market_checks``      the facts and the checks behind ``book``, ``candles`` and ``bootstrap``;
* ``market_render``, ``market_render_observe``, ``market_render_history``
                         plain-text rendering (ASCII only, 100 columns, 25 rows, "not read");
* ``market_wiring``      ``MarketWiring``, ``MarketContext`` and ``MarketRuntime`` (the interface);
* ``market_real_wiring`` the real composition: transports, one weight pool, codecs, the hub.
"""
