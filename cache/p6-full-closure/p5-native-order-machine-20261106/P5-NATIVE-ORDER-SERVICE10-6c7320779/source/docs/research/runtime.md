# RT - Desktop runtime and tool-server research

> **Historical platform research:** Windows-specific findings and commands below describe the original 2026-10-08/09 investigation. They are not current runtime or deployment instructions, and their probe results are not Linux evidence. All product runtime belongs on Linux in the CCR2116 router containers; the laptop is a development, test, sync and browser client. [Rules precedence](../spec/RULES-PRECEDENCE.md) and [current architecture](../ARCHITECTURE.md) govern current platform work. This annotation makes no new claim about provider capabilities or completed deployment.


Document ID: RT. Date: 2026-10-08. Role: research analyst (runtime). Status: research input to ARCHITECTURE.md, TOOLS.md, SECURITY.md, DEPLOYMENT_DESKTOP.md. No implementation code; snippets are illustrative and under 30 lines.

Scope: MCP (spec and Python SDK), how provider CLIs start a local stdio tool server, Windows credential storage and OS-level isolation limits, embedded database, local dashboard, sleep/time/autostart on a Windows laptop, Python 3.14 package availability, Docker Desktop status. Exchange facts (Binance), provider terms of use and Ollama are out of scope and live in other research documents. `docs/research/providers.md` did not exist when this was written, so the CLI section researches the minimum itself and does NOT assess whether a provider permits unattended use.

## 0. How to read

Status tags (rule 1): `VERIFIED` = read in an official source in this session (source key `[Sxx]` resolves in section 15). `REQUIRES_VERIFICATION` = not read, only partly read, third-party, or an inference that must be tested. Third-party sources are named as such. `Design proposal` = a recommendation, not a fact. Every number marked "proposed default - to be calibrated by evidence" is a named configuration key, not a fact and not a performance claim. No profit or performance promise is made anywhere in this document.

ID scheme: MCP-nn (MCP spec facts), SDK-nn (Python SDK), CLI-nn (provider CLIs), TC-nn (tool-contract conventions), CRED-nn (credential facts), ISO-nn (isolation options), DB-nn, DASH-nn, PWR-nn (power), TIME-nn, SVC-nn (autostart), PKG-nn (Python packages), DKR-nn (Docker), RT-Dnn (decision proposals), RT-Pnn (processes), RT-Rnn (risks), VP-nn (verification plan), RV-nn (open verifications), OQ-nn (open questions).

## 1. Findings that change the design

1. The current MCP revision is `2026-07-28`. It is stateless: no `initialize` handshake, every request carries protocol version and client capabilities in `_meta`, servers must answer `server/discover`, servers cannot send requests to clients (replaced by multi round-trip results). stdio is newline-delimited JSON-RPC on a client-launched subprocess. [S01][S02][S04][S05]
2. The official Python SDK is `mcp` 2.3.0 (released 2026-10-02, Python >=3.10, classifiers up to 3.14). The server class is `MCPServer` (v1 `FastMCP` was removed). The SDK documents that the same stdio server answers both 2025-era and 2026-era clients. Which era each installed provider CLI speaks is unverified, so a per-CLI smoke test is mandatory. [S10][S11][S13][S19][S20]
3. MCP stdio servers are launched per client invocation and are stateless by design, so the resident parts (keys, Risk Engine, order state, reconciliation, database, market-data streams) cannot live in the MCP server. Design proposal: a resident Core daemon plus a thin, secret-free stdio shim per CLI run (RT-D01).
4. Under one Windows user there is no OS-level secrecy for exchange keys against any code running as that user: Credential Manager and DPAPI are scoped to the user (logon session), not to the process; the keyring library adds no isolation; Credential Guard is not entitled on Windows Pro and covers domain credentials. Claude Code does not sandbox commands on native Windows. Real separation needs a different identity (second local user, WSL2 or VM) or a harness that has no code-execution capability at all. Section 8 states what is and is not achievable.
5. SQLite in WAL mode with `synchronous=FULL` fits a single-user, single-writer desktop. Append-only enforced by triggers is tamper-resistance against mistakes only, not against anyone with write access; real tamper-evidence needs a hash chain with anchors held outside the writer's reach. SQLite must be at a version that contains the WAL-reset fix (>=3.51.3, or 3.50.7 / 3.44.6 backports). PostgreSQL gives enforceable role separation but adds a Docker engine that does not auto-start. [S80][S85][S87][S121]
6. A laptop cannot be forced to keep running: `SetThreadExecutionState` cannot stop lid-close or power-button sleep, and in Modern Standby power requests delay entry for at most 5 minutes on battery, after which desktop apps are suspended. LIVE therefore requires AC power plus a lid policy, or sleep must be treated as an outage covered by exchange-side protective orders. [S64][S68]
7. The Windows Time service was stopped on this machine and the stand-alone default is a single Microsoft peer with long poll intervals. Needs an admin install step plus an application-level clock-skew guard against exchange time. [S69]
8. Autostart: Task Scheduler at logon with `InteractiveToken` is the best fit (Codex and Antigravity keep subscription credentials in the signed-in user's profile, Claude's location is unverified; `S4U` has no network access; `DisallowStartIfOnBatteries` defaults to true). [S36][S41][S71][S72]
9. Python 3.14 wheels were verified for numpy, pywin32 and orjson; cryptography ships abi3 wheels; mcp, fastapi, uvicorn, websockets list the 3.14 classifier; `httpx` stable is stale and its successor `httpx2` (maintained by Pydantic Services) is what `mcp` 2.x depends on; keyring has no 3.14 classifier; the pandas Windows cp314 wheel list was not confirmed. [S100]-[S111]
10. Docker Desktop is free for personal use and for small businesses (fewer than 250 employees AND under USD 10M revenue); it does not start automatically after install, and its engine was not running at last check. Keep Docker optional. [S120][S121]

## 2. Decision proposals

| ID | Design proposal | Basis (fact IDs) | Alternative | Default |
|---|---|---|---|---|
| RT-D01 | Resident Core daemon (keys, Risk Engine, OMS, reconciliation, DB, dashboard) + thin stdio MCP shim started per CLI run; shim holds no secrets and no state | MCP-06, MCP-07, SDK-11, CLI-13 | Core inside the MCP server (rejected: dies with every CLI run) | adopt |
| RT-D02 | Build the shim on the official `mcp` v2 `MCPServer`, pinned to an exact version, with a per-CLI era smoke test (VP-01..03); fall back to a `mcp<2` pin or a minimal hand-written stdio loop only if a CLI fails | SDK-04, SDK-05, SDK-14 | hand-rolled protocol (higher defect risk) | adopt |
| RT-D03 | No MCP over HTTP and no SDK WebSocket transport; shim is stdio only | MCP-16, SDK-18 | Streamable HTTP on loopback | adopt |
| RT-D04 | Harness hardening in levels: L1 capability restriction (all modes); L2 separate local Windows user or L3 WSL2 required before first LIVE unless the user records an explicit risk acceptance | CRED-*, ISO-* | L1 only | adopt, user decides (OQ-01) |
| RT-D05 | Exchange secrets in Credential Manager generic credentials written with `CRED_PERSIST_LOCAL_MACHINE` via `win32cred`/ctypes, not via the `keyring` library; secrets larger than the blob limit in a DPAPI-protected file | CRED-01, CRED-03, CRED-04 | keyring default (`CRED_PERSIST_ENTERPRISE`) | adopt |
| RT-D06 | SQLite WAL, `synchronous=FULL` for order/audit DB, hash-chained audit log with external anchors, single writer inside Core | DB-01..DB-10 | PostgreSQL in Docker | adopt |
| RT-D07 | Database and logs under a non-synced local directory; backups only via `VACUUM INTO` or the backup API into a separate folder | DB-09, DB-10 | folder under a sync client | adopt |
| RT-D08 | Dashboard in the Core process: uvicorn on 127.0.0.1, Host allowlist, no CORS, Origin check, HttpOnly SameSite=Strict cookie plus CSRF header, SSE for push, step-up second factor for loosening | DASH-01..DASH-08 | WebSocket push | adopt |
| RT-D09 | Independent human-override path (dashboard + `trader-ctl` over an admin-only IPC channel) that works with the harness down; the AI channel can request PAUSE but can never RESUME, enable LIVE or change limits | spec 19, 42 | dashboard only | adopt |
| RT-D10 | Hold-awake while any position or LIVE mode is active; LIVE requires AC; mandatory resume protocol (mark state stale, resync clock, reconnect, reconcile) | PWR-01..PWR-06 | rely on user not closing the lid | adopt |
| RT-D11 | One-time consented admin step: set Windows Time to run and sync; in-app clock-skew guard against exchange time | TIME-01..TIME-05 | rely on defaults | adopt |
| RT-D12 | Task Scheduler "at log on", `InteractiveToken`, battery flags off, restart on failure, single-instance lock; after any restart start in OBSERVE with trading blocked until reconciliation succeeds | SVC-01..SVC-05 | Windows service; auto-logon | adopt |
| RT-D13 | Python install manager 3.14.x + venv + hash-pinned lock file + wheels only; `httpx2` as the one HTTP client; avoid pandas unless required | PKG-* | embeddable bundle (packaging step) | adopt |
| RT-D14 | Docker Desktop optional (PostgreSQL profile only); SQLite path must work with Docker absent | DKR-* | Docker as a hard dependency | adopt |
| RT-D15 | Each wake runs the CLI from an empty dedicated working directory with strict MCP config, built-in tools disabled, schema-constrained final output; the runner parses the CLI's init report and aborts the wake if the trader server is not connected | CLI-03..CLI-12 | default CLI context | adopt |

## 3. Runtime topology and trust zones

Process catalogue (design proposal):

| ID | Process | Identity | Secrets held | Lifetime | Notes |
|---|---|---|---|---|---|
| RT-P01 | Core daemon | user A (trusted) | exchange keys (memory only), DB write access | resident | single DB writer; hosts tool backend, Risk Engine, OMS, reconciliation, event triggers, dashboard |
| RT-P02 | `trader-ctl` | user A | none (talks to admin IPC) | on demand | independent kill/pause path |
| RT-P03 | Harness runner | harness identity | none (CLI subscription tokens live in its profile) | resident or per wake | receives a wake packet from Core, spawns exactly one CLI run, returns the decision summary |
| RT-P04 | Provider CLI (`claude`, `codex`, `agy`) | harness identity | subscription OAuth tokens (CLI-managed) | per wake | the AI; has only the MCP tools |
| RT-P05 | MCP shim | harness identity | none | per CLI run | stdio server; forwards tool calls to Core over IPC |
| RT-P06 | Local-AI client (Ollama path) | harness identity | none | per wake | uses the SDK `Client` to launch the same shim (SDK-15); Ollama facts are in another document |

```mermaid
flowchart LR
  subgraph TRUSTED["Trusted zone: Windows user A"]
    CORE["Core daemon: tool backend, Risk Engine, OMS, reconciliation, key use"]
    DASH["Dashboard: FastAPI on 127.0.0.1 (inside Core process)"]
    DB[("core.db: SQLite WAL")]
    VAULT["Credential Manager entries (exchange keys)"]
    CTL["trader-ctl: independent kill path"]
  end
  subgraph HARNESS["Harness zone: user A restricted (L1), user B (L2) or WSL2 (L3)"]
    RUNNER["Harness runner: one CLI run per wake"]
    CLI["Provider CLI: claude, codex or agy"]
    SHIM["MCP shim: stdio server, no secrets"]
  end
  EX["Binance USD-M Futures"]
  HUMAN["User browser"]
  CORE -- "wake packet via IPC" --> RUNNER
  RUNNER -- "spawn headless run" --> CLI
  CLI -- "MCP over stdio" --> SHIM
  SHIM -- "tool RPC via IPC" --> CORE
  CORE --- DB
  CORE --- VAULT
  CORE -- "TLS" --> EX
  HUMAN -- "HTTP 127.0.0.1" --> DASH
  CTL -- "admin IPC" --> CORE
```

One wake with an order (spec 13, 17, 36 at runtime level):

```mermaid
sequenceDiagram
  participant C as Core
  participant R as Harness runner
  participant L as Provider CLI
  participant S as MCP shim
  participant X as Exchange
  C->>R: wake packet (event, mode, call budget)
  R->>L: start headless run with strict MCP config
  L->>S: spawn over stdio
  L->>S: tools/list
  S-->>L: tool definitions
  L->>S: tools/call get_order_book
  S->>C: IPC request
  C-->>S: result envelope
  S-->>L: content plus structuredContent
  L->>S: tools/call place_order
  S->>C: IPC request with deadline
  C->>C: write-ahead intent, risk check
  C->>X: signed order request
  X-->>C: ack or timeout
  C-->>S: envelope with actual state or UNKNOWN_OUTCOME
  S-->>L: result
  L-->>R: final decision summary JSON
  R-->>C: audit summary
```

Why the split is forced by the protocol: the spec says servers must not rely on earlier requests for context, clients should not use a conversation as the lifetime boundary of the stdio process, and on unexpected exit the client restarts the server and in-flight requests are lost [MCP-06, MCP-07]. A server that owned order state would lose it on every CLI exit or SIGTERM (Claude Code exits with code 143 and records no result for the unfinished turn [CLI-13]).

## 4. Model Context Protocol facts (revision 2026-07-28)

