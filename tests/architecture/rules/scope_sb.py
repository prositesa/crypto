"""The scope table of the safe box (.cache/si-design/PLAN.md, task SI0).

The SAFE BOX plan creates the package ``trader_safebox`` (the signing layer and the ceiling guard,
readme-answers rows "What 'isolated' means for the bot's own code" and "SAFE BOX"). It uses the
mechanism of tests/architecture/rules/scope.py once more: ``SB_PACKAGES`` names the package that may
hold code from now on, and ``SB_GRANTS`` names, one by one, the scope findings that a task of the
plan owns. The table starts EMPTY: task SI0 delivers types and codecs only (no signing, vault,
guard or I/O), so no SCOPE-NET, URL, CRED, PROC, TRADE, LATER or STREAM finding is granted. Every
later row names an existing file, the rule and the exact finding text, and its ``document`` field
cites ".cache/si-design" (tests/architecture/test_tripwires.py).

``PINNED_SB_RESTRICTED`` is the exact list, as (path, rule, detail), of the rows of a restricted
rule (SCOPE-TRADE, SCOPE-CRED, SCOPE-PROC, SCOPE-LATER, SCOPE-STREAM) that the plan grants, in the
order of ``SB_GRANTS``. It is empty after task SI0.
"""

from tests.architecture.rules.scope import Grant

SB_PLAN = ".cache/si-design/PLAN.md"
"""The owner document every grant of this table cites."""

SB_PACKAGES = frozenset({"trader_safebox"})
"""The package whose docstring names the SAFE BOX plan and that may therefore hold code."""

