"""One-off generator for the package stubs (not part of the project tree)."""

import textwrap
from pathlib import Path

SRC = Path("C:/Users/NSDAA/CRYPTO/src")

# path relative to src -> (summary, owner document, filled in)
PKGS: dict[str, tuple[str, str, str]] = {
    "trader_domain": (
        "Layer L0: ids, Decimal money, events, reason codes, schemas, state enums, table metadata, "
        "and the one clock module.",
        "GLOSSARY.md (names and enumerations, GL 0.5 data conventions, GL 2.x) and "
        "ARCHITECTURE.md section 6 and AR-DB-03",
        "Phase 1 (AR-P-01, Step 1b: clock and helpers); extended by every later phase that owns "
        "a vocabulary item",
    ),
    "trader": (
        "Process core: engines, services and adapters (process `core`).",
        "ARCHITECTURE.md section 6 (repository layout) and GLOSSARY.md 1.1 (process model)",
        "Phases 1 to 19 (AR-P-01..AR-P-19), per sub-package",
    ),
    "trader/config": (
        "Configuration schema and fail-closed loader (bootstrap.toml and class-tagged keys).",
        "DEPLOYMENT_DESKTOP.md section 6 (DP-05, M§81) and GLOSSARY.md 2.14 (D-30, key classes). "
        "ARCHITECTURE.md section 6 lists `Config` under `sys/`; Step 1b gives the schema and "
        "loader a package of its own",
        "Phase 1 (AR-P-01, Step 1b); keys owned by other documents are added by the phase that "
        "owns them",
    ),
    "trader/store": (
        "Store: the only SQLite opener (single-writer guard, graded SQLite release, migrations).",
        "ARCHITECTURE.md AR-D-07 (SW-1..SW-5), AR-DB-01..AR-DB-03 and GLOSSARY.md 1.10",
        "Phase 1 (AR-P-01, Step 1b: opener, grade, guard); repositories and migrations grow from "
        "Phase 2",
    ),
    "trader/bus": (
        "Bus and Timers: events, outbox consumers, one monotonic deadline heap.",
        "ARCHITECTURE.md section 3 (AR-E-01..AR-E-05) and GLOSSARY.md 2.10",
        "Phase 3 (AR-P-03, first consumer MarketData); durable outbox with Phase 5 (AR-P-05). "
        "PROPOSED: AR-P-01..20 name no phase for the Bus",
    ),
    "trader/sys": (
        "Sys: system state machine, Power, preflight.",
        "ARCHITECTURE.md section 5 (AR-M-01..) and GLOSSARY.md 2.4 (system states)",
        "Phase 2 (AR-P-02, graded SQLite preflight) and Phase 19 (AR-P-19, Power, resume protocol)",
    ),
    "trader/marketdata": (
        "MarketData: streams, candles, order-book integrity, market.db writer.",
        "MARKET_INTELLIGENCE.md",
        "Phase 3 (AR-P-03)",
    ),
    "trader/intel": (
        "Intel and OppEngine: features, regimes, detectors, opportunities.",
        "MARKET_INTELLIGENCE.md",
        "Phase 3 (AR-P-03, Intel v1) and Phase 10 (AR-P-10, OppEngine)",
    ),
    "trader/risk": (
        "RiskEngine and Portfolio: the current RiskLimitSet applied to every Trade Intent.",
        "RISK_PORTFOLIO.md",
        "Phase 4 (AR-P-04)",
    ),
    "trader/execution": (
        "ExecEngine, OMS and Guard: the only order path.",
        "EXECUTION.md",
        "Phase 5 (AR-P-05)",
    ),
    "trader/recon": (
        "Recon: reconciliation against the exchange, the source of truth.",
        "RECONCILIATION.md",
        "Phase 5 (AR-P-05)",
    ),
    "trader/adapters": (
        "Exchange adapters behind ExchangeAdapter; engines never import this package.",
        "EXECUTION.md (adapter interface) and ARCHITECTURE.md AR-D-01, AR-D-06, AR-R-01",
        "Phase 2 (AR-P-02) for base and binance; see the sub-packages",
    ),
    "trader/adapters/base": (
        "ExchangeAdapter interface (data face, trade face, capability flags) and HttpTransport seam.",
        "EXECUTION.md and ARCHITECTURE.md AR-D-06",
        "Phase 2 (AR-P-02)",
    ),
    "trader/adapters/binance": (
        "BinanceAdapter for USD-M Futures; live writes stay disabled until AR-D-04.",
        "EXECUTION.md and research/binance.md",
        "Phase 2 (AR-P-02, read side); write side with Phase 5 (AR-P-05)",
    ),
    "trader/adapters/paper": (
        "PaperBroker: virtual account for the PAPER and SHADOW books.",
        "EXECUTION.md and ARCHITECTURE.md AR-P-13",
        "Phase 13 (AR-P-13)",
    ),
    "trader/adapters/sim": (
        "SimExchange: deterministic simulated exchange with fault injection.",
        "EXECUTION.md and RECONCILIATION.md (fault test catalogue)",
        "Phase 5 (AR-P-05)",
    ),
    "trader/agent": (
        "Scheduler, Evidence, Budget, Router, ProvMgr, ProvPerf.",
        "AI_AGENT.md and AI_PROVIDERS.md",
        "Phases 6 to 10 (AR-P-06, AR-P-09, AR-P-10)",
    ),
    "trader/tools": (
        "ToolGateway: role-scoped tool calls, result envelope, Trade Intent submission.",
        "TOOLS.md",
        "Phase 6 (AR-P-06)",
    ),
    "trader/learn": (
        "Learn, LabCtl and Promo: autopsies, Strategy Lab control, promotion policy application.",
        "LEARNING_RESEARCH.md",
        "Phase 14 (AR-P-14, Learn), Phase 15 (AR-P-15, LabCtl), Phase 16 (AR-P-16, Promo)",
    ),
    "trader/admin": (
        "AdminApi, Notify, Vault, Audit.",
        "SECURITY.md (AdminApi, Vault, audit log) and DEPLOYMENT_DESKTOP.md section 7 (Notify)",
        "Phase 2 (AR-P-02, Vault), Phase 5 (AR-P-05, Audit, minimal AdminApi), Phase 17 "
        "(AR-P-17, Notify, dashboard feed)",
    ),
    "trader_harness": (
        "Process `harness`: provider gateway, supervisor, Ollama bridge.",
        "AI_PROVIDERS.md and ARCHITECTURE.md AR-B-02, AR-B-05, AR-R-01",
        "Phase 6 (AR-P-06, shared harness)",
    ),
    "trader_harness/providers": (
        "Provider plugins (claude, chatgpt, gemini, local).",
        "AI_PROVIDERS.md",
        "Phases 6 to 8 (AR-P-06..AR-P-08), per provider",
    ),
    "trader_harness/providers/claude": (
        "Claude CLI provider.",
        "AI_PROVIDERS.md",
        "Phase 7 (AR-P-07)",
    ),
    "trader_harness/providers/chatgpt": (
        "ChatGPT / Codex CLI provider.",
        "AI_PROVIDERS.md",
        "Phase 6 (AR-P-06)",
    ),
    "trader_harness/providers/gemini": (
        "Gemini slot: DISABLED in v1 (RD-Q-24), interface kept.",
        "AI_PROVIDERS.md and spec/readme-answers.md (RD-Q-24)",
        "Phase 8 (AR-P-08)",
    ),
    "trader_harness/providers/local": (
        "Local model (Ollama) provider and bridge.",
        "AI_PROVIDERS.md",
        "Phase 8 (AR-P-08)",
    ),
    "trader_harness/supervisor": (
        "Job Object supervisor and environment allow-list for provider CLIs.",
        "AI_PROVIDERS.md and SECURITY.md (harness isolation)",
        "Phase 6 (AR-P-06)",
    ),
    "trader_shim": (
        "Process `shim`: stdio MCP server, no secrets, no database.",
        "TOOLS.md (MCP shim contract) and research/runtime.md",
        "Phase 6 (AR-P-06)",
    ),
    "trader_ctl": (
        "Process `ctl`: RUN, GO LIVE, STOP LIVE, emergency, doctor; talks to AdminApi only.",
        "DEPLOYMENT_DESKTOP.md section 5 and SECURITY.md",
        "Phase 5 (AR-P-05, minimal Ctl); extended in Phase 17 and Phase 19",
    ),
    "trader_dash": (
        "Process `dash`: local web UI on 127.0.0.1, read-only database access, no keys.",
        "DEPLOYMENT_DESKTOP.md section 4",
        "Phase 17 (AR-P-17)",
    ),
    "trader_lab": (
        "Process `lab`: backtest and simulation workers; returns hashed result files.",
        "LEARNING_RESEARCH.md",
        "Phase 12 (AR-P-12)",
    ),
}


def main() -> None:
    for rel, (summary, owner, phase) in PKGS.items():
        d = SRC / rel
        d.mkdir(parents=True, exist_ok=True)
        nl = chr(10)
        text = (
            chr(34) * 3 + textwrap.fill(summary, width=96) + nl + nl
            + textwrap.fill('Owner document: ' + owner + '.', width=96, subsequent_indent='    ') + nl
            + textwrap.fill('Filled in: ' + phase + '.', width=96, subsequent_indent='    ') + nl
            + 'Step 1b adds nothing here unless the phase above names Phase 1.' + nl
            + chr(34) * 3 + nl
        )
        (d / '__init__.py').write_text(text, encoding='utf-8', newline=nl)
        if '/' not in rel:
            (d / 'py.typed').write_text('', encoding='utf-8', newline=nl)
    print(len(PKGS), 'packages written')


main()