| ID | Fact | Status | Source | Design consequence |
|---|---|---|---|---|
| MCP-01 | The spec site's "latest" is revision `2026-07-28`; the schema is `schema/2026-07-28`. Earlier revisions up to `2025-11-25` are called "legacy" and use an `initialize` handshake | VERIFIED | [S01][S04] | Smoke tests record the negotiated version per CLI |
| MCP-02 | Stateless protocol. Every request carries `_meta` keys `io.modelcontextprotocol/protocolVersion` (required), `.../clientCapabilities` (required), `.../clientInfo` (optional, self-reported, not for security decisions). A request missing a required key is rejected with `-32602` | VERIFIED | [S05] | Never trust `clientInfo` to identify the AI provider |
| MCP-03 | Servers MUST implement `server/discover`. Unsupported version returns error `-32022` `UnsupportedProtocolVersion` with a `supported` list. Other MCP-reserved codes: `-32020` HeaderMismatch, `-32021` MissingRequiredClientCapability | VERIFIED | [S04][S05] | Shim must not invent codes in `-32020..-32099` |
| MCP-04 | A dual-era stdio client probes `server/discover` first and falls back to `initialize` on any non-modern error. Modern client with legacy server fails; legacy client with a modern-only server fails (no fall-forward). A dual-era server serves both | VERIFIED | [S02][S04] | The shim must be dual-era because the CLIs' era is unknown (RV-01) |
| MCP-05 | stdio: client launches the server as a subprocess; one JSON-RPC message per line, no embedded newlines; server stdout carries only valid MCP messages; server stderr is free for logs and clients must not treat it as error; server MUST NOT write JSON-RPC requests to stdout | VERIFIED | [S02] | All shim logging to stderr or a file, never stdout |
| MCP-06 | Shutdown: client closes stdin, waits, then force-terminates (on Windows `TerminateProcess` or Job Objects). Servers SHOULD exit when stdin reaches EOF. If the server dies unexpectedly the client SHOULD restart it and in-flight requests are lost | VERIFIED | [S02] | Shim exits on EOF; Core never depends on shim lifetime; no order state in the shim |
| MCP-07 | Servers MUST NOT rely on prior requests for context; clients SHOULD NOT treat a task/thread/conversation as the lifetime boundary of the stdio process; cross-request state must be referenced by explicit identifiers | VERIFIED | [S05] | Tool arguments carry explicit ids (`decision_id`, `client_order_id`) |
| MCP-08 | Tool definition: `name`, optional `title`, `description`, optional `icons`, `inputSchema` (JSON Schema, default dialect 2020-12, must be an object schema, not null), optional `outputSchema`, optional `annotations`. Names SHOULD be 1-128 chars from `A-Z a-z 0-9 _ - .`, unique per server | VERIFIED | [S06] | snake_case ASCII names (TC-01) |
| MCP-09 | Results: `content` blocks (text, image, audio, resource_link, resource) and optional `structuredContent` (any JSON). A tool returning structured content SHOULD also return the serialized JSON in a text block. Result carries `resultType` (`complete` or `input_required`); absent means complete | VERIFIED | [S05][S06] | Always emit both forms (TC-02) |
| MCP-10 | Two error channels: JSON-RPC protocol errors (unknown tool, malformed request, server errors) and tool execution errors in the result with `isError: true` (API failures, validation, business logic). Clients SHOULD pass execution errors to the model, MAY pass protocol errors | VERIFIED | [S06] | Domain outcomes are normal results (TC-03) |
| MCP-11 | Servers MUST validate inputs, enforce access control, rate-limit and sanitize outputs. Clients SHOULD show inputs, apply timeouts and log usage. There SHOULD be a human in the loop able to deny tool calls | VERIFIED | [S06] | Core re-validates everything; the CLI is not a trust anchor |
| MCP-12 | Progress: only when the request carries `_meta.progressToken`; `progress` must strictly increase; server MAY send none; must stop after completion | VERIFIED | [S07] | Do not depend on progress (TC-09) |
| MCP-13 | Cancellation on stdio: client MUST send `notifications/cancelled` with `requestId`; server SHOULD stop and send no response; unknown or completed ids are ignored; both sides must tolerate the race | VERIFIED | [S02][S08] | Cancellation only abandons the wait (TC-06) |
| MCP-14 | Timeouts: implementations SHOULD set per-request timeouts and send cancel on expiry; progress may reset the clock but a maximum must always be enforced | VERIFIED | [S08] | Shim deadline must be shorter than the CLI's (TC-04) |
| MCP-15 | Authorization framework is for HTTP transports; stdio implementations SHOULD NOT follow it and take credentials from the environment | VERIFIED | [S05] | No tokens in the stdio channel; identity comes from the OS (IPC DACL) |
| MCP-16 | Streamable HTTP servers MUST validate `Origin` (403 if invalid), SHOULD bind to 127.0.0.1 not 0.0.0.0, SHOULD authenticate; otherwise DNS rebinding is possible | VERIFIED | [S09] | Avoid exposing MCP over HTTP at all (RT-D03); reused by analogy for the dashboard |
| MCP-17 | Extensions are opt-in and negotiated via capabilities. Official extensions include Tasks (async long-running ops), Skills over MCP, MCP Apps. The Python SDK does not implement Tasks yet | VERIFIED | [S01][S19] | Not used |
| MCP-18 | Server-to-client interaction (elicitation, sampling, roots) is carried as `InputRequiredResult` inside a result; servers send no requests of their own | VERIFIED | [S02][S05] | Do NOT use MCP elicitation for human approvals; approvals go through the dashboard (RT-D09) |
| MCP-19 | Implementations MUST support JSON Schema 2020-12; external `$ref` must not be auto-dereferenced | VERIFIED | [S05] | Self-contained schemas, no network `$ref` |
| MCP-20 | Tool annotations (`readOnlyHint`, etc.) are untrusted unless the server is trusted; the spec says clients MUST treat them as untrusted | VERIFIED | [S06] | Enforcement lives in Core, never in annotations (TC-10) |
| MCP-21 | `tools/list` set MUST NOT vary per connection or as a side effect of other requests; SHOULD be deterministically ordered | VERIFIED | [S06] | Static tool list; mode enforced in Core (TC-12) |

## 5. Official Python SDK facts

| ID | Fact | Status | Source | Design consequence |
|---|---|---|---|---|
| SDK-01 | PyPI package `mcp`, version 2.3.0 released 2026-10-02; Requires-Python >=3.10; classifiers Python 3.10-3.14, Development Status 5 Production/Stable, MIT. No OS classifiers | VERIFIED | [S10][S11] | Python 3.14 supported on paper |
| SDK-02 | Release list on PyPI shows 2.0.0 (2026-07-28) through 2.3.0 and also 1.30.0 (listed 2026-09-07), i.e. the v1 line still receives releases; page ordering is inconsistent | VERIFIED (as displayed) | [S10] | `mcp<2` fallback is a real option |
| SDK-03 | Described as "the official Python SDK for Model Context Protocol servers and clients"; MIT; public repo with code of conduct and security policy. The page states no support tier or maintenance commitment | VERIFIED | [S12] | Pin exact version; expect breaking changes between minors |
| SDK-04 | v2 server class is `MCPServer` (`from mcp.server import MCPServer`); `Context` from `mcp.server.mcpserver`. The v1 module `mcp.server.fastmcp` no longer exists (ModuleNotFoundError). Transport options moved from the constructor to `run()`. `MCP_*` env vars and `.env` are no longer read | VERIFIED | [S13][S20] | Write against v2 names only |
| SDK-05 | "The same streamable_http_app() and the same stdio server answer both 2025-era and 2026-era clients, with no flag". The dedicated legacy-clients page documents only the HTTP leg | VERIFIED (statement) / REQUIRES_VERIFICATION (stdio behaviour) | [S19][S27] | Test with each installed CLI (VP-01..03) |
| SDK-06 | `MCPServer` answers `server/discover` on every transport including stdio | VERIFIED | [S18] | OK |
| SDK-07 | `mcp.run()` defaults to stdio and blocks. While serving, stdout (fd 1) is moved off the wire and flushed stray stdout goes to stderr; fd 0 reads as EOF for handlers and child processes. Output written before serving starts, or buffered until interpreter exit, can still hit the wire; use `logging` | VERIFIED | [S13][S21][S23] | No `print` anywhere in the shim; import-time output forbidden |
| SDK-08 | Tools: `@mcp.tool()`; type hints generate the 2020-12 schema; pydantic validates before the function runs and returns a tool error; sync `def` tools run in a worker thread; `async def` awaited; `ToolAnnotations(read_only_hint, open_world_hint, destructive_hint, idempotent_hint)`; "hints, not security" | VERIFIED | [S14] | OK |
| SDK-09 | `ToolError` -> `isError: true`, message to the model, `structured_content` None. `MCPError` -> JSON-RPC error. Any other exception -> generic "Error executing tool <name>" with traceback logged server-side only. Returning an error string yields `is_error=False` | VERIFIED | [S17] | Domain failures cannot carry structured error codes via `ToolError` (TC-03) |
| SDK-10 | Progress via an injected `Context` parameter: `await ctx.report_progress(progress, total, message)`; no-op when the caller did not ask | VERIFIED | [S15] | Fine, optional |
| SDK-11 | Client cancel -> SDK cancels the handler task; awaiting cleanup needs `finally` and a shielded block with a time limit; sync `def` tools are not interrupted unless they poll `anyio.from_thread.check_cancelled()`; page gives no guidance for non-idempotent work. `json_response=True` / `stateless_http=True` turn cancellation off (HTTP only) | VERIFIED | [S16] | Write tools never perform the exchange call inside the cancellable handler (TC-06) |
| SDK-12 | Lifespan context is entered before the first request, shared by all requests, exited at stop | VERIFIED | [S25] | Shim lifespan opens the IPC connection lazily |
| SDK-13 | On Windows `mcp` depends on `pywin32>=311`; the SDK's client-side stdio launcher uses Job Objects so killing the server kills its children; `stdio_server` re-wraps binary buffers as UTF-8 because platform encodings of the standard handles are unreliable | VERIFIED | [S11][S22][S23] | pywin32 312 has cp314 wheels (PKG-12) |
| SDK-14 | Dependencies of 2.3.0: anyio, httpx2>=2.10.0, jsonschema>=4.20, mcp-types==2.3.0, opentelemetry-api>=1.28, pydantic>=2.12, pyjwt[crypto], python-multipart, pywin32>=311 (win32), sse-starlette>=3.0, starlette>=0.48 (Py>=3.14), typing-extensions, typing-inspection, uvicorn>=0.31.1 | VERIFIED | [S11] | The shim has a large import and supply-chain footprint; measure startup (RV-04); a minimal hand-written shim is the fallback |
| SDK-15 | The SDK client's `stdio_client` passes only an allow-listed set of environment variables by default, plus `env` merged on top; shutdown = close streams, flush window, then terminate the process tree, all shielded and bounded | VERIFIED | [S26] | Applies to our own Ollama-path client (RT-P06) |
| SDK-16 | In-process testing: `Client(mcp)` negotiates 2026-07-28 by default; `mode="legacy"` pins handshake-era behaviour; `raise_exceptions=True` for tests only | VERIFIED | [S28] | Test both modes in CI |
| SDK-17 | Async model: the SDK is built on `anyio` (a dependency); `async def` handlers are awaited and sync handlers run in worker threads; `mcp.run()` is synchronous and blocks for the server's life; the SDK's own tests run on the asyncio backend | VERIFIED | [S11][S13][S14][S28] | Core's own event loop is separate from the shim's; the shim stays thin |
| SDK-18 | A third-party vulnerability aggregator reports CVE-2026-59950: the SDK's (deprecated, non-spec) WebSocket transport accepted connections without Origin validation; the fix is opt-in (`security_settings` defaults to None) | REQUIRES_VERIFICATION (third-party: securelayer7 write-up; the feedly and osv.dev listings were not opened) | [S95] | Never use the SDK's WebSocket or unsecured HTTP transports (RT-D03); for `streamable-http`, `transport_security` exists as a `run()` parameter [S13] |

Illustrative shim skeleton (design intent only; not implementation; names are placeholders):

```python
# trader_shim.py - runs as a child of the provider CLI; holds no secrets, opens no DB
import logging, sys
from mcp.server import MCPServer
logging.basicConfig(stream=sys.stderr, level=logging.INFO)   # never print()
mcp = MCPServer("trader")

@mcp.tool()
async def get_order_status(client_order_id: str) -> dict:
    """Return the exchange-verified state of one order."""
    return await core_rpc("get_order_status", client_order_id=client_order_id)  # IPC to Core

if __name__ == "__main__":
    mcp.run()          # stdio; returns on stdin EOF
```

## 6. Provider CLIs starting a local stdio MCP server

None of the three CLIs is installed on this machine (user-decisions.md), so every row below comes from documentation, not from running the tool. Versions, flag availability and behaviour must be confirmed by the smoke tests in section 14. Cross-check with `providers.md` when it exists; this section says nothing about whether a provider's terms allow unattended use.

### 6.1 Claude Code (docs: code.claude.com)