SB_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader_safebox/attestd/account_core_rpc.py",
        "SCOPE-NET",
        "calls sock_connect",
        SB_PLAN + " 4.7; brain-design AMENDMENT 6 B6/B7 HUMAN account operation",
        (
            "Connect only to fixed Core context status.sock for distinct ACCOUNTOP "
            "current/claim/cancel/complete or read-only ACCOUNTOP_METADATA_LOOKUP "
            "history/lookup-complete; authenticate native Core1001 before bytes."
        ),
    ),
    Grant(
        "src/trader_safebox/attestd/account_core_rpc.py",
        "SCOPE-NET",
        "calls sock_sendall",
        SB_PLAN + " 4.7; brain-design AMENDMENT 6 B6/B7 HUMAN account operation",
        (
            "Send only closed ACCOUNTOP frames on the authenticated owned Core1001 context "
            "channel; ACCOUNTOP_METADATA_LOOKUP persists UNKNOWN history only, with no "
            "STATUS, effect or cleanup authority."
        ),
    ),
    Grant(
        "src/trader_safebox/attestd/status_core_custody.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.7; SI6A; Brain AMENDMENT 6 STATUS and ACCOUNTOP transport",
        (
            "Own only protected Core context transport for native Core1001/uid1120; STATUS "
            "and ACCOUNTOP retain distinct authority checks."
        ),
    ),
    Grant(
        "src/trader_safebox/attestd/status_core_rpc.py",
        "SCOPE-NET",
        "calls sock_connect",
        SB_PLAN + " 4.7; SI6A; Brain AMENDMENT 6 current STATUS",
        "Connect only the protected fixed Core STATUS socket after native custody checks.",
    ),
    Grant(
        "src/trader_safebox/attestd/status_core_rpc.py",
        "SCOPE-NET",
        "calls sock_sendall",
        SB_PLAN + " 4.7; SI6A; Brain AMENDMENT 6 current STATUS",
        "Send one bounded canonical STATUS query only after actual Core1001 kernel peer.",
    ),
    Grant(
        "src/trader_safebox/attestd/sbox_client.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.7; SI6A durable attestation and stored charter transport",
        "Authenticate only the fixed sbox AF_UNIX endpoint before any request byte.",
    ),
    Grant(
        "src/trader_safebox/attestd/sbox_client.py",
        "SCOPE-NET",
        "calls sock_connect",
        SB_PLAN + " 4.7; SI6A durable attestation and stored charter transport",
        "Connect only the protected read-only sbox attest socket with explicit PA mode.",
    ),
    Grant(
        "src/trader_safebox/attestd/sbox_client.py",
        "SCOPE-NET",
        "calls sock_sendall",
        SB_PLAN + " 4.7; SI6A durable attestation and stored charter transport",
        "Send bounded SI5 attest chunks or charter.get only after kernel peer uid1010.",
    ),
    Grant(
        "src/trader_safebox/attestd/sbox_client.py",
        "SCOPE-NET",
        "calls sock_recv",
        SB_PLAN + " 4.7; SI6A durable attestation and stored charter transport",
        "Read bounded strict SI5 replies and require the exact durable commit ACK.",
    ),
    Grant(
        "src/trader_safebox/attestd/runtime.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.7; SI6A IMAGE inherited listener startup",
        "Validate only inherited local AF_UNIX listener custody and actual uid1120 peer identity.",
    ),
    Grant(
        "src/trader_safebox/attestd/runtime.py",
        "SCOPE-NET",
        "calls sock_connect",
        SB_PLAN + " 4.7; SI6A IMAGE inherited listener startup",
        (
            "Self-connect only the fixed inherited attestd socket "
            "after uid1120 relisten, before READY."
        ),
    ),
    Grant(
        "src/trader_safebox/attestd/runtime.py",
        "SCOPE-NET",
        "calls sock_accept",
        SB_PLAN + " 4.7; SI6A IMAGE inherited listener startup",
        "Drain only that bounded self-probe queue and verify actual kernel process credentials.",
    ),
    Grant(
        "src/trader_safebox/attestd/helper_client.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.7; SI6A IMAGE helper custody; Brain AMENDMENT 6 metadata lookup",
        (
            "Authenticate fixed local IMAGE uid0 before requests; metadata lookup has no "
            "descriptor grant, effect or cleanup authority."
        ),
    ),
    Grant(
        "src/trader_safebox/attestd/helper_client.py",
        "SCOPE-NET",
        "calls sock_connect",
        SB_PLAN + " 4.7; SI6A IMAGE helper custody; Brain AMENDMENT 6 metadata lookup",
        (
            "Connect only to /run/brain/helper.sock with root custody and peer recheck; "
            "distinct ACCOUNTOP_METADATA_LOOKUP uses fresh native authentication and one "
            "owned frame deadline."
        ),
    ),
    Grant(
        "src/trader_safebox/attestd/helper_client.py",
        "SCOPE-NET",
        "calls sock_sendall",
        SB_PLAN + " 4.7; SI6A IMAGE helper custody; Brain AMENDMENT 6 metadata lookup",
        (
            "Send only on the fixed root-custody helper channel after actual uid0 "
            "authentication; ACCOUNTOP_METADATA_LOOKUP reads exact retained bytes without "
            "RUN or held/debt mutation."
        ),
    ),
    Grant(
        "src/trader_safebox/attestd/server.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.7; SI6A",
        "Read AF_UNIX SO_PEERCRED from the kernel; never a caller-supplied peer identity.",
    ),
    Grant(
        "src/trader_safebox/attestd/server.py",
        "SCOPE-NET",
        "calls start_unix_server",
        SB_PLAN + " 4.7; SI6A",
        "Serve only the explicitly supplied bound AF_UNIX listener inside the safe box.",
    ),
    Grant(
        "src/trader_safebox/attestd/tool_watch.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.7; SI6A; brain-design AMD6/B13 tool observation",
        "Check and close only the borrowed connected IMAGE AF_UNIX control on refusal.",
    ),
    Grant(
        "src/trader_safebox/attestd/call_fault_execution.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.7; SI6A; brain-design AMD6/B13 negative tool fault",
        "Validate only the transferred session's existing IMAGE AF_UNIX control socket.",
    ),
    Grant(
        "src/trader_safebox/vault/entry_payload.py",
        "SCOPE-CRED",
        "imports cryptography",
        SB_PLAN + " SI3; Q-SI3-1/A3 own Linux vault",
        "Only SI3 per-entry AEAD with recovered fixed envelope; no network/signing key export.",
    ),
    Grant(
        "src/trader_safebox/vault/envelope.py",
        "SCOPE-CRED",
        "imports cryptography",
        SB_PLAN + " SI3; Q-SI3-1/A3 own Linux vault",
        "Only SI3 outer AEAD framing; no transport, signer or Core capability.",
    ),
    Grant(
        "src/trader_safebox/vault/subkeys.py",
        "SCOPE-CRED",
        "imports cryptography",
        SB_PLAN + " SI3; Q-SI3-1/A3 own Linux vault",
        "Only SI3 HKDF and fixed derived AEAD identities; no raw master persistence.",
    ),
    Grant(
        "src/trader_safebox/vault/vault.py",
        "SCOPE-LATER",
        "class Vault",
        SB_PLAN + " SI3; Q-SI3-1/A3 own Linux vault",
        "The existing SI3 vault Protocol; no executable trading or future-phase runtime.",
    ),
    Grant(
        "src/trader_safebox/vault/keys.py",
        "SCOPE-CRED",
        "imports cryptography",
        SB_PLAN + " SI4; venue signing/key custody; Q-SI3-1/A3 separate vault",
        "Generate/sign only inside vault-owned holders; no Core import, network or key export.",
    ),
    Grant(
        "src/trader_safebox/vault/intake.py",
        "SCOPE-CRED",
        "imports cryptography",
        SB_PLAN + " SI4; MV4.6 sealed intake; Q-SI3-1/A3 separate vault",
        "One-use in-vault ECDH/HKDF/AEAD intake; no network, persistence or key export.",
    ),
    Grant(
        "src/trader_safebox/sign/__init__.py",
        "SCOPE-STREAM",
        "literal 'DELETE'",
        SB_PLAN + " SI4; pure venue sign-string vocabulary; QR2-11 endpointPath",
        "Pure signing input validation/canonical preimage only; no sender, network or Core grant.",
    ),
    Grant(
        "src/trader_safebox/sign/__init__.py",
        "SCOPE-STREAM",
        "literal 'POST'",
        SB_PLAN + " SI4; pure venue sign-string vocabulary; QR2-11 endpointPath",
        "Pure signing input validation/canonical preimage only; no sender, network or Core grant.",
    ),
    Grant(
        "src/trader_safebox/sign/__init__.py",
        "SCOPE-STREAM",
        "literal 'PUT'",
        SB_PLAN + " SI4; pure venue sign-string vocabulary; QR2-11 endpointPath",
        "Pure signing input validation/canonical preimage only; no sender, network or Core grant.",
    ),
    Grant(
        "src/trader_safebox/sign/bybit.py",
        "SCOPE-STREAM",
        "literal 'POST'",
        SB_PLAN + " SI4; pure venue sign-string vocabulary; QR2-11 endpointPath",
        "Pure signing input validation/canonical preimage only; no sender, network or Core grant.",
    ),
    Grant(
        "src/trader_safebox/sign/kraken.py",
        "SCOPE-STREAM",
        "literal '/derivatives/api/v3/'",
        SB_PLAN + " SI4; pure venue sign-string vocabulary; QR2-11 endpointPath",
        "Pure signing input validation/canonical preimage only; no sender, network or Core grant.",
    ),
    Grant(
        "src/trader_safebox/sign/kraken.py",
        "SCOPE-STREAM",
        "literal '/api/auth/v1/'",
        SB_PLAN + " SI4; pure venue sign-string vocabulary; QR2-11 endpointPath",
        "Pure signing input validation/canonical preimage only; no sender, network or Core grant.",
    ),
    Grant(
        "src/trader_safebox/sign/kraken.py",
        "SCOPE-STREAM",
        "literal '/api/history/v3/'",
        SB_PLAN + " SI4; pure venue sign-string vocabulary; QR2-11 endpointPath",
        "Pure signing input validation/canonical preimage only; no sender, network or Core grant.",
    ),
    Grant(
        "src/trader_safebox/sign/kraken.py",
        "SCOPE-STREAM",
        "literal '/api/auth/v1'",
        SB_PLAN + " SI4; pure venue sign-string vocabulary; QR2-11 endpointPath",
        "Pure signing input validation/canonical preimage only; no sender, network or Core grant.",
    ),
    Grant(
        "src/trader_safebox/sign/kraken.py",
        "SCOPE-STREAM",
        "literal '/api/history/v3'",
        SB_PLAN + " SI4; pure venue sign-string vocabulary; QR2-11 endpointPath",
        "Pure signing input validation/canonical preimage only; no sender, network or Core grant.",
    ),
    Grant(
        "src/trader_safebox/gate/admission.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.4; SI5 SI1-only peer/frame prerequisite",
        "Check raw AF_UNIX kernel peers before reads; fixed quotas, no listener.",
    ),
    Grant(
        "src/trader_safebox/attestd/export.py",
        "SCOPE-CRED",
        "imports cryptography",
        SB_PLAN + " SI4.13 step8; SI6A signed SAFE_BOX export",
        "Verify the existing approval key's Ed25519 signature on exact public export bytes only.",
    ),
    Grant(
        "src/trader_safebox/gate/server.py",
        "SCOPE-LATER",
        "class Guard",
        SB_PLAN + " 4.4, 4.5; SI5 guard seam",
        "The Guard protocol of gate.write; the SI5 stub refuses every risk increase until SI6.",
    ),
    Grant(
        "src/trader_safebox/gate/server.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.4; SI5 sbox.sock listener",
        "AF_UNIX listeners bound only after protect; kernel peers checked at accept.",
    ),
    Grant(
        "src/trader_safebox/gate/weight.py",
        "SCOPE-STREAM",
        "literal 'BN-CM-LISTEN-KEY-KEEP'",
        SB_PLAN + " 4.5 G18; SI5 GUARD lane of sbox's own listenKey rows",
        "Row ids costed in sbox's GUARD lane; core never sends or holds a listenKey (ATK-21).",
    ),
    Grant(
        "src/trader_safebox/gate/weight.py",
        "SCOPE-STREAM",
        "literal 'BN-CM-LISTEN-KEY-NEW'",
        SB_PLAN + " 4.5 G18; SI5 GUARD lane of sbox's own listenKey rows",
        "Row ids costed in sbox's GUARD lane; core never sends or holds a listenKey (ATK-21).",
    ),
    Grant(
        "src/trader_safebox/gate/weight.py",
        "SCOPE-STREAM",
        "literal 'BN-UM-LISTEN-KEY-KEEP'",
        SB_PLAN + " 4.5 G18; SI5 GUARD lane of sbox's own listenKey rows",
        "Row ids costed in sbox's GUARD lane; core never sends or holds a listenKey (ATK-21).",
    ),
    Grant(
        "src/trader_safebox/gate/weight.py",
        "SCOPE-STREAM",
        "literal 'BN-UM-LISTEN-KEY-NEW'",
        SB_PLAN + " 4.5 G18; SI5 GUARD lane of sbox's own listenKey rows",
        "Row ids costed in sbox's GUARD lane; core never sends or holds a listenKey (ATK-21).",
    ),
    Grant(
        "src/trader_safebox/gate/http.py",
        "SCOPE-NET",
        "calls create_connection",
        SB_PLAN + " 4.4 The sender; SI5 stdlib http.client TLS",
        "Single-use TLS connections to egress.toml hosts only; no retry; loopback in tests.",
    ),
    Grant(
        "src/trader_safebox/gate/http.py",
        "SCOPE-NET",
        "imports http.client",
        SB_PLAN + " 4.4 The sender; SI5 stdlib http.client TLS",
        "Single-use TLS connections to egress.toml hosts only; no retry; loopback in tests.",
    ),
    Grant(
        "src/trader_safebox/gate/http.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.4 The sender; SI5 stdlib http.client TLS",
        "Single-use TLS connections to egress.toml hosts only; no retry; loopback in tests.",
    ),
    Grant(
        "src/trader_safebox/gate/http.py",
        "SCOPE-NET",
        "imports ssl",
        SB_PLAN + " 4.4 The sender; SI5 stdlib http.client TLS",
        "Single-use TLS connections to egress.toml hosts only; no retry; loopback in tests.",
    ),
    Grant(
        "src/trader_safebox/gate/relay.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.4 stream.attach; SI5 relay doorbell",
        "A local socketpair wakes one stream.attach connection; no network socket.",
    ),
    Grant(
        "src/trader_safebox/gate/senders.py",
        "SCOPE-URL",
        "literal 'api.bybit.com'",
        SB_PLAN + " 4.4 The sender; SI5 write hosts",
        "The five write hosts of the spares, all in egress.toml; opened only by http.py.",
    ),
    Grant(
        "src/trader_safebox/gate/senders.py",
        "SCOPE-URL",
        "literal 'dapi.binance.com'",
        SB_PLAN + " 4.4 The sender; SI5 write hosts",
        "The five write hosts of the spares, all in egress.toml; opened only by http.py.",
    ),
    Grant(
        "src/trader_safebox/gate/senders.py",
        "SCOPE-URL",
        "literal 'fapi.binance.com'",
        SB_PLAN + " 4.4 The sender; SI5 write hosts",
        "The five write hosts of the spares, all in egress.toml; opened only by http.py.",
    ),
    Grant(
        "src/trader_safebox/gate/senders.py",
        "SCOPE-URL",
        "literal 'futures.kraken.com'",
        SB_PLAN + " 4.4 The sender; SI5 write hosts",
        "The five write hosts of the spares, all in egress.toml; opened only by http.py.",
    ),
    Grant(
        "src/trader_safebox/gate/senders.py",
        "SCOPE-URL",
        "literal 'www.okx.com'",
        SB_PLAN + " 4.4 The sender; SI5 write hosts",
        "The five write hosts of the spares, all in egress.toml; opened only by http.py.",
    ),
    Grant(
        "src/trader_safebox/gate/listenkey.py",
        "SCOPE-STREAM",
        "identifier ListenKey",
        SB_PLAN + " 4.4, 4.6; SI5 sbox's own listenKey (ATK-21)",
        "Create and keepalive rows only (never DELETE); the key never leaves sbox.",
    ),
    Grant(
        "src/trader_safebox/gate/listenkey.py",
        "SCOPE-STREAM",
        "identifier ListenKeys",
        SB_PLAN + " 4.4, 4.6; SI5 sbox's own listenKey (ATK-21)",
        "Create and keepalive rows only (never DELETE); the key never leaves sbox.",
    ),
    Grant(
        "src/trader_safebox/gate/listenkey.py",
        "SCOPE-STREAM",
        "identifier _LISTEN_KEY_RE",
        SB_PLAN + " 4.4, 4.6; SI5 sbox's own listenKey (ATK-21)",
        "Create and keepalive rows only (never DELETE); the key never leaves sbox.",
    ),
    Grant(
        "src/trader_safebox/gate/listenkey.py",
        "SCOPE-STREAM",
        "literal 'BN-CM-LISTEN-KEY-KEEP'",
        SB_PLAN + " 4.4, 4.6; SI5 sbox's own listenKey (ATK-21)",
        "Create and keepalive rows only (never DELETE); the key never leaves sbox.",
    ),
    Grant(
        "src/trader_safebox/gate/listenkey.py",
        "SCOPE-STREAM",
        "literal 'BN-CM-LISTEN-KEY-NEW'",
        SB_PLAN + " 4.4, 4.6; SI5 sbox's own listenKey (ATK-21)",
        "Create and keepalive rows only (never DELETE); the key never leaves sbox.",
    ),
    Grant(
        "src/trader_safebox/gate/listenkey.py",
        "SCOPE-STREAM",
        "literal 'BN-UM-LISTEN-KEY-KEEP'",
        SB_PLAN + " 4.4, 4.6; SI5 sbox's own listenKey (ATK-21)",
        "Create and keepalive rows only (never DELETE); the key never leaves sbox.",
    ),
    Grant(
        "src/trader_safebox/gate/listenkey.py",
        "SCOPE-STREAM",
        "literal 'BN-UM-LISTEN-KEY-NEW'",
        SB_PLAN + " 4.4, 4.6; SI5 sbox's own listenKey (ATK-21)",
        "Create and keepalive rows only (never DELETE); the key never leaves sbox.",
    ),
    Grant(
        "src/trader_safebox/gate/listenkey.py",
        "SCOPE-STREAM",
        "literal 'ListenKey(***)'",
        SB_PLAN + " 4.4, 4.6; SI5 sbox's own listenKey (ATK-21)",
        "Create and keepalive rows only (never DELETE); the key never leaves sbox.",
    ),
    Grant(
        "src/trader_safebox/gate/listenkey.py",
        "SCOPE-STREAM",
        "literal 'POST'",
        SB_PLAN + " 4.4, 4.6; SI5 sbox's own listenKey (ATK-21)",
        "Create and keepalive rows only (never DELETE); the key never leaves sbox.",
    ),
    Grant(
        "src/trader_safebox/gate/listenkey.py",
        "SCOPE-STREAM",
        "literal 'PUT'",
        SB_PLAN + " 4.4, 4.6; SI5 sbox's own listenKey (ATK-21)",
        "Create and keepalive rows only (never DELETE); the key never leaves sbox.",
    ),
    Grant(
        "src/trader_safebox/gate/listenkey.py",
        "SCOPE-STREAM",
        "literal 'listenKey'",
        SB_PLAN + " 4.4, 4.6; SI5 sbox's own listenKey (ATK-21)",
        "Create and keepalive rows only (never DELETE); the key never leaves sbox.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-NET",
        "calls create_connection",
        SB_PLAN + " 4.4 User streams; SI5 private sessions",
        "sbox's own private WebSocket sessions to egress.toml stream hosts, relayed one way.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.4 User streams; SI5 private sessions",
        "sbox's own private WebSocket sessions to egress.toml stream hosts, relayed one way.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-NET",
        "imports ssl",
        SB_PLAN + " 4.4 User streams; SI5 private sessions",
        "sbox's own private WebSocket sessions to egress.toml stream hosts, relayed one way.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-NET",
        "imports websockets",
        SB_PLAN + " 4.4 User streams; SI5 private sessions",
        "sbox's own private WebSocket sessions to egress.toml stream hosts, relayed one way.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "identifier ListenKey",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "identifier ListenKeys",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "identifier _listen_keys",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "identifier listen_keys",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "identifier trader_safebox.gate.listenkey",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "kraken frame event",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "literal '/private/ws/'",
        SB_PLAN + " 4.4 User streams; SI5 private sessions (ATK-21); p5 PLAN E9 USD-M path",
        "sbox's own USD-M user stream /private/ws/<listenKey> (DOC); the key never leaves sbox.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "literal '/v5/private'",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "literal '/ws/v5/private'",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "literal 'account_log'",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "literal 'listenKey'",
        SB_PLAN + " 4.4, section 5 law 4; SI5 private sessions (ATK-21)",
        "Recognizes a Binance frame that carries the listenKey, so it is never relayed to core.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "literal 'listenKeyExpired'",
        SB_PLAN + " 4.4, section 5 law 4; SI5 private sessions (ATK-21)",
        "Recognizes Binance's key-expired event: withheld from core; it ends sbox's session.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "literal 'notifications_auth'",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "literal 'open_orders_verbose'",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "literal 'open_positions'",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "literal 'original_challenge'",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "literal 'signed_challenge'",
        SB_PLAN + " 4.4 User streams, 6.D; SI5 private sessions (ATK-21)",
        "Login, the fixed topic lists and pings only; inbound frames relayed to stream.attach.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-URL",
        "literal 'dstream.binance.com'",
        SB_PLAN + " 4.4 User streams; SI5 private sessions",
        "The stream hosts of egress.toml; the wss URL of sbox's own sessions.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-URL",
        "literal 'fstream.binance.com'",
        SB_PLAN + " 4.4 User streams; SI5 private sessions",
        "The stream hosts of egress.toml; the wss URL of sbox's own sessions.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-URL",
        "literal 'futures.kraken.com'",
        SB_PLAN + " 4.4 User streams; SI5 private sessions",
        "The stream hosts of egress.toml; the wss URL of sbox's own sessions.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-URL",
        "literal 'stream.bybit.com'",
        SB_PLAN + " 4.4 User streams; SI5 private sessions",
        "The stream hosts of egress.toml; the wss URL of sbox's own sessions.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-URL",
        "literal 'ws.okx.com'",
        SB_PLAN + " 4.4 User streams; SI5 private sessions",
        "The stream hosts of egress.toml; the wss URL of sbox's own sessions.",
    ),
    Grant(
        "src/trader_safebox/gate/websock.py",
        "SCOPE-URL",
        "literal 'wss://\\x00\\x00'",
        SB_PLAN + " 4.4 User streams; SI5 private sessions",
        "The stream hosts of egress.toml; the wss URL of sbox's own sessions.",
    ),
    Grant(
        "src/trader_safebox/gate/venueio.py",
        "SCOPE-NET",
        "imports ssl",
        SB_PLAN + " 4.4 The sender; SI5-c venue IO composition",
        "The TLS context type of the egress.toml connections sbx composes; no new host or verb.",
    ),
    Grant(
        "src/trader_safebox/gate/bench.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " task SI5 Perf; PC2-12",
        "A local socketpair carries the measured gate.write frames; never a network peer.",
    ),
    Grant(
        "src/trader_safebox/gate/bench.py",
        "SCOPE-CRED",
        "imports cryptography",
        SB_PLAN + " task SI5 Perf (Ed25519 and HMAC)",
        "A throwaway Ed25519 key costs an Ed25519 venue's signature; no vault key, no export.",
    ),
    Grant(
        "src/trader_safebox/gate/peerauth.py",
        "SCOPE-CRED",
        "imports cryptography",
        SB_PLAN + " 4.4 PA-2; PC2-13; SI5-c",
        "Ed25519 peer keys, the signed hello and PEER_PINS; private keys only 0600 in each home.",
    ),
    Grant(
        "src/trader_safebox/gate/portal.py",
        "SCOPE-CRED",
        "imports cryptography",
        SB_PLAN + " 4.4 tls.portal_leaf; PC2-08; SI5-c",
        "Checks the CSR's proof of possession and builds the portal leaf; root only, 1 per 24 h.",
    ),
    Grant(
        "src/trader_safebox/ledger.py",
        "SCOPE-STREAM",
        "literal 'DELETE'",
        SB_PLAN + " SI7; 4.8 same sbox.db transaction",
        "Closed local SQL mutation verb in LedgerTransaction.change; no venue route or IO.",
    ),
    Grant(
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/v5/order/realtime'",
        SB_PLAN + " 4.5 U20 guard view; 4.6 B1 confirm read; SI6",
        "Bybit PROTECT read: the guard's own signed GET of open stop orders on its GUARD lane.",
    ),
    Grant(
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/v5/account/transaction-log'",
        SB_PLAN + " 4.5 U20 guard view (flow book); SI6",
        "Bybit LEDGER read: the guard's own signed GET feeding its flow book; never a write.",
    ),
    Grant(
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/api/v5/account/bills'",
        SB_PLAN + " 4.5 U20 guard view (flow book); SI6",
        "OKX LEDGER read: the guard's own signed GET feeding its flow book; never a write.",
    ),
    Grant(
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/derivatives/api/v3/leveragepreferences'",
        SB_PLAN + " 4.5 L_g; 6.D Kraken rows; SI6",
        "Kraken LEVERAGE read: the guard's own signed GET of L_g; it never sets leverage.",
    ),
    Grant(
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/derivatives/api/v3/pnlpreferences'",
        SB_PLAN + " 6.D KR-W5 PnL preference; SI6",
        "Kraken PnL-currency read of the guard's own view (6.D KR-W5); a GET only.",
    ),
    Grant(
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/fapi/v1/order'",
        SB_PLAN + " 4.4 rule 5 (ii) listen after protect; SI6",
        "Binance order-status GET of an unresolved journal row's client id; never a write.",
    ),
    Grant(
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/fapi/v1/algoOrder'",
        SB_PLAN + " 4.4 rule 5 (ii) listen after protect; SI6",
        "Binance algo order-status GET of an unresolved journal row's client id; never a write.",
    ),
    Grant(
        "src/trader_safebox/mail/smtp.py",
        "SCOPE-NET",
        "imports smtplib",
        SB_PLAN + " SI7 mail; 4.17 mail_identity; P17 FN12 STARTTLS",
        "Submission on 587 to mail_identity's host only, STARTTLS before AUTH, no fallback.",
    ),
    Grant(
        "src/trader_safebox/mail/smtp.py",
        "SCOPE-NET",
        "imports ssl",
        SB_PLAN + " SI7 mail; 4.17 mail_identity; P17 FN12 STARTTLS",
        "A verifying TLS 1.2+ context with the host name checked; no unverified context.",
    ),
    Grant(
        "src/trader_safebox/mail/templates.py",
        "SCOPE-URL",
        "literal 'https://172\\\\.31\\\\.2\\\\.2:844/[a-z/]{0,32}'",
        SB_PLAN + " SI7 mail; C13 the safe-box page on 844; 4.17 sanitizer",
        "A pattern that matches the safe-box page link in a mail; nothing is opened here.",
    ),
    Grant(
        "src/trader_safebox/approve/web.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.8 sbweb; SI8 the safe-box page on tcp/844 (PC2-05)",
        "Adopts only the root-bound listening socket passed as fd 4; opens no outbound socket.",
    ),
    Grant(
        "src/trader_safebox/approve/web.py",
        "SCOPE-NET",
        "imports ssl",
        SB_PLAN + " 4.8 sbweb; SI8 the safe-box page on tcp/844 (PC2-05)",
        "The server-side TLS context of sbweb's own leaf; TLS 1.2 or later; no client context.",
    ),
    Grant(
        "src/trader_safebox/approve/web.py",
        "SCOPE-NET",
        "calls start_server",
        SB_PLAN + " 4.8 sbweb; SI8 the safe-box page on tcp/844 (PC2-05)",
        "asyncio TLS server on the passed fd only: 5 s handshake off accept, 16 connections.",
    ),
    Grant(
        "src/trader_safebox/approve/web.py",
        "SCOPE-NET",
        "calls open_unix_connection",
        SB_PLAN + " 4.4 web.sock; SI8 sbweb forwards to sbox only over /run/sbox-local",
        "One AF_UNIX web.sock connection per call, inside trader-sbox; never the vps link folder.",
    ),
    Grant(
        "src/trader_safebox/approve/web.py",
        "SCOPE-URL",
        "literal 'https://172.31.2.2:844'",
        SB_PLAN + " 4.8 sbweb; SI8 the page origin checked on every POST",
        "The page's own origin, compared with the Origin header; nothing is fetched from it.",
    ),
    Grant(
        "src/trader_safebox/approve/web.py",
        "SCOPE-STREAM",
        "identifier POST",
        SB_PLAN + " 4.8 every state-changing request is a POST; SI8 sbweb (inbound only)",
        "The one inbound method sbweb accepts for his acts; sbweb sends nothing to any venue.",
    ),
    Grant(
        "src/trader_safebox/attestd/root_publish.py",
        "SCOPE-CRED",
        "imports cryptography",
        SB_PLAN + " 4.4 PA-1; Source17 original1010 default Portal CA",
        "Publish the original vault-owned public CA; no private key export or new sender.",
    ),
    Grant(
        "src/trader_safebox/vault/tls_ca.py",
        "SCOPE-CRED",
        "imports cryptography",
        SB_PLAN + " 4.4 tls.portal_leaf; Source17 original1010 default Portal CA",
        "Vault-only CA/key/certificate operations with Bound/FileVault/PA1; "
        "no Core credential or network permission.",
    ),
    Grant(
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/v5/execution/list'",
        SB_PLAN + " 4.5 U20 independent economics/recovery; SI6",
        "Bybit execution-history GET on SafeBox GUARD; never a write.",
    ),
    Grant(
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/api/v5/trade/fills-history'",
        SB_PLAN + " 4.5 U20 independent economics/recovery; SI6",
        "OKX execution-history GET on SafeBox GUARD; never a write.",
    ),
    Grant(
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/api/v5/account/bills-archive'",
        SB_PLAN + " 4.5 U20 independent economics/recovery; SI6",
        "OKX posted-cash archive GET on SafeBox GUARD; never a write.",
    ),
    Grant(
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/v5/order/history'",
        SB_PLAN + " 4.5 U20 independent economics/recovery; SI6",
        "Bybit order-id history GET on SafeBox GUARD; never a write.",
    ),
    Grant(
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/api/v5/trade/order'",
        SB_PLAN + " 4.5 U20 independent economics/recovery; SI6",
        "OKX instrument/order-id GET on SafeBox GUARD; never a write.",
    ),
)
"""Exact owned rows: SI6A local transport and SI3 isolated vault."""