| ID | Fact | Status | Source |
|---|---|---|---|
| CLI-01 | Add a stdio server: `claude mcp add [options] <name> -- <command> [args...]`; `--env KEY=value`; scopes `local` (default, `~/.claude.json`), `project` (`.mcp.json`), `user` | VERIFIED | [S30] |
| CLI-02 | Config entry shape `command`, `args`, `env`; `${VAR}` and `${VAR:-default}` expand; per-server `"timeout"` in ms (values under 1000 ignored) overrides `MCP_TOOL_TIMEOUT` | VERIFIED | [S30] |
| CLI-03 | `--mcp-config <files or JSON strings>` loads servers; `--strict-mcp-config` uses only those. With `-p`, Claude Code waits for pending servers before turn 1 up to `MCP_TIMEOUT` (30 s default; wait requires v2.1.221+) | VERIFIED | [S31][S32] |
| CLI-04 | Environment variables: `MCP_TIMEOUT` (startup, ms), `MCP_TOOL_TIMEOUT` (tool execution, ms; about 28 hours when unset), `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT` (default 30 min for stdio), `MAX_MCP_OUTPUT_TOKENS` (default max 25,000 tokens; warning above 10,000; text results over 50,000 characters are saved to a file) | VERIFIED | [S30] |
| CLI-05 | In `-p` mode there is no workspace-trust dialog and no per-server approval; without `--bare`, `-p` loads the working directory's hooks, `CLAUDE.md`, `.mcp.json` and `~/.claude` content | VERIFIED | [S30][S32] |
| CLI-06 | `--bare` never reads OAuth credentials or the system keychain; it needs `ANTHROPIC_API_KEY` or an API-key helper. It is therefore incompatible with the subscription requirement (UD-02) | VERIFIED | [S32] |
| CLI-07 | `--tools ""` disables all built-in tools; it does not affect MCP tools. `--disallowedTools "mcp__*"` removes every MCP tool. Allow rules: `mcp__<server>`, `mcp__<server>__*`, `mcp__<server>__<tool>`; allow-globs only after a literal `mcp__<server>__` prefix (an unanchored `mcp__*` allow is skipped) | VERIFIED | [S31][S33] |
| CLI-08 | `--permission-mode dontAsk` denies every call that would prompt except those covered by allow rules; `--permission-prompts none` (v2.1.259+) denies prompts and tells Claude not to retry | VERIFIED | [S31][S32] |
| CLI-09 | `--output-format json` returns `result`, session metadata and, with `--json-schema`, `structured_output`; `stream-json` needs `--verbose`; also `--max-turns`, `--no-session-persistence`, `--append-system-prompt(-file)`, `--model` | VERIFIED | [S31][S32] |
| CLI-10 | `--restricted` (v2.1.248+): removes command/code-running built-in tools and WebFetch unless named in `--tools`, confines file tools to working directories, loads only managed settings and `--settings`. Whether `--mcp-config` servers still load in this mode is not stated | VERIFIED (flag) / REQUIRES_VERIFICATION (MCP interplay) | [S31] |
| CLI-11 | The Bash/PowerShell sandbox runs on macOS, Linux and WSL2; on native Windows commands run unsandboxed. File tools, MCP servers and hooks run outside the sandbox on every platform | VERIFIED | [S34] |
| CLI-12 | `system/init` in `stream-json` reports `mcp_servers` (name, status) and `mcp_server_errors` (entries skipped by validation); skipped entries do not fail the run, so a driver must check these fields | VERIFIED | [S32] |
| CLI-13 | SIGTERM makes `claude -p` exit with code 143; the in-progress turn is left unfinished and no result is recorded | VERIFIED | [S32] |

### 6.2 Codex CLI (docs now at learn.chatgpt.com; the old developers.openai.com/codex URLs return HTTP 308 to it)

| ID | Fact | Status | Source |
|---|---|---|---|
| CLI-20 | Config in `~/.codex/config.toml` (project `.codex/config.toml` only for trusted projects). Table `[mcp_servers.<name>]`: `command`, `args`, `env`, `env_vars`, `cwd`, `startup_timeout_sec` (default 10), `tool_timeout_sec` (default 60), `enabled_tools`, `disabled_tools`, `required` (startup fails if the server cannot initialize). CLI: `codex mcp add <name> --env K=V -- <command>`; also `list`, `get`, `remove` | VERIFIED | [S35][S37] |
| CLI-21 | `default_tools_approval_mode` (`auto`, `prompt`, `writes`, `approve`) and per-tool `approval_mode`; `writes` prompts for tools not marked read-only. Behaviour when approval is needed under `codex exec` is not documented on that page | VERIFIED (settings) / REQUIRES_VERIFICATION (exec behaviour) | [S35] |
| CLI-22 | `codex exec`: progress to stderr, final message to stdout; `--json` JSONL events; `--output-schema <file>`; `-o` last message to file; `--ephemeral`; `--sandbox read-only` is the exec default; `--skip-git-repo-check`; `--ignore-user-config`; global `-c key=value` (repeatable) overrides a config value for the run; `--profile`; `--cd` | VERIFIED | [S36][S37] |
| CLI-23 | Automation guidance: API keys are "the right default for automation"; running as the ChatGPT account in CI is an advanced path, `~/.codex/auth.json` "contains access tokens" and must be treated like a password | VERIFIED | [S36] |
| CLI-24 | Windows sandbox (official page): `[windows] sandbox = "elevated"` (dedicated lower-privilege sandbox users, filesystem permission boundaries, firewall rules) or `"unelevated"` (restricted token derived from the current user, ACL boundaries, weaker network isolation). The page does not say whether MCP servers run inside the sandbox | VERIFIED (modes) / REQUIRES_VERIFICATION (MCP placement) | [S38] |
| CLI-25 | Account names, helper binaries and error codes of the elevated sandbox appear only in third-party blogs | REQUIRES_VERIFICATION (third-party: codex.danielvaughan.com) | [S42] |

### 6.3 Gemini CLI and Antigravity CLI

| ID | Fact | Status | Source |
|---|---|---|---|
| CLI-30 | Gemini CLI `settings.json` `mcpServers.<name>`: `command`, `args`, `env` (`$VAR` / `${VAR}`), `cwd`, `timeout` (ms, default 600000), `trust` (true bypasses all tool confirmations for that server), `includeTools`, `excludeTools`. `gemini mcp add [options] <name> <commandOrUrl> [args...]`; scopes `user` (`~/.gemini/settings.json`) and `project` (`.gemini/settings.json`, default). The page carries no deprecation notice and no non-interactive section | VERIFIED | [S39] |
| CLI-31 | Secondary sources report that Gemini CLI ended for individual users on 2026-06-18 in favour of Antigravity CLI (`agy`). Only third-party blogs were found | REQUIRES_VERIFICATION (third-party: byteiota.com, amux.io and similar) | [S43] |
| CLI-32 | Antigravity CLI MCP config: global `~/.gemini/config/mcp_config.json`, workspace `.agents/mcp_config.json`; `mcpServers` entries with `command`, `args`, `env`, `cwd`. Unconfigured MCP tools run in Ask mode; policy rules `mcp(server/tool)`, `mcp(server/*)`, `mcp(*)`; `disabledTools` withholds tools, `disabled` turns a server off | VERIFIED | [S40] |
| CLI-33 | Antigravity headless: `-p`/`--print`/`--prompt`; `--output-format text\|json\|stream-json`; `--print-timeout` (default 5 min); `--sandbox`. It uses cached credentials from a prior interactive `agy` session; an unauthenticated run exits with an authentication-required error. Tools that need approval are soft-denied (run continues, exit 0) unless allowed under `permissions.allow` in `~/.gemini/antigravity-cli/settings.json` or `--dangerously-skip-permissions` is used. MCP in headless mode is not documented | VERIFIED (flags) / REQUIRES_VERIFICATION (MCP in headless) | [S41] |

### 6.4 Illustrative invocation shapes (REQUIRES_VERIFICATION until smoke-tested)

All paths absolute; `<install_root>` is a placeholder. The shim is started with `python.exe -I` (isolated mode: ignores user site and environment-driven imports) so a planted module cannot be loaded; confirm the flag set in VP-04.

```text
# Claude Code  (no --bare: bare cannot use the subscription login)
claude -p --strict-mcp-config --mcp-config <install_root>\harness\mcp.json
  --tools "" --permission-mode dontAsk --permission-prompts none
  --allowedTools "mcp__trader__*" --no-session-persistence
  --output-format stream-json --verbose --max-turns <n>  "<wake prompt>"
# mcp.json: {"mcpServers":{"trader":{"command":"<py>\\python.exe",
#            "args":["-I","-m","trader_shim"],"env":{"TRADER_IPC":"<endpoint>"}}}}

# Codex CLI  (~/.codex/config.toml or a dedicated CODEX_HOME)
[mcp_servers.trader]
command = "<py>\\python.exe"
args = ["-I", "-m", "trader_shim"]
startup_timeout_sec = 10
tool_timeout_sec = 60          # raise only if the shim deadline (TC-04) is raised
# run: codex exec --ephemeral --sandbox read-only --json --output-schema <schema.json> "<wake prompt>"

# Antigravity CLI  (~/.gemini/config/mcp_config.json)
# {"mcpServers":{"trader":{"command":"<py>\\python.exe","args":["-I","-m","trader_shim"]}}}
# allow rule in ~/.gemini/antigravity-cli/settings.json: mcp(trader/*)
# run: agy -p "<wake prompt>" --output-format json
```

Consequences used by the design:

- Per-CLI startup budgets differ (Codex 10 s default, Claude 30 s default) and each wake pays the shim start-up cost. The shim therefore opens no database, loads no models and connects to Core lazily. Config key `runtime.shim.startup_budget_ms` = 3000, proposed default - to be calibrated by evidence (VP-04).
- Output-size handling differs (Claude spills results above 50,000 characters to a file). Keep results compact (TC-07).
- Because tool-timeout defaults differ by an order of magnitude (60 s, 600 s, effectively unbounded), the shim enforces its own deadline (TC-04) and never relies on the CLI to time out.
- Subscription tokens live in the harness identity's profile (`~/.codex/auth.json` is documented [S36]; Antigravity uses cached credentials [S41]; Claude's token location was not verified). A harness identity different from user A therefore needs its own subscription sign-ins (ISO-1).
- Unattended 24/7 use of consumer subscriptions is not covered by this document; if a provider's terms do not allow it, the spec requires that provider to be DISABLED (spec 3, 33).

## 7. Tool-contract conventions on MCP (design proposals)

| ID | Convention | Basis |
|---|---|---|
| TC-01 | Tool names: lowercase snake_case ASCII, at most 40 characters, a subset of MCP-08's allowed set (CLI-specific naming limits were not researched) | MCP-08; RV-10 |
| TC-02 | Every result carries the spec section 15 envelope twice: serialized JSON in a text block and identical `structuredContent`, with a declared `outputSchema`; some CLIs may forward only text | MCP-09; RV-09 |
| TC-03 | `isError: true` only for argument faults and infrastructure faults. Domain outcomes (`REJECTED_BY_RISK`, `MODE_BLOCKED`, `NOT_FOUND`, `EXCHANGE_DEGRADED`, `UNKNOWN_OUTCOME`) are normal results with `success: false` plus closed-enum `status` and `reason_code`, because `ToolError` carries no structured content and the AI must treat a Risk Engine rejection as a constraint, not a retryable fault | MCP-10, SDK-09 |
| TC-04 | The shim enforces its own per-call deadline below the CLI timeout. For any write tool, on deadline it returns `status: UNKNOWN_OUTCOME` with the `client_order_id` and the instruction to call `get_order_status`; it never retries (spec 17). Keys `runtime.shim.deadline_s.read` = 15 and `runtime.shim.deadline_s.write` = 30, proposed defaults - to be calibrated by evidence | CLI-20, CLI-30, MCP-14 |
| TC-05 | Idempotency: Core creates the `client_order_id` and writes the intent row (durable, `synchronous=FULL`) before any exchange call, so every later query can find the order by id. Exchange support for client-supplied ids is an exchange-research item | DB-02; RV-12 |
| TC-06 | Writes are executed by Core as detached tasks. `notifications/cancelled`, a CLI SIGTERM or a shim crash only abandons the wait; it never cancels an order submission mid-flight | MCP-13, SDK-11, CLI-13 |
| TC-07 | Result size cap `runtime.tool.max_result_chars` = 20000, proposed default - to be calibrated by evidence; paginate order-book depth, history and journal reads | CLI-04 |
| TC-08 | No secrets in results, errors or logs; exception text is scrubbed in Core (the SDK already hides non-`ToolError` exception text from the model) | SDK-09 |
| TC-09 | No behaviour depends on progress notifications | MCP-12 |
| TC-10 | Mark pure reads `read_only_hint=True` (reduces prompts, e.g. Codex `writes` mode), but treat hints as untrusted; Core enforces | MCP-20, CLI-21 |
| TC-11 | `tools/list` is static and deterministically ordered | MCP-21 |
| TC-12 | The tool set does not change with mode; mode enforcement returns `MODE_BLOCKED` from Core (a changing list would need `listChanged` subscriptions, which the shim avoids) | MCP-21 |
| TC-13 | The shim exposes no tool that can resume trading, enable LIVE, change a hard limit, touch credentials or read the dashboard secret; the AI channel may only request PAUSE | spec 19, 31, 42 |

## 8. Credential storage and OS-level isolation (Windows 11 Pro, one user)

### 8.1 Facts

| ID | Fact | Status | Source | Consequence |
|---|---|---|---|---|
| CRED-01 | Credential Manager `CRED_TYPE_GENERIC`: "stored securely but has no other significant characteristics". `CredentialBlob` max 5*512 = 2560 bytes; generic target name up to 32767 characters; comment up to 256. `Persist`: `SESSION` (not visible to other logon sessions of the same user, gone at logoff), `LOCAL_MACHINE` (visible to other logon sessions of the same user on this computer), `ENTERPRISE` (also visible to the same user's logon sessions on other computers unless roaming is off) | VERIFIED | [S50] | Use `LOCAL_MACHINE`; blob limit excludes large PEM keys |
| CRED-02 | `CredRead` reads from "the credential set associated with the logon session of the current token". The API has no per-application access control parameter | VERIFIED (text); the absence of a per-app ACL is read from the signature | [S51] | Any process holding the user's token can read the credential by name |
| CRED-03 | DPAPI `CryptProtectData`: typically only a user with the same logon credentials can decrypt, on the same computer; `CRYPTPROTECT_LOCAL_MACHINE` lets any user on the computer decrypt; an optional entropy blob must be supplied again to decrypt; a MAC guards integrity; the prompt-struct flow is deprecated and will be removed in February 2027 (pass NULL) | VERIFIED | [S52] | Per-user, not per-process; entropy stored in the same user's space adds little |
| CRED-04 | `keyring` 25.7.0 (2025-11-16): Requires-Python >=3.9, no 3.14 classifier, lists "Windows Credential Locker" as a backend, says "No analysis has been performed" on that backend's security and that on Windows and macOS behaviour is "usually degenerate". Source of its Windows backend: `win32cred` `CredRead/CredWrite/CredDelete` via `pywin32-ctypes` (preferred) or `pywin32`; every credential `CRED_TYPE_GENERIC`; default persistence `CRED_PERSIST_ENTERPRISE`; target = service name; no length checks; blob decoded as UTF-16 then UTF-8 | VERIFIED | [S54][S55] | keyring is a thin wrapper with no extra isolation and a roaming-capable default; call `win32cred` directly with `LOCAL_MACHINE` |
| CRED-05 | Credential Guard protects NTLM hashes, Kerberos TGTs and "credentials stored by applications as domain credentials" using VBS. Entitlement table: Windows Pro = No, Enterprise/Education = Yes | VERIFIED | [S53] | No help for generic app secrets on this Windows 11 Pro machine |
| CRED-06 | A process's default security descriptor comes from the creator's token; `OpenProcess` is checked against the process DACL; `PROCESS_VM_READ` permits `ReadProcessMemory`; protected processes are denied these rights. The page does not say outright that one same-user process can read another's memory | VERIFIED (mechanism) / REQUIRES_VERIFICATION (same-user read, RV-06) | [S59] | Assume a same-user, same-integrity process can read Core memory until the red-team test says otherwise |
| CRED-07 | Mandatory Integrity Control: low-integrity principals cannot write to higher-integrity objects; by default every object has only `NO_WRITE_UP`, so read-up is allowed by default. Standard users run at medium | VERIFIED | [S60] | Lowering the harness integrity level protects Core's writable objects, not its readable secrets |
| CRED-08 | Services run under LocalSystem, LocalService, NetworkService or a user account; the SCM loads the profile and does not maintain account passwords | VERIFIED | [S74] | A service is not a way to reach the interactive user's vault |

### 8.2 What is and is not achievable under one Windows user

Not achievable (stated plainly):

- Hiding the exchange keys from a process that runs as the same user and can execute arbitrary code. Credential Manager, DPAPI, `keyring`, a "hidden" file or an environment variable are all reachable with the same token (CRED-02, CRED-03, CRED-04). The same holds for reading Core's memory unless the red-team test shows otherwise (CRED-06).
- Getting an OS sandbox from Claude Code on native Windows (CLI-11); Codex's native sandbox is a separate mechanism whose relation to MCP servers is not documented (CLI-24).
- Using Windows Credential Guard on this edition (CRED-05).

Achievable:

- Remove the code-execution path from the harness (L1): no shell, no file tools, only the MCP tools. Then the AI has no way to call `CredRead`. This is a policy control enforced by the CLI's own configuration, not an OS boundary: a bug, a malicious extension or a compromised CLI binary defeats it.
- Put the harness in a different security principal (L2/L3) so that its token cannot read Core's credential set, files or memory.
- Limit the blast radius at the exchange (spec 31): trade-only key, withdrawals disabled, separate read-only and trade keys (carried-over decision), IP restriction if the exchange supports it (exchange research), and Risk Engine limits enforced inside Core.

### 8.3 Isolation options and trade-offs

| ID | Option | Mechanism | Protects | Does not protect | Cost and trade-offs | Status |
|---|---|---|---|---|---|---|
| ISO-0 | L1 capability restriction | CLI flags and policy: Claude `--tools ""` (or `--restricted`) with `--allowedTools "mcp__trader__*"`; Codex `--sandbox read-only` and approval policy; Antigravity soft-deny plus `mcp(trader/*)` allow; empty working directory | Prompt-injection-driven tool misuse; accidental file access | Compromised CLI, supply chain, flag changes between versions; no OS boundary on native Windows for Claude | None; needs per-CLI version pinning and an init-report check (CLI-12) | Flags VERIFIED; effectiveness REQUIRES_VERIFICATION (RV-06) |
| ISO-1 | L2 separate local Windows user B for the harness | Harness runner runs as B, started by Task Scheduler with B's stored credentials or by `CreateProcessWithLogonW` (needs B's password, permission on window station/desktop, the Secondary Logon service; `LOGON_WITH_PROFILE` loads B's profile) | A's Credential Manager set, DPAPI keys, profile files and Core memory (different token) | A local administrator; physical access; anything B can reach by IPC | Needs one-time admin setup; CLIs installed machine-wide or twice; the subscription sign-ins must be done as B (OAuth in B's profile); B's password must be stored by A's launcher; user-experience cost; "Log On Locally" is granted to all users on workstations | Mechanism VERIFIED [S62]; sign-in flow and default ACLs REQUIRES_VERIFICATION (RV-08) |
| ISO-2 | Restricted token for the harness (same user) | `CreateRestrictedToken`: remove privileges, deny-only SIDs, restricting SIDs (two access checks); ordinary apps can create such processes without `SeAssignPrimaryToken`; Microsoft says run restricted apps on another desktop | File/registry objects that do not grant the restricting SIDs | Whether Credential Manager (RPC) honours restricting SIDs is not documented in what was read; same-user memory read | High complexity from Python; Codex's "unelevated" sandbox is a product built this way (CLI-24) | Mechanism VERIFIED [S56]; credential behaviour REQUIRES_VERIFICATION (RV-07) |
| ISO-3 | Job Object around the harness | CPU/memory/process-count limits, UI restrictions, `KILL_ON_JOB_CLOSE` | Runaway processes; orphaned children after PAUSE/kill | Not a file, registry, credential or network boundary | Low; the SDK already uses it for stdio children (SDK-13) | VERIFIED [S58] - use for lifecycle only |
| ISO-4 | AppContainer for the harness | Package-SID isolation of files, registry, network, processes, windows; credential isolation | Strongest per-process isolation on Windows | Compatibility: Node/Bun/Python CLIs need profile access and network; loopback to local IPC is normally restricted for AppContainer (not verified here) | Very high friction; not recommended first | Isolation text VERIFIED [S57]; loopback and CLI compatibility REQUIRES_VERIFICATION (RV-07) |
| ISO-5 | L3 harness inside a WSL2 distribution | Linux CLIs in a VM; `wsl.conf` `[automount] enabled=false` (no Windows drives) and `[interop] enabled=false` (no Windows process launch); `.wslconfig` `networkingMode` NAT default or `mirrored` (Windows 11 22H2+); `localhostForwarding` default true; Claude Code's sandbox is supported on WSL2 | Windows credential set, files, memory (VM boundary) | WSL processes can still reach whatever network endpoint Core exposes; Core must authenticate callers; Windows host user can read the distro disk | Second set of CLI sign-ins; Core reachable from the VM needs a TCP endpoint with a token (named pipes are not shared); resource use (default VM memory 50% of host RAM) | Config keys VERIFIED [S63]; reachability and isolation effectiveness REQUIRES_VERIFICATION (RV-11) |
| ISO-6 | TPM-backed non-exportable signing key | Key generated in the TPM (platform crypto provider) so it cannot be copied | Key theft by copy | A same-user process can still request signatures unless per-use authorization exists; algorithm support (RSA, ECC P-256 vs Ed25519) and the exchange's accepted key types are unverified | Future hardening only | Not researched - REQUIRES_VERIFICATION (RV-21) |
| ISO-7 | Windows Sandbox or full VM | Throw-away VM or Hyper-V guest | Strong | Not researched | Heavy | Not assessed |

### 8.4 Layered posture (design proposal RT-D04)

| Level | Content | When |
|---|---|---|
| L0 (always) | Withdrawals disabled, trade-only and read-only keys separate, keys loaded into Core memory only, never logged, Risk Engine and hard limits inside Core, kill switch independent of the AI | all modes |
| L1 | ISO-0 plus ISO-3 plus empty per-wake working directory plus `python -I` shim plus init-report check | OBSERVE, PAPER, SHADOW |
| L2 or L3 | ISO-1 or ISO-5, with the red-team tests VP-09 passing | required before the first LIVE enable, unless the user records an explicit risk acceptance (loosening, second factor) |

### 8.5 Secret handling inside Core (design proposals)

- Exchange keys: Credential Manager generic credentials written by the first-run setup, `CRED_PERSIST_LOCAL_MACHINE`, target names namespaced (for example `trader/binance/readonly`, `trader/binance/trade`); secrets longer than the blob limit (for example large PEM keys) in a DPAPI-protected file with entropy. The user enters the secrets in a local setup window or dashboard form; they are never typed into a chat, a prompt, an environment variable passed to the CLI, or a repository (carried-over decision).
- The read-only key serves the data path; the trade key is used only by the execution module. They share a process, so this is hygiene, not isolation.
- Dashboard secrets (session signing key, TOTP seed) live in the same store.
- Core scrubs known secret patterns from logs and tool results (TC-08) and refuses to start a wake if the harness environment contains a variable whose name matches a secret pattern.

### 8.6 IPC between shim and Core (design proposal; decision deferred to SECURITY.md)

| Option | Property | Note |
|---|---|---|
| Named pipe with an explicit DACL naming only the harness SID (and Core's) | Strongest local option; caller identity comes from the OS (MCP-15: stdio takes identity from the environment) | The default DACL of a named pipe grants read access to Everyone [S61], so an explicit descriptor is mandatory; creation from Python via pywin32 and the remote-client flag are REQUIRES_VERIFICATION (RV-11) |
| Loopback TCP with a bearer token | Works from WSL2 (L3) and from another user (L2); any local user can connect, so the token is the only gate | The token is readable by the harness identity by necessity; scope it to the tool RPC allow-list |
| `multiprocessing.connection` over `AF_PIPE` with an authkey | Standard library | Pipe DACL control unverified |

Authority separation rule (spec 19, 42): the tool RPC channel exposes only the tool allow-list. PAUSE can be requested over it; RESUME, mode changes, limit changes, credential operations and kill-switch release exist only on the admin channel used by the dashboard and `trader-ctl`.

## 9. Embedded database

### 9.1 Facts

| ID | Fact | Status | Source | Consequence |
|---|---|---|---|---|
| DB-01 | WAL: readers do not block the writer and the writer does not block readers; only one writer at a time; `journal_mode=WAL` is persistent; all processes must be on the same host; does not work over network filesystems | VERIFIED | [S80] | Single writer inside Core; local disk only |
| DB-02 | `synchronous=FULL` in WAL is durable (ACID). `NORMAL` keeps the database consistent but a committed transaction may roll back after power loss or a hard reset. `EXTRA` equals `FULL` in WAL. `OFF` can corrupt on OS crash or power loss | VERIFIED | [S80][S81] | Order intents and audit rows use `FULL` (laptop battery death is plausible); rebuildable market data may use `NORMAL` |
| DB-03 | Automatic checkpoint at 1000 pages by default, tunable or disable-able via `wal_autocheckpoint`; a failed sync during a checkpoint is the main way WAL can corrupt; checkpoint infrequently | VERIFIED | [S80][S85] | Leave default; never `synchronous=OFF` |
| DB-04 | WAL-reset bug: affects databases in WAL mode with two or more connections to the same file (versions 3.7.0 to 3.51.2); fixed in 3.51.3 with backports 3.44.6 and 3.50.7 | VERIFIED | [S80][S85] | Preflight asserts `sqlite3.sqlite_version` is a fixed release; use one connection for writes. Bundled version of Python 3.14.x on Windows: RV-13 |
| DB-05 | `RAISE(ABORT, msg)` inside a `BEFORE UPDATE`/`BEFORE DELETE` trigger aborts the statement with `SQLITE_CONSTRAINT`; triggers are removed with `DROP TRIGGER` or by dropping the table; since 3.47.0 the message may be an expression | VERIFIED | [S82] | Triggers stop mistakes, not a writer who drops them |
| DB-06 | `SQLITE_DBCONFIG_DEFENSIVE` disables `writable_schema`, `journal_mode=OFF` and shadow-table writes; `SQLITE_DBCONFIG_TRUSTED_SCHEMA` off restricts functions used in triggers and views. Neither prevents `DROP TRIGGER` | VERIFIED | [S83] | Turn DEFENSIVE on and TRUSTED_SCHEMA off for the Core connection; Python exposure of these settings in 3.14: RV-14 |
| DB-07 | `sqlite3_set_authorizer` is per connection, runs at prepare time, `SQLITE_DENY` rejects the statement, only one authorizer per connection | VERIFIED | [S84] | Core's own connection can forbid `DROP`/`UPDATE`/`DELETE` on audit tables; binds only connections that install it |
| DB-08 | `STRICT` tables exist since SQLite 3.37.0 (types `INT`, `INTEGER`, `REAL`, `TEXT`, `BLOB`, `ANY`); foreign keys are OFF by default per connection and the pragma is a no-op inside a transaction | VERIFIED | [S86][S81] | Use STRICT; enable foreign keys on every connection before any transaction |
| DB-09 | Copying a live database file can capture mixed old and new content; use the backup API, `VACUUM INTO` or `sqlite3_rsync`; keep `-wal` with the database; deleting a hot journal breaks recovery; network filesystems and NFS locking are a corruption source | VERIFIED | [S85] | Backups only through Core; database on a local non-synced path (the page does not discuss cloud-sync clients specifically) |
| DB-10 | Consumer storage may misreport sync completion; USB sticks are especially unreliable | VERIFIED | [S85] | Database on the internal SSD, not removable media |
| DB-11 | PostgreSQL 18.6 is the current documented release. `UPDATE`, `DELETE`, `TRUNCATE` are separate privileges; owners can revoke their own privileges and can always re-grant them; the docs advise issuing the `REVOKE` in the same transaction that creates the object | VERIFIED | [S87] | Role split (migration owner vs runtime role with INSERT/SELECT only) makes append-only enforceable against the runtime role |

### 9.2 Design proposals

- Files: `core.db` (orders, fills, positions, risk state, decisions, journal, memory, audit; `synchronous=FULL`) and `market.db` (candles, order-book snapshots, funding/OI series; rebuildable; `synchronous=NORMAL`). Location: `%LOCALAPPDATA%\<app>\data`, not in Documents/Desktop/OneDrive. Key `runtime.db.busy_timeout_ms` = 5000 and `runtime.db.wal_autocheckpoint_pages` = 1000, proposed defaults - to be calibrated by evidence.
- Concurrency: Core is the only writer (a single writer task/actor). The dashboard runs in the Core process. The shim never opens a database. Any maintenance tool opens read-only or only while Core is stopped.
- Append-only audit trail (spec 11, 27, 44): hash chain plus triggers plus authorizer plus anchors.

```sql
-- illustrative: tamper-evident audit table
CREATE TABLE audit_log (
  seq INTEGER PRIMARY KEY, ts_utc_ns INTEGER NOT NULL, kind TEXT NOT NULL,
  actor TEXT NOT NULL, payload TEXT NOT NULL,       -- canonical JSON
  prev_hash BLOB NOT NULL, row_hash BLOB NOT NULL   -- sha256(prev_hash || payload_bytes)
) STRICT;
CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit_log
  BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit_log
  BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
```

| Layer | Defends against | Does not defend against |
|---|---|---|
| Triggers + authorizer on Core's connection | Bugs, accidental UPDATE/DELETE, any code path inside Core | A process that opens the file with its own connection |
| Hash chain (`row_hash = SHA-256(prev_hash \|\| canonical payload)`) | Undetected edits or deletions inside the chain | Rewriting the whole chain from some point |
| Anchors: periodically copy the head hash outside the writer's reach (user notification, a file under different ACL, user's phone or mail); key `runtime.audit.anchor_interval_min` = 60, proposed default - to be calibrated by evidence | Whole-chain rewrite after the last anchor | Compromise of the anchor store |
| Startup check of the chain tail since the last anchor; periodic full verification | Silent drift | - |
| Different-identity writer (L2/L3) | A harness-identity process editing the file | A local administrator |

Canonical serialization for hashing (sorted keys, no whitespace, UTF-8) is a design choice; whether to follow RFC 8785 JCS is REQUIRES_VERIFICATION (not read).

### 9.3 SQLite WAL versus PostgreSQL in Docker Desktop

| Criterion | SQLite WAL (native) | PostgreSQL 18 in Docker Desktop |
|---|---|---|
| Setup | Part of Python; nothing to run | Docker Desktop must be installed, started and healthy; it "does not start automatically after installation" [S121]; engine was not running at last check |
| Durability | FULL = durable (DB-02) | Server-side WAL; configuration not researched |
| Concurrency | One writer, many readers (enough for one trader) | Many writers |
| Append-only enforcement | Convention only (DB-05..07) | Role privileges: runtime role without UPDATE/DELETE (DB-11) |
| Tamper-evidence | Hash chain + anchors | Same hash chain still needed against the owner role |
| Same-user isolation | None | None in practice: a user in the Docker group can reach the container; data lives in a WSL2 VHDX |
| Failure modes | Corruption paths in DB-03/04/09/10 | Engine down, WSL2 VM memory (default 50% of host RAM [S63]), upgrades, license (DKR-01) |
| Backup | `VACUUM INTO` / backup API | `pg_dump` (not researched) |
| Fit to spec 22 | Native runtime | Allowed ("Docker Desktop or native runtime") |

Recommendation: SQLite WAL now behind a repository interface; PostgreSQL only if a concrete need appears (multi-process writers, enforceable role separation). User decision OQ-05.

## 10. Local dashboard (spec 43) and human override (spec 42)

### 10.1 Facts

| ID | Fact | Status | Source |
|---|---|---|---|
| DASH-01 | Starlette `TrustedHostMiddleware(allowed_hosts=[...])` answers 400 for any other Host; IPv6 is written `"[::1]"`; `["*"]` or omission allows any host | VERIFIED | [S91] |
| DASH-02 | `CORSMiddleware` defaults: `allow_methods=['GET']`, `allow_credentials=False`; with credentials the wildcard lists are not allowed; `allow_private_network` defaults to False | VERIFIED | [S91] |
| DASH-03 | `SessionMiddleware`: cookie always `HttpOnly`; `same_site` default `'lax'`; `https_only` default False (adds `Secure`); default lifetime two weeks | VERIFIED | [S91] |
| DASH-04 | OWASP CSRF guidance: framework protection first; synchronizer token (stateful) or signed double-submit cookie (stateless); custom request header on AJAX; `Sec-Fetch-Site` with Origin/Referer fallback; compare the full Origin and reject missing or `null`; SameSite only as defence in depth (`Lax` still sends on top-level GET, so no state change on GET); reject simple content types; require re-authentication for sensitive actions; login CSRF exists | VERIFIED | [S90] |
| DASH-05 | MCP spec rule for local HTTP servers: validate `Origin` (403), bind to 127.0.0.1 not 0.0.0.0, authenticate all connections; otherwise DNS rebinding lets remote sites reach local servers | VERIFIED (about MCP endpoints; applied here by analogy) | [S09] |
| DASH-06 | FastAPI's WebSocket page shows cookie or query-token dependencies and says nothing about Origin checks; CWE-1385 (missing Origin validation in WebSockets) is the known failure class; a third-party advisory reports it in the MCP SDK's WebSocket transport | VERIFIED (FastAPI page content) / REQUIRES_VERIFICATION (Starlette default behaviour, third-party advisory) | [S92][S95] |
| DASH-07 | `http://localhost` and `http://127.0.0.1` are "potentially trustworthy" origins (secure contexts). WebAuthn is available only in secure contexts. How the RP ID behaves for `localhost` is not stated on the page | VERIFIED (secure context) / REQUIRES_VERIFICATION (RP ID) | [S93][S94] |
| DASH-08 | `uvicorn` 0.54.0 (2026-09-25), Python >=3.10, 3.14 classifier; the `standard` extra adds uvloop, httptools, websockets, watchfiles, python-dotenv, PyYAML. Windows suitability of those extras is not stated | VERIFIED (version) / REQUIRES_VERIFICATION (Windows extras) | [S101] |

### 10.2 Design proposals (RT-D08, RT-D09)

Network surface:
- Bind `127.0.0.1` only (add `[::1]` only if needed). `TrustedHostMiddleware` allow-list `127.0.0.1`, `localhost` (defeats DNS rebinding by Host). No `CORSMiddleware` at all: same-origin only.
- Install plain `uvicorn` plus `websockets` explicitly if ever needed, not `uvicorn[standard]` (uvloop on Windows is unverified, RV-15).
- Front-end: static HTML/JS served by the same ASGI app; no CDN or third-party assets (works offline, no third-party requests, smaller attack surface).
- Live updates by Server-Sent Events (GET, same-origin; a cross-site page cannot read the stream by the browser's same-origin rule - general web behaviour, REQUIRES_VERIFICATION in VP-10). If WebSocket is ever used: check `Origin` against the allow-list before `accept()`.

Authentication options:

| Option | How | Verdict |
|---|---|---|
| A. Launch token to cookie | Core generates a 256-bit random token at start (`runtime.dash.token_bytes` = 32, proposed default - to be calibrated by evidence), stores it in a file readable only by user A; `trader-ctl open` launches `http://127.0.0.1:<port>/login#<token>`; the page script POSTs it (custom header) and the server sets an `HttpOnly; SameSite=Strict` cookie; token is single use; the URL fragment is not sent to the server or in Referer (standard browser behaviour, VP-10) | Recommended default |
| B. User passphrase | scrypt/argon2 hash held in Core; works without a launcher; adds a secret the user must manage | Optional addition |
| C. Windows-integrated auth (Negotiate/NTLM) | Not offered by uvicorn out of the box (not verified) | Not recommended |
| D. Passkey / Windows Hello (WebAuthn) | Secure context OK on localhost (DASH-07); RP ID `localhost` unverified | Later, for step-up |
| E. TOTP | Seed in Credential Manager; code entered in dashboard | Default step-up factor |

CSRF and request hygiene (apply all): `Origin` must equal the dashboard origin on every state-changing request, otherwise 403; require `Sec-Fetch-Site: same-origin` where present; custom header `X-Trader-CSRF` carrying a per-session token; JSON only (reject form and `text/plain` content types); no state change on GET; cookie `HttpOnly; SameSite=Strict`; idle timeout `runtime.dash.session_idle_timeout_min` = 30, proposed default - to be calibrated by evidence.

Step-up (carried-over decision): tighten = one confirmation; loosen = second factor. Key `runtime.dash.stepup_validity_s` = 120, proposed default - to be calibrated by evidence. Loosening actions (raise a limit, enable LIVE, accept L1 risk, re-enable a disabled provider) always require the second factor and are written to the audit log with before/after values.

Untrusted content: AI summaries, news and exchange strings are untrusted text; render with `textContent` (never `innerHTML`), serve a restrictive Content-Security-Policy. Reason: the dashboard displays model output (XSS vector).

Human override (spec 42): PAUSE, RESUME, CLOSE ALL, CANCEL ORDERS, KILL SWITCH are handled by Core, not by the harness, and must work with the harness down. Two independent paths: the dashboard and `trader-ctl` over the admin IPC channel (user A only). The exchange's own web/app remains the last-resort manual path and is documented in the runbook. Kill-switch semantics follow the carried-over decision (cancel entry orders, keep protective orders, close only positions that cannot be verified as protected).

## 11. Windows laptop operation: sleep, time, autostart

### 11.1 Preventing sleep

| ID | Fact | Status | Source |
|---|---|---|---|
| PWR-01 | `SetThreadExecutionState`: `ES_CONTINUOUS` keeps the state until the next call that clears it; `ES_SYSTEM_REQUIRED` forces the working state by resetting the idle timer; without `ES_CONTINUOUS` it only resets the idle timer once; `ES_AWAYMODE_REQUIRED` is for media applications and discouraged on portables; `ES_USER_PRESENT` is unsupported (call fails). It "cannot be used to prevent the user from putting the computer to sleep" (lid close, power button) | VERIFIED | [S64] |
| PWR-02 | `PowerCreateRequest` creates a power request object (close the handle when finished); `PowerSetRequest` sets the request type (page not read) | VERIFIED (create) / REQUIRES_VERIFICATION (set, types) | [S65] |
| PWR-03 | `powercfg /requests` lists application and driver power requests; `/requestsoverride [process\|service\|driver name Display\|System\|Awaymode]` overrides a request; `/a` reports available sleep states; `/lastwake`, `/waketimers`, `/sleepstudy`; `/change standby-timeout-ac <minutes>`; `/setacvalueindex <scheme> <subgroup> <setting> <index>` with names from `/aliases`; `/systemsleepdiagnostics` and `/systempowerreport` need an elevated prompt | VERIFIED | [S66] |
| PWR-04 | Modern Standby starts when the display turns off (power button, lid close, idle, Sleep). Power requests block the entry phase indefinitely on AC and for up to 5 minutes on battery. The Desktop Activity Moderator then suspends desktop applications, and "Windows prevents desktop applications from running during any part of modern standby after completing the DAM phase". Session-0 services are throttled to no more than one second of activity per 30 seconds (24H2: more services may be suspended) | VERIFIED | [S67][S68] |
| PWR-05 | Whether this laptop uses Modern Standby (S0 low-power idle) or S3; the lid-action setting alias names; whether a `SetThreadExecutionState` request is bound to the calling thread and shown by `powercfg /requests`; the notification API for suspend/resume (a web-search snippet of a Microsoft Learn page names `PowerRegisterSuspendResumeNotification`, page not read) | REQUIRES_VERIFICATION | - |

What this means (design proposal RT-D10):

| Scenario (laptop) | Core runs? | Basis | Policy |
|---|---|---|---|
| AC, lid open, hold-awake request active | Yes | PWR-01 | Normal |
| AC, lid closed, lid action set to "do nothing" on AC | Expected yes (RV-16) | PWR-04: requests hold off Modern Standby entry on AC | Allowed only after VP-05 passes on this machine |
| AC, lid closed, default lid action (sleep) | No: user-initiated sleep cannot be blocked | PWR-01 | Treated as outage |
| Battery, lid open | Yes while requests are held; if the display turns off, entry is held at most 5 min, then desktop apps are suspended | PWR-04 | LIVE: loss of AC raises `POWER_ON_BATTERY` and blocks new entries (key `runtime.power.live_requires_ac` = true, proposed default) |
| Battery, lid closed / sleep / hibernate | No | PWR-01, PWR-04 | Treated as outage |

Outage handling is the safety case: protective orders live on the exchange (spec 18), and every wake-up from an outage runs the resume protocol before any new action: mark all cached state stale, re-check clock, reconnect streams, reconcile orders/positions/protection with the exchange, then re-arm triggers (spec 14, 16). Detect gaps by comparing wall-clock and monotonic deltas (key `runtime.power.gap_detect_s` = 30, proposed default - to be calibrated by evidence). A Microsoft Learn search snippet also states that timers can drift from wall-clock time after resume (not fetched; REQUIRES_VERIFICATION).

Changing power settings (lid action, timeouts) modifies system settings. The designed software may offer it as a guided, reversible, logged step that the user approves; the assistant that writes these documents never performs it.

Python on Windows [S76]: default event loop is `ProactorEventLoop`; `loop.add_signal_handler` is not supported; monotonic clock resolution is usually about 15.6 ms (best case 0.5 ms). Consequences: graceful shutdown uses `signal.signal` (SIGINT/SIGBREAK), stdin EOF for the shim and the admin channel for Core; ordering and latency evidence uses exchange timestamps, not local clock resolution.

### 11.2 Time synchronisation

| ID | Fact | Status | Source |
|---|---|---|---|
| TIME-01 | `w32tm` needs membership in the local Administrators group. Useful forms: `/query /status`, `/query /configuration`, `/query /source`, `/resync`, `/config /manualpeerlist:"a b" /syncfromflags:manual /update`, `/stripchart /computer:<peer> /samples:<n> /dataonly` | VERIFIED | [S69] |
| TIME-02 | Stand-alone client defaults on that page: `Type` NTP; `NtpServer` `time.windows.com,0x1` (policy default `time.windows.com,0x9`); `MinPollInterval` 10 and `MaxPollInterval` 15 (log2 seconds, i.e. 1024 s to 32768 s); `SpecialPollInterval` 604,800 s, bounded by Min/MaxPollInterval since build 1703; `MaxAllowedPhaseOffset` 1 s; `MaxPos/NegPhaseCorrection` 54,000 s. The page's one-millisecond accuracy statement is about domain environments | VERIFIED | [S69] |
| TIME-03 | Machine fact: the Windows Time service was stopped. Its start type, the effective poll interval and the real offset on this laptop are unknown | REQUIRES_VERIFICATION (RV-17) | user-decisions.md |

Design proposals:
- One-time consented admin step in the installer: make `W32Time` start automatically, set two or more peers, run `w32tm /resync`, record `w32tm /query /status` in the audit log. Microsoft advises three or more peers when more than one is configured, and the `UseAsFallbackOnly` flag when only two are [S69].
- Application-level guard (independent of W32Time): compare local UTC with the exchange server time before every write and every `runtime.time.skew_check_interval_s` = 60. If the absolute skew exceeds `runtime.time.max_skew_ms` = 500, raise the NO-TRADE condition "bad market data / exchange degraded" (spec 41) and block new entries. Both values are proposed defaults - to be calibrated by evidence. Exchange-side timestamp tolerance rules (such as `recvWindow`) are exchange research (RV-12).
- Store `ts_utc_ns` and a monotonic reading with every record; never local time.

### 11.3 Running in the background at logon

| ID | Fact | Status | Source |
|---|---|---|---|
| SVC-01 | Task Scheduler triggers include "when a user logs on" and "when the system is booted". `LogonType` values: `S4U` (no password stored; "no access to the network or encrypted files"), `Password`, `InteractiveToken` (user must already be logged on; runs only in an existing interactive session) | VERIFIED | [S70][S71] |
| SVC-02 | `DisallowStartIfOnBatteries` defaults to True. `RestartOnFailure` needs both `Interval` and `Count` (`Count` is an unsigned byte) | VERIFIED | [S72][S73] |
| SVC-03 | A service runs under a configured account (LocalSystem, LocalService, NetworkService or a user account); the SCM loads the profile; user-account services need a stored password. In Modern Standby session-0 services are throttled (PWR-04) | VERIFIED | [S74][S68] |
| SVC-04 | Provider CLIs keep subscription tokens in the interactive user's profile (`~/.codex/auth.json` is documented [S36]; Antigravity "cached credentials" [S41]; Claude's location not verified) | VERIFIED (Codex, Antigravity) / REQUIRES_VERIFICATION (Claude) | [S36][S41] |
| SVC-05 | Other defaults (`StopIfGoingOnBatteries`, `ExecutionTimeLimit`, `MultipleInstancesPolicy`), and whether DPAPI and Credential Manager are usable under `S4U` | REQUIRES_VERIFICATION (RV-18) | - |

Design proposal (RT-D12):

| Setting | Value | Reason |
|---|---|---|
| Trigger | At log on of user A | CLIs and tokens are per user (SVC-04) |
| Logon type | `InteractiveToken` | `S4U` has no network or encrypted-file access; `Password` stores the account password |
| `DisallowStartIfOnBatteries` | false | Default true would block start on battery (SVC-02) |
| `StopIfGoingOnBatteries` | false (default unverified) | Same |
| Restart on failure | `runtime.restart.interval_s` = 60, `runtime.restart.count` = 3, proposed defaults - to be calibrated by evidence; after exhaustion Core stays down and the user is notified | Crash loops must not hammer the exchange |
| Instances | one; Core also takes a named mutex / lock file | Two Cores would double-trade |
| Executable | the venv's `pythonw.exe` (no console window; the Python docs list windowed variants [S75]) | Background app |
| After any start | mode = OBSERVE, entries blocked until preflight and reconciliation pass; previously LIVE does not auto-resume (spec 21) | Safety |
| Windows service | not used for the harness; optional later for Core only | A service has its own account and logon session, so by default it does not see the interactive user's credential set or CLI tokens (CRED-02, CRED-08, SVC-04; inference) |
| Auto-logon after reboot | not recommended by default (it stores a password); without it Core does not run after a reboot until the user logs on | Exchange-side protective orders are the safety net (OQ-08) |

Startup sequence (design proposal):

```mermaid
flowchart TD
  A["User logon"] --> B["Task Scheduler starts Core (InteractiveToken)"]
  B --> C["Single-instance lock"]
  C --> D["Preflight: SQLite version, DB integrity, audit chain tail"]
  D --> E["Preflight: clock skew, power state, network"]
  E --> F["Load keys into memory, exchange reachable?"]
  F --> G["Reconcile with exchange: orders, positions, protection"]
  G -->|"mismatch"| P["PAUSED: trading blocked until resolved"]
  G -->|"consistent"| H["Mode = OBSERVE (LIVE needs manual enable)"]
  H --> I["Dashboard up, event triggers armed"]
  I --> J["Hold-awake request active"]
```

## 12. Python 3.14 availability of the planned stack

Read from PyPI and python.org on 2026-10-08; versions move. "Planned stack" is an assumption: `mcp`, `pydantic`, `fastapi`/`starlette`, `uvicorn`, `httpx2`, `websockets`, `orjson` (optional), `numpy` (optional), `pywin32`, `cryptography` (needed for Ed25519 or RSA signing if the exchange research selects them; HMAC needs only the standard library), `keyring` (not recommended). Exchange client libraries, indicator libraries, Ollama client and test tooling were not assessed.

| ID | Package | Version (date) | Python 3.14 evidence | Windows wheel evidence | Status | Source |
|---|---|---|---|---|---|---|
| PKG-01 | Python itself | machine has 3.14.6; the asyncio docs page is labelled 3.14.8 [S76] | - | Python install manager (MSIX from Microsoft Store or python.org) is recommended; the traditional installer is deprecated since 3.14 and will not be produced for 3.16+; `py -V:3.14`; embeddable package via `py install 3.14-embed --target=<dir>` (no pip) | VERIFIED | [S75] |
| PKG-02 | mcp | 2.3.0 (2026-10-02) | classifier 3.14, Requires-Python >=3.10 | depends on pywin32>=311 (win32), httpx2, pydantic>=2.12 | VERIFIED | [S10][S11] |
| PKG-03 | pydantic | 2.14.0 (project page changelog heading dated 2026-10-08). PIN MOVED 2026-10-09 per D2: the locked pin is 2.13.5, the newest release at least 3 days old (this row records what the page showed on 2026-10-08; the pin is DEPLOYMENT_DESKTOP section 2) | release notes: initial 3.14 support in 2.12; 2.14 adds 3.15; classifier list not seen | wheel tags not seen (the JSON exceeded the fetch size limit) | VERIFIED (notes) / REQUIRES_VERIFICATION (wheels) | [S106] |
| PKG-04 | fastapi | 0.143.0 (as listed on 2026-10-08). PIN MOVED 2026-10-09 per D2: the locked pin is 0.142.2, the newest release at least 3 days old | classifier 3.14, Requires-Python >=3.10 | not checked | VERIFIED (classifier) | [S100] |
| PKG-05 | starlette | >=0.48.0 required by mcp for Python >=3.14 | via mcp metadata | pure Python (not checked) | VERIFIED (constraint) | [S11] |
| PKG-06 | uvicorn | 0.54.0 (2026-09-25) | classifier 3.14, Requires-Python >=3.10 | pure Python base; `standard` extra pulls uvloop etc. | VERIFIED | [S101] |
| PKG-07 | websockets | 17.2 (2026-10-03) | classifier 3.14, Requires-Python >=3.11 | not checked | VERIFIED (classifier) | [S107] |
| PKG-08 | httpx | 0.28.1 (2024-12-06) stable; 1.0.dev pre-releases to 2026-08-31 | classifiers only up to 3.12 | pure Python | VERIFIED | [S108] |
| PKG-09 | httpx2 | 2.13.1 (2026-09-23) | classifier 3.14 (and 3.15), Requires-Python >=3.10 | pure Python (not checked) | VERIFIED. Continues httpx; maintainer Pydantic Services; required by `mcp` 2.x | [S109] |
| PKG-10 | numpy | 2.5.3 (2026-09-06) | Requires-Python >=3.12; classifier 3.14 | `numpy-2.5.3-cp314-cp314-win_amd64.whl` and `cp314t` listed | VERIFIED | [S102] |
| PKG-11 | pandas | 3.0.6 (2026-09-17) | classifier 3.14, Requires-Python >=3.11 | cp311/cp312 win_amd64 seen; cp314 win_amd64 not confirmed (list truncated) | REQUIRES_VERIFICATION (optional dependency) | [S103] |
| PKG-12 | pywin32 | 312 (2026-06-04) | classifier 3.14, Requires-Python >=3.9 | `cp314-cp314-win32`, `win_amd64`, `win_arm64` wheels listed | VERIFIED | [S104] |
| PKG-13 | cryptography | 50.0.2 (2026-09-30) | classifier 3.14 | `cp311-abi3-win_amd64` (a stable-ABI wheel, installable on 3.14 by tag semantics - inference), `cp314-cp314t-win_amd64`, `cp315-abi3.abi3t` | VERIFIED (tags) / REQUIRES_VERIFICATION (install on 3.14, VP-08) | [S105] |
| PKG-14 | orjson | 3.13.0 (2026-10-07) | page: supports CPython 3.10-3.15 | page: Windows amd64 wheels, cp314 listed | VERIFIED | [S110] |
| PKG-15 | keyring | 25.7.0 (2025-11-16) | no 3.14 classifier; Requires-Python >=3.9 | pure Python; Windows backend needs pywin32(-ctypes) | VERIFIED; not recommended (CRED-04) | [S54] |
| PKG-16 | pywin32-ctypes | 0.2.3 (2024-08-14) | classifiers only to 3.11 | not checked | VERIFIED (classifiers); runtime on 3.14 REQUIRES_VERIFICATION | [S111] |

Design proposals (RT-D13): hash-pinned lock file; install with wheels only (`--only-binary=:all:`; flag spelling to be confirmed in VP-08) so a missing cp314 wheel fails loudly instead of compiling; keep pandas out of the core path unless a concrete need appears; use `httpx2` as the only HTTP client; call `win32cred` through pywin32 rather than adding `keyring`; run the shim with the same pinned environment but a separate, smaller dependency set if import time (RV-04) is too high.

## 13. Docker Desktop status and licensing

| ID | Fact | Status | Source |
|---|---|---|---|
| DKR-01 | Free for personal use, education, non-commercial open source and small businesses ("fewer than 250 employees AND less than $10 million in annual revenue"); paid subscription for professional use in larger organisations and government. The page carries no date or version. Docker Engine's open-source licensing is stated as unchanged. This is not legal advice | VERIFIED | [S120] |
| DKR-02 | Windows requirements: WSL2 backend needs Windows 10 22H2 (19045) or Windows 11 23H2 (22631) or later in Pro, Enterprise or Education; WSL 2.1.5+; 64-bit CPU with SLAT, 8 GB RAM, virtualization enabled in firmware; Home edition supports Linux containers only. "Docker Desktop does not start automatically after installation" | VERIFIED | [S121] |
| DKR-03 | Machine: Docker Desktop 29.8.1 installed, engine not running at last check; Windows 11 Pro 10.0.26300, 31.7 GiB RAM | machine fact (user-decisions.md) | - |
| DKR-04 | WSL2 VM defaults: memory 50% of Windows RAM (about 15.9 GiB here, my arithmetic), `vmIdleTimeout` 60000 ms, `instanceIdleTimeout` 15000 ms | VERIFIED | [S63] |
| DKR-05 | Whether Docker Desktop is set to launch at login on this machine, and whether the user's use is within the free tier | REQUIRES_VERIFICATION (RV-20) | - |

Design proposal (RT-D14): native runtime is the default and must work with Docker absent or stopped; Docker is optional for a PostgreSQL profile or a future isolated service; the preflight reports "Docker engine down" as informational unless the PostgreSQL profile is selected.

## 14. Risks and verification plan

### 14.1 Risks

| ID | Risk | Effect | Mitigation | Check |
|---|---|---|---|---|
| RT-R01 | A CLI speaks a different MCP era than the shim serves, or the stdio dual-era claim (SDK-05) fails | Server not connected; wake cannot act (safe failure: AI stays blind) | Dual-era SDK; init-report check (CLI-12); exact version pin; `mcp<2` or minimal-shim fallback | VP-01..03, VP-14 |
| RT-R02 | CLI flags and defaults drift (several flags need minimum versions such as v2.1.221, v2.1.248, v2.1.259; Codex docs moved domains) | Wake runs with wider tool access or fails | Pin CLI versions; re-run smoke tests on update; refuse a wake whose init report differs from the expected tool and server set | VP-01..03 |
| RT-R03 | Shim cold start (Python, pydantic, SDK imports, antivirus scan) exceeds CLI startup budgets (Codex 10 s default) | Intermittent "server failed to start" | Lazy IPC; measure; smaller shim dependency set or hand-written minimal shim | VP-04 |
| RT-R04 | Same-user exposure of exchange keys | Key theft by any code in the user's context | Section 8: L0-L3, exchange-side limits, no withdrawals | VP-09 |
| RT-R05 | Sleep or Modern Standby suspends Core | Blind period; positions rely on exchange-side protection | PWR table, resume protocol, LIVE requires AC | VP-05 |
| RT-R06 | Clock drift; W32Time stopped | Rejected or mis-timed requests, wrong event ordering | Installer step plus skew guard | VP-06 |
| RT-R07 | SQLite durability or corruption (`NORMAL`, WAL-reset bug, copy while live, sync client, removable media) | Lost intents or corrupt state | DB-02..DB-10 rules; version assertion; backup API only | VP-07 |
| RT-R08 | Dashboard attacks: DNS rebinding, CSRF, cross-site WebSocket, XSS from AI/news text | Unauthorised PAUSE/limit changes or secret exposure | Section 10.2 controls | VP-10 |
| RT-R09 | Prompt injection through market/news text drives harmful tool calls | Unwanted orders | Out of scope here: Risk Engine and hard limits in Core, L1 restriction, AI cannot change limits (spec 19-20) | AI/risk documents |
| RT-R10 | A provider's terms may not allow unattended use of a consumer subscription | Provider must be DISABLED (spec 3, 33) | Decided in `providers.md`; runner supports per-provider enable flags defaulting to off until verified | providers.md |
| RT-R11 | Dependency churn (mcp 2.x minors, pydantic 2.14.0 dated today, httpx to httpx2) and supply chain | Breakage or malicious update | Exact pins, hash-locked wheels-only install, review before bumps (spec 29 spirit). PIN MOVED 2026-10-09 per D2: a release-age cooldown of 3 days now applies, so "pydantic 2.14.0 dated today" is locked as pydantic 2.13.5 | VP-08 |
| RT-R12 | Reboot or Windows Update while LIVE; Core does not run until logon | Unattended blind period | Exchange-side protective orders; notify on missed heartbeat at next start; no auto-logon by default | VP-12 |
| RT-R13 | Core crash between "intent written" and "exchange acknowledged" | Unknown order state | Write-ahead intent with `client_order_id`; startup reconciliation; never auto-resend (spec 17) | execution/reconciliation tests |
| RT-R14 | Harness abuses the tool RPC channel to escalate | Access to admin operations | Tool allow-list on the AI channel, separate admin channel (8.6), Core re-validation | VP-09 |

### 14.2 Verification plan (smoke tests for the implementation phase)

| ID | Test | Resolves |
|---|---|---|
| VP-01 | Claude Code: `claude --version`; `claude mcp list`; run the section 6.4 shape with `--output-format stream-json --verbose`; read `system/init` `mcp_servers` status and `mcp_server_errors`; record the negotiated MCP version from the shim's log; confirm `--tools ""` leaves no built-in tools; try `--restricted` together with `--mcp-config`; find where the login token is stored | RV-01, RV-02, RV-09, RV-10 |
| VP-02 | Codex CLI: `codex --version`; `codex mcp list --json`; `codex exec --ephemeral --sandbox read-only --json` with the shim from a dedicated `CODEX_HOME`; call a write-class tool and see what happens to the approval under `exec`; check whether structured content or only text reaches the model; check the Windows sandbox versus the shim process | RV-01, RV-03, RV-09, VP-13 |
| VP-03 | Antigravity CLI: install `agy`, sign in interactively once, then headless `agy -p ... --output-format json` with `mcp_config.json` and the `mcp(trader/*)` allow rule; confirm MCP tools are visible in headless mode and what a soft-deny looks like | RV-01, RV-05 |
| VP-04 | Shim cold start: `python -X importtime -I -c "import trader_shim"` and wall time to the first `tools/list` with antivirus active; compare against `runtime.shim.startup_budget_ms` | RV-04 |
| VP-05 | Power: `powercfg /a`; `powercfg /requests` while Core holds its request; with user approval set the AC lid action to "do nothing", close the lid for 10 minutes on AC, then on battery, and compare Core heartbeat gaps; `powercfg /sleepstudy` | RV-16 |
| VP-06 | Time: `w32tm /query /status /verbose`; `w32tm /query /configuration`; `sc qc w32time`; `w32tm /stripchart /computer:<peer> /samples:5 /dataonly` | RV-17 |
| VP-07 | `python -I -c "import sqlite3; print(sqlite3.sqlite_version)"` is at least 3.51.3 or in the 3.50.7 / 3.44.6 backport lines; check `Connection.setconfig` and the authorizer API exist in 3.14 | RV-13, RV-14 |
| VP-08 | Resolve the whole pinned stack with wheels only for CPython 3.14 on win_amd64 (`pip download --only-binary=:all:` with `--python-version` and `--platform`, or `pip install --dry-run`; confirm flag spelling); import each module in a clean venv; run keyring and pywin32-ctypes only if kept | RV-19 |
| VP-09 | Isolation red-team executed from the harness identity at each level: `CredReadW` of a Core credential, `OpenProcess(PROCESS_VM_READ)` on Core's pid, reading `core.db`, connecting to the admin IPC endpoint, spawning a shell from the CLI with every flag set as in production | RV-06, RV-07, RV-08, RV-11 |
| VP-10 | Dashboard: request with `Host: evil.test` returns 400; state-changing request with no or foreign `Origin` returns 403; non-JSON content type rejected; cookie flags `HttpOnly; SameSite=Strict`; token fragment absent from server logs and Referer; cross-origin read of the SSE stream blocked in a browser; WebSocket Origin check if used | RV-15 |
| VP-11 | Docker: `docker info`; Docker Desktop "start at login" setting; memory footprint | RV-20 |
| VP-12 | Task Scheduler: register per section 11.3; test logon start, start on battery, restart after killing Core, reboot; confirm Credential Manager and DPAPI are readable in the task's session | RV-18 |
| VP-13 | Codex Windows sandbox: does it confine the shim process; can the shim write outside its working directory | RV-03 |
| VP-14 | CI: run the SDK `Client` against the shim in `auto` and `legacy` modes (SDK-16) | RV-01 |

## 15. Source index

All pages were fetched on 2026-10-08. `S1x`-`S2x` MCP and SDK; `S3x`-`S4x` provider CLIs; `S5x`-`S7x` Windows and Python platform; `S8x` database; `S9x` dashboard; `S10x`-`S12x` packages and Docker.

| Key | URL | Notes |
|---|---|---|
| S01 | https://modelcontextprotocol.io/specification/latest | resolves to revision 2026-07-28 |
| S02 | https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio | |
| S04 | https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning | |
| S05 | https://modelcontextprotocol.io/specification/2026-07-28/basic | `_meta`, error codes, JSON Schema, statelessness, auth |
| S06 | https://modelcontextprotocol.io/specification/latest/server/tools | |
| S07 | https://modelcontextprotocol.io/specification/latest/basic/utilities/progress | |
| S08 | https://modelcontextprotocol.io/specification/latest/basic/utilities/cancellation | |
| S09 | https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http | |
| S10 | https://pypi.org/project/mcp/ | |
| S11 | https://pypi.org/pypi/mcp/2.3.0/json | dependency list |
| S12 | https://github.com/modelcontextprotocol/python-sdk | |
| S13 | https://py.sdk.modelcontextprotocol.io/run/index.md | |
| S14 | https://py.sdk.modelcontextprotocol.io/servers/tools/index.md | |
| S15 | https://py.sdk.modelcontextprotocol.io/handlers/progress/index.md | |
| S16 | https://py.sdk.modelcontextprotocol.io/handlers/cancellation/index.md | |
| S17 | https://py.sdk.modelcontextprotocol.io/servers/handling-errors/index.md | |
| S18 | https://py.sdk.modelcontextprotocol.io/protocol-versions/index.md | |
| S19 | https://py.sdk.modelcontextprotocol.io/whats-new/index.md | |
| S20 | https://py.sdk.modelcontextprotocol.io/migration/index.md | only the first 100,000 of about 195,000 characters were read |
| S21 | https://py.sdk.modelcontextprotocol.io/troubleshooting/index.md | |
| S22 | https://py.sdk.modelcontextprotocol.io/api/mcp/os/win32/utilities/ | |
| S23 | https://py.sdk.modelcontextprotocol.io/api/mcp/server/stdio/ | |
| S25 | https://py.sdk.modelcontextprotocol.io/handlers/lifespan/index.md | |
| S26 | https://py.sdk.modelcontextprotocol.io/api/mcp/client/stdio/ | |
| S27 | https://py.sdk.modelcontextprotocol.io/run/legacy-clients/index.md | |
| S28 | https://py.sdk.modelcontextprotocol.io/get-started/testing/index.md | |
| S30 | https://code.claude.com/docs/en/mcp | last 18,000 characters not read |
| S31 | https://code.claude.com/docs/en/cli-reference | |
| S32 | https://code.claude.com/docs/en/headless | |
| S33 | https://code.claude.com/docs/en/permissions | read via a saved copy, grep for `mcp__` |
| S34 | https://code.claude.com/docs/en/sandboxing | |
| S35 | https://learn.chatgpt.com/docs/extend/mcp?surface=cli | Codex MCP; redirect target of developers.openai.com/codex/mcp (HTTP 308) |
| S36 | https://learn.chatgpt.com/docs/non-interactive-mode | redirect target of developers.openai.com/codex/noninteractive |
| S37 | https://learn.chatgpt.com/docs/developer-commands?surface=cli | last 32,000 characters not read |
| S38 | https://learn.chatgpt.com/docs/windows/windows-sandbox.md | official Codex Windows sandbox page |
| S39 | https://google-gemini.github.io/gemini-cli/docs/tools/mcp-server.html | |
| S40 | https://antigravity.google/docs/mcp?tab=cli | redirect target of /docs/cli/mcp |
| S41 | https://antigravity.google/docs/cli/headless | |
| S42 | https://codex.danielvaughan.com/2026/05/14/codex-cli-windows-sandbox-engineering-restricted-tokens-acls-elevated-architecture/ | THIRD-PARTY blog |
| S43 | https://byteiota.com/gemini-cli-dead-migrate-antigravity-cli/ | THIRD-PARTY blog (other blogs with the same claim: amux.io, inventivehq.com, aimadetools.com) |
| S50 | https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentiala | |
| S51 | https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credreadw | |
| S52 | https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata | |
| S53 | https://learn.microsoft.com/en-us/windows/security/identity-protection/credential-guard/credential-guard | |
| S54 | https://pypi.org/project/keyring/ | |
| S55 | https://raw.githubusercontent.com/jaraco/keyring/main/keyring/backends/Windows.py | main branch at fetch time |
| S56 | https://learn.microsoft.com/en-us/windows/win32/secauthz/restricted-tokens | |
| S57 | https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation | |
| S58 | https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects | |
| S59 | https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights | |
| S60 | https://learn.microsoft.com/en-us/windows/win32/secauthz/mandatory-integrity-control | |
| S61 | https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-security-and-access-rights | |
| S62 | https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createprocesswithlogonw | |
| S63 | https://learn.microsoft.com/en-us/windows/wsl/wsl-config | |
| S64 | https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate | |
| S65 | https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-powercreaterequest | |
| S66 | https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/powercfg-command-line-options | |
| S67 | https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/modern-standby | |
| S68 | https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/prepare-software-for-modern-standby | |
| S69 | https://learn.microsoft.com/en-us/windows-server/networking/windows-time-service/windows-time-service-tools-and-settings | |
| S70 | https://learn.microsoft.com/en-us/windows/win32/taskschd/task-scheduler-start-page | |
| S71 | https://learn.microsoft.com/en-us/windows/win32/taskschd/taskschedulerschema-logontype-principaltype-element | |
| S72 | https://learn.microsoft.com/en-us/windows/win32/taskschd/taskschedulerschema-disallowstartifonbatteries-settingstype-element | |
| S73 | https://learn.microsoft.com/en-us/windows/win32/taskschd/taskschedulerschema-restartonfailure-settingstype-element | |
| S74 | https://learn.microsoft.com/en-us/windows/win32/services/service-user-accounts | |
| S75 | https://docs.python.org/3.14/using/windows.html | last 3,000 characters not read |
| S76 | https://docs.python.org/3.14/library/asyncio-platforms.html | |
| S80 | https://sqlite.org/wal.html | |
| S81 | https://sqlite.org/pragma.html | |
| S82 | https://sqlite.org/lang_createtrigger.html | |
| S83 | https://sqlite.org/c3ref/c_dbconfig_defensive.html | |
| S84 | https://sqlite.org/c3ref/set_authorizer.html | |
| S85 | https://sqlite.org/howtocorrupt.html | |
| S86 | https://sqlite.org/stricttables.html | |
| S87 | https://www.postgresql.org/docs/current/ddl-priv.html | |
| S90 | https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html | |
| S91 | https://starlette.dev/middleware/ | |
| S92 | https://fastapi.tiangolo.com/advanced/websockets/ | |
| S93 | https://developer.mozilla.org/en-US/docs/Web/Security/Secure_Contexts | |
| S94 | https://developer.mozilla.org/en-US/docs/Web/API/Web_Authentication_API | |
| S95 | https://securelayer7.net/lab/cve-2026-59950-mcp-websocket-missing-origin-validation | THIRD-PARTY (also feedly.com/cve/CVE-2026-59950, osv.dev/vulnerability/PYSEC-2026-3483 appeared in search results; not opened) |
| S100 | https://pypi.org/pypi/fastapi/json | |
| S101 | https://pypi.org/project/uvicorn/ | |
| S102 | https://pypi.org/pypi/numpy/2.5.3/json | |
| S103 | https://pypi.org/pypi/pandas/3.0.6/json | file list truncated |
| S104 | https://pypi.org/pypi/pywin32/312/json | |
| S105 | https://pypi.org/pypi/cryptography/50.0.2/json | |
| S106 | https://pypi.org/project/pydantic/ | metadata section not captured |
| S107 | https://pypi.org/project/websockets/ | |
| S108 | https://pypi.org/project/httpx/ | |
| S109 | https://pypi.org/project/httpx2/ | |
| S110 | https://pypi.org/project/orjson/ | |
| S111 | https://pypi.org/project/pywin32-ctypes/ | |
| S120 | https://docs.docker.com/subscription/desktop-license/ | |
| S121 | https://docs.docker.com/desktop/setup/install/windows-install/ | |

## 16. Spec coverage

| Spec section | Where addressed |
|---|---|
| 1, 34, 35, 45, 47 | Python is tool, execution, data and safety layer; the AI decides: topology and trust zones (section 3, RT-D01); the shim is a pass-through and Core exposes deterministic tools |
| 2, 22 | Own PC, no VPS, Windows native runtime, Docker optional: sections 3, 11, 13 (RT-D14) |
| 3, 33 | How each provider CLI is started headless with a local tool server, subscription-login constraint (`--bare` unusable), no browser automation, per-provider disable: section 6, RT-R10. Provider terms of use are NOT assessed here (providers.md) |
| 4, 15 | Tools delivered over MCP, result envelope, error and timeout conventions: sections 4, 5, 7 |
| 5, 6, 25, 26, 36 | Event-driven wake, one CLI run per wake, example session at runtime level: section 3 (sequence diagram), section 6.4, RT-P03 |
| 7, 8, 9, 10, 12, 37, 38, 39, 40 | AI behaviour and portfolio logic: not a runtime topic (AI_AGENT.md); runtime provides the per-wake budget and tool surface only |
| 11, 27, 28 | Persistent memory, journal, review storage: database design section 9 |
| 13 | Intent, validation, risk, execution, exchange verification, state back to the AI: all steps are in Core; shim is pass-through: section 3, TC-03 to TC-06 |
| 14, 16 | Exchange as source of truth; reconciliation at start, resume and after outages: section 11.1 (resume protocol), section 11.3 (startup sequence) |
| 17 | No automatic resend; UNKNOWN_OUTCOME plus `get_order_status`; write-ahead intent: TC-04 to TC-06, RT-R13 |
| 18 | Exchange-side protective orders as the outage safety net; verification logic is in EXECUTION.md: section 11.1, RT-R12 |
| 19, 20 | Hard limits and Risk Engine outside the AI's reach: separate process and identity, authority-separated IPC, no limit tools: section 8.4, 8.6, TC-13, RT-D09 |
| 21 | After every start the mode is OBSERVE; LIVE is a manual enable; L2/L3 before first LIVE: sections 8.4, 11.3 |
| 23, 24 | Local-AI client uses the same shim through the SDK client; Ollama facts and routing are in other documents: RT-P06, SDK-15, SDK-16 |
| 29 | Harness has no file or shell tools; dependencies pinned and reviewed before bumps: ISO-0, RT-D13, RT-R11 |
| 30 | Exchange adapters and Binance facts not covered; cryptography/HTTP package availability only: section 12, RV-12, RV-21 |
| 31, 32 | Secrets only in Core, Credential Manager/DPAPI, harness sees tools not credentials; honest isolation limits: section 8 |
| 41 | Runtime-originated NO-TRADE inputs: clock skew, power/battery, DB version and integrity, harness server not connected, reconciliation pending: sections 9, 11.1, 11.2, RT-D15 |
| 42 | Independent human override path (dashboard plus `trader-ctl`), AI can only request PAUSE: section 10.2, RT-D09 |
| 43 | Local dashboard: section 10 |
| 44 | Audit-friendly decision summaries with tamper evidence: section 9.2 |
| 46 | Feeds ARCHITECTURE.md, TOOLS.md, SECURITY.md, DEPLOYMENT_DESKTOP.md; items 12 (desktop deployment) and 14 (security boundaries): whole document |

## 17. Assumptions and REQUIRES_VERIFICATION

Assumptions:

- A-01: one user, one Windows 11 Pro laptop, native Python 3.14.x; no administrator compromise is in the threat model of section 8.
- A-02: the AI harness is the provider CLIs run headless once per wake (not browser automation, not API keys), consistent with UD-02. An API-key adapter, if ever added, would need no change to the Core/shim split.
- A-03: the planned stack is the one listed in section 12; exchange libraries are chosen elsewhere.
- A-04: the names `trader`, Core, shim and runner are placeholders for ARCHITECTURE.md to fix.
- A-05: none of the three CLIs is installed, so all CLI behaviour comes from documentation read on 2026-10-08; documentation may describe versions newer than the ones installed later.
- A-06: nothing here assesses whether any provider permits unattended or 24/7 use.

Items that must be verified (each also appears in the sections above):

| ID | To verify | Why it matters | How |
|---|---|---|---|
| RV-01 | Which MCP era each CLI speaks, and that the SDK's stdio server serves it | A mismatch means no tool access (RT-R01) | VP-01..03, VP-14 |
| RV-02 | Claude Code: `--restricted` together with `--mcp-config`; where the login token is stored; installed version vs minimum versions in CLI-03/08/10 | Harness restriction and L2 sign-in | VP-01 |
| RV-03 | Codex: approval behaviour for MCP tools under `exec`; whether the Windows sandbox covers the MCP server; dedicated `CODEX_HOME` and `--ignore-user-config` effect on auth | Unattended tool use | VP-02, VP-13 |
| RV-04 | Shim cold-start time with antivirus; effect of `-I` | Startup budgets (Codex 10 s, Claude 30 s) | VP-04 |
| RV-05 | Antigravity MCP in headless mode; status of Gemini CLI for individuals (third-party reports only) | Whether the Gemini/Antigravity provider can be enabled | VP-03, providers.md |
| RV-06 | Same-user attack surface: `CredRead`, `OpenProcess(PROCESS_VM_READ)`, file reads, admin IPC from the harness identity at L1, L2, L3 | Core claim of section 8 | VP-09 |
| RV-07 | Restricted-token and AppContainer behaviour for Credential Manager, loopback and CLI compatibility | ISO-2, ISO-4 viability | VP-09 |
| RV-08 | L2 mechanics: subscription sign-in as user B, default NTFS ACLs of user A's profile, Secondary Logon service, window-station permission | Practicality of L2 | VP-09 |
| RV-09 | Whether each CLI passes `structuredContent` and `outputSchema` to the model or only text | TC-02 | VP-01, VP-02 |
| RV-10 | Tool-name limits per CLI/model backend | TC-01 | VP-01..03 |
| RV-11 | Named pipe DACL from Python (pywin32), remote-client rejection flag, WSL2 reachability of Core (NAT host IP vs mirrored loopback) | IPC choice (8.6), L3 | VP-09 |
| RV-12 | Exchange: client order id semantics, timestamp/recvWindow rules, IP restriction | TC-05, time guard, L0 | exchange research |
| RV-13 | SQLite version bundled with the installed Python 3.14.x on Windows (must be a fixed release) | DB-04 | VP-07 |
| RV-14 | Python 3.14 `sqlite3` APIs for DBCONFIG and authorizer; whether RFC 8785 canonicalisation is wanted | DB-06, 9.2 | VP-07 |
| RV-15 | Dashboard: WebAuthn RP ID `localhost`; Starlette WebSocket Origin behaviour; uvicorn extras on Windows; `Secure` cookie on http loopback; SSE cross-origin behaviour; fragment handling | 10.2 | VP-10 |
| RV-16 | Modern Standby vs S3 on this laptop; lid-action alias names; whether the execution-state request is thread-bound and visible in `powercfg /requests`; suspend/resume notification API; timer drift after resume | 11.1 | VP-05 |
| RV-17 | W32Time start type, effective poll interval and real offset on this laptop | 11.2 | VP-06 |
| RV-18 | Task Scheduler defaults (`StopIfGoingOnBatteries`, `ExecutionTimeLimit`, `MultipleInstancesPolicy`); DPAPI and Credential Manager under `InteractiveToken` and `S4U` | 11.3 | VP-12 |
| RV-19 | pydantic classifier and wheels, pandas cp314 win_amd64, pywin32-ctypes and keyring on 3.14, `--only-binary` flag spelling | Section 12 | VP-08 |
| RV-20 | Docker Desktop launch-at-login setting; licence fit for the user's situation (not legal advice) | Section 13 | VP-11 |
| RV-21 | TPM-backed keys: supported algorithms vs exchange key types | ISO-6 | exchange research |

## 18. Open questions for the user

| ID | Question | Recommended default |
|---|---|---|
| OQ-01 | Harness isolation level before the first LIVE: L1 only, L2 (separate local Windows user) or L3 (WSL2)? | Require L2 or L3 before LIVE; allow L1 only with an explicit written risk acceptance recorded in the audit log and confirmed with the second factor |
| OQ-02 | Are you willing to create and sign in a second local Windows account (one-time admin approval, separate subscription sign-ins) if L2 is chosen? | Yes, guided by the installer; decide after VP-09 shows whether L1 is enough in practice |
| OQ-03 | Must the laptop trade with the lid closed? | No. LIVE requires AC power; with the lid closed the system is treated as an outage covered by exchange-side protective orders, unless VP-05 proves a safe "do nothing on AC" configuration that you approve |
| OQ-04 | May the installer, with your approval at each step, start and configure the Windows Time service and adjust power settings (reversible, logged)? | Yes, each step shown and individually approved |
| OQ-05 | Database: stay with SQLite WAL, or plan for PostgreSQL in Docker? | SQLite WAL behind a repository interface; revisit PostgreSQL only if a concrete need appears |
| OQ-06 | Second factor for loosening limits and enabling LIVE: TOTP or Windows Hello passkey? | TOTP first; passkey after RV-15 is resolved |
| OQ-07 | Python distribution for the product: Python install manager plus venv, or a bundled embeddable runtime? | Install manager 3.14.x plus venv with a hash-pinned lock file during development; decide packaging in DEPLOYMENT_DESKTOP.md |
| OQ-08 | After a reboot, is it acceptable that nothing runs until you log on (no auto-logon)? | Yes; protective orders remain on the exchange and a missed-heartbeat notice appears at next start |
| OQ-09 | Which provider CLI to smoke-test first? | Claude Code (best-documented MCP and headless flags), then Codex, then Antigravity, each enabled only after its own verification and policy check |
| OQ-10 | Keep the official `mcp` v2 line, or pin the older v1 line? | v2 (2.3.0) pinned exactly; fall back to `mcp<2` or a minimal hand-written shim only if a CLI fails VP-14 or VP-01..03 |
| OQ-11 | Where may data and logs live? | `%LOCALAPPDATA%\<app>\data` on the internal SSD, excluded from sync clients; backups to a second folder you choose |
| OQ-12 | Alert and anchor channel for audit-chain heads and missed heartbeats (e-mail, messaging app, phone)? | Windows notification plus a local file until you name a channel; no third-party service is contacted without your choice |
| OQ-13 | Should a missing or stopped Docker engine be only informational? | Yes (native runtime is the default) |

## Amendments 2026-10-09

Added by the Step 1b close-out documentation pass. This is an annotation of a static research note, not new research: the facts above are unchanged and were read on 2026-10-08. A pin named here is no longer the pin of the project; the single pin location is `DEPLOYMENT_DESKTOP.md` section 2 (GL 4.1), and the list of every moved pin is `docs/evidence/step-1b/pin-moves.md`.

| Item of this note | Change |
|---|---|
| PKG-03 (pydantic 2.14.0), PKG-04 (fastapi 0.143.0), RT-R11 | PIN MOVED 2026-10-09 per D2 (the user's release-age cooldown of 3 days, closing answer D2 in `spec/readme-answers.md`): the versions named were uploaded on 2026-10-08, less than 3 days before the reference date, so the project locks pydantic 2.13.5 and fastapi 0.142.2. The rows keep what the pages showed on 2026-10-08 and add the label |
| Section 9, audit-chain table (line of the hash chain) | Markdown repair only: the two pipe characters inside the code span `SHA-256(prev_hash \|\| canonical payload)` are escaped so a table renderer keeps the row in three cells. No wording changed |