PINNED_SB_RESTRICTED: tuple[tuple[str, str, str], ...] = (
    ("src/trader_safebox/vault/entry_payload.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/vault/envelope.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/vault/subkeys.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/vault/vault.py", "SCOPE-LATER", "class Vault"),
    ("src/trader_safebox/vault/keys.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/vault/intake.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'DELETE'"),
    ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'POST'"),
    ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'PUT'"),
    ("src/trader_safebox/sign/bybit.py", "SCOPE-STREAM", "literal 'POST'"),
    ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/derivatives/api/v3/'"),
    ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/auth/v1/'"),
    ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/history/v3/'"),
    ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/auth/v1'"),
    ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/history/v3'"),
    ("src/trader_safebox/attestd/export.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/gate/server.py", "SCOPE-LATER", "class Guard"),
    ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-KEEP'"),
    ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-NEW'"),
    ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-KEEP'"),
    ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-NEW'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "identifier ListenKey"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "identifier ListenKeys"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "identifier _LISTEN_KEY_RE"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-KEEP'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-NEW'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-KEEP'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-NEW'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'ListenKey(***)'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'POST'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'PUT'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'listenKey'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier ListenKey"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier ListenKeys"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier _listen_keys"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier listen_keys"),
    (
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "identifier trader_safebox.gate.listenkey",
    ),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "kraken frame event"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal '/private/ws/'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal '/v5/private'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal '/ws/v5/private'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'account_log'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'listenKey'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'notifications_auth'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'open_orders_verbose'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'open_positions'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'original_challenge'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'signed_challenge'"),
    ("src/trader_safebox/gate/bench.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/gate/peerauth.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/gate/portal.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/ledger.py", "SCOPE-STREAM", "literal 'DELETE'"),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/v5/order/realtime'"),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/v5/account/transaction-log'"),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/api/v5/account/bills'"),
    (
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/derivatives/api/v3/leveragepreferences'",
    ),
    (
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/derivatives/api/v3/pnlpreferences'",
    ),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/fapi/v1/order'"),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/fapi/v1/algoOrder'"),
    ("src/trader_safebox/approve/web.py", "SCOPE-STREAM", "identifier POST"),
    ("src/trader_safebox/attestd/root_publish.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/vault/tls_ca.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/v5/execution/list'"),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/api/v5/trade/fills-history'"),
    (
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/api/v5/account/bills-archive'",
    ),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/v5/order/history'"),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/api/v5/trade/order'"),
)
"""Restricted rows (path, rule, detail); SI3 adds four vault rows after SI0."""


PINNED_SB_SIGNING_STREAM: tuple[tuple[str, str, str], ...] = (
    ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'DELETE'"),
    ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'POST'"),
    ("src/trader_safebox/sign/__init__.py", "SCOPE-STREAM", "literal 'PUT'"),
    ("src/trader_safebox/sign/bybit.py", "SCOPE-STREAM", "literal 'POST'"),
    ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/derivatives/api/v3/'"),
    ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/auth/v1/'"),
    ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/history/v3/'"),
    ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/auth/v1'"),
    ("src/trader_safebox/sign/kraken.py", "SCOPE-STREAM", "literal '/api/history/v3'"),
)
"""Only the nine SI4 pure signing vocabulary rows, not an I/O capability."""


def pinned_safe_box_signing_stream_grants(
    table: tuple[Grant, ...] | None = None,
) -> tuple[Grant, ...]:
    """Only identity-owned, exactly pinned SI4 vocabulary rows may exempt a raw finding."""
    rows = SB_GRANTS if table is None else table
    return tuple(
        grant
        for grant in rows
        if any(grant is owned for owned in SB_GRANTS)
        and grant.rule == "SCOPE-STREAM"
        and (grant.path, grant.rule, grant.detail) in PINNED_SB_SIGNING_STREAM
    )


PINNED_SB_GATE_STREAM: tuple[tuple[str, str, str], ...] = (
    ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-KEEP'"),
    ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-NEW'"),
    ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-KEEP'"),
    ("src/trader_safebox/gate/weight.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-NEW'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "identifier ListenKey"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "identifier ListenKeys"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "identifier _LISTEN_KEY_RE"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-KEEP'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'BN-CM-LISTEN-KEY-NEW'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-KEEP'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'BN-UM-LISTEN-KEY-NEW'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'ListenKey(***)'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'POST'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'PUT'"),
    ("src/trader_safebox/gate/listenkey.py", "SCOPE-STREAM", "literal 'listenKey'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier ListenKey"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier ListenKeys"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier _listen_keys"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier listen_keys"),
    (
        "src/trader_safebox/gate/websock.py",
        "SCOPE-STREAM",
        "identifier trader_safebox.gate.listenkey",
    ),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "kraken frame event"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal '/private/ws/'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal '/v5/private'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal '/ws/v5/private'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'account_log'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'listenKey'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'listenKeyExpired'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'notifications_auth'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'open_orders_verbose'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'open_positions'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'original_challenge'"),
    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'signed_challenge'"),
)
"""The SI5 gate I/O rows: sbox's own listenKey (create and keepalive), its private sessions'
logon, fixed topics and paths, and their G18 row ids; each pinned with its occurrence count in
tests/architecture/test_tripwires.py. Core still names none of them."""


def pinned_safe_box_gate_stream_grants(
    table: tuple[Grant, ...] | None = None,
) -> tuple[Grant, ...]:
    """Only identity-owned, exactly pinned SI5 gate I/O rows may exempt a raw stream finding."""
    rows = SB_GRANTS if table is None else table
    return tuple(
        grant
        for grant in rows
        if any(grant is owned for owned in SB_GRANTS)
        and grant.rule == "SCOPE-STREAM"
        and (grant.path, grant.rule, grant.detail) in PINNED_SB_GATE_STREAM
    )


PINNED_SB_GUARD_STREAM: tuple[tuple[str, str, str], ...] = (
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/v5/order/realtime'"),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/v5/account/transaction-log'"),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/api/v5/account/bills'"),
    (
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/derivatives/api/v3/leveragepreferences'",
    ),
    (
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/derivatives/api/v3/pnlpreferences'",
    ),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/fapi/v1/order'"),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/fapi/v1/algoOrder'"),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/v5/execution/list'"),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/api/v5/trade/fills-history'"),
    (
        "src/trader_safebox/guard/shell.py",
        "SCOPE-STREAM",
        "literal '/api/v5/account/bills-archive'",
    ),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/v5/order/history'"),
    ("src/trader_safebox/guard/shell.py", "SCOPE-STREAM", "literal '/api/v5/trade/order'"),
)
"""The SI6 guard read rows of guard/shell.py: the guard's own signed GETs on its GUARD lane (4.5
U20, 6.D) and the order-status reads of listen after protect (4.4 rule 5 (ii)); each pinned with
its occurrence count in tests/architecture/test_tripwires.py. Paths only, never a write verb; core
still names none of them."""


def pinned_safe_box_guard_stream_grants(
    table: tuple[Grant, ...] | None = None,
) -> tuple[Grant, ...]:
    """Only identity-owned, exactly pinned SI6 guard read rows may exempt a raw stream finding."""
    rows = SB_GRANTS if table is None else table
    return tuple(
        grant
        for grant in rows
        if any(grant is owned for owned in SB_GRANTS)
        and grant.rule == "SCOPE-STREAM"
        and (grant.path, grant.rule, grant.detail) in PINNED_SB_GUARD_STREAM
    )


PINNED_SB_CONSENT_STREAM: tuple[tuple[str, str, str], ...] = (
    ("src/trader_safebox/ledger.py", "SCOPE-STREAM", "literal 'DELETE'"),
)
"""SI7 local SQLite mutation vocabulary; no exchange operation."""


def pinned_safe_box_consent_stream_grants(
    table: tuple[Grant, ...] | None = None,
) -> tuple[Grant, ...]:
    """Only the identity-owned SI7 local SQL row may exempt its exact finding."""
    rows = SB_GRANTS if table is None else table
    return tuple(
        grant
        for grant in rows
        if any(grant is owned for owned in SB_GRANTS)
        and (grant.path, grant.rule, grant.detail) in PINNED_SB_CONSENT_STREAM
    )


PINNED_SB_PAGE_STREAM: tuple[tuple[str, str, str], ...] = (
    ("src/trader_safebox/approve/web.py", "SCOPE-STREAM", "identifier POST"),
)
"""The SI8 page row: sbweb's inbound state-changing method (4.8), named once in approve/web.py and
pinned with its occurrence count in tests/architecture/test_tripwires.py. sbweb reaches no venue."""


def pinned_safe_box_page_stream_grants(
    table: tuple[Grant, ...] | None = None,
) -> tuple[Grant, ...]:
    """Only the identity-owned, exactly pinned SI8 page row may exempt a raw stream finding."""
    rows = SB_GRANTS if table is None else table
    return tuple(
        grant
        for grant in rows
        if any(grant is owned for owned in SB_GRANTS)
        and grant.rule == "SCOPE-STREAM"
        and (grant.path, grant.rule, grant.detail) in PINNED_SB_PAGE_STREAM
    )
