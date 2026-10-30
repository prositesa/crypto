from pathlib import Path

p = Path("tests/architecture/rules/scope_sb.py")
s = p.read_text(encoding="utf-8")
anchor = '''        "literal 'wss://\\\\x00\\\\x00'",
        SB_PLAN + " 4.4 User streams; SI5 private sessions",
        "The stream hosts of egress.toml; the wss URL of sbox's own sessions.",
    ),
)
"""Exact owned rows: SI6A local transport and SI3 isolated vault."""'''
assert s.count(anchor) == 1
grants = '''        "literal 'wss://\\\\x00\\\\x00'",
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
)
"""Exact owned rows: SI6A local transport and SI3 isolated vault."""'''
s = s.replace(anchor, grants)
old_tail = '''    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'signed_challenge'"),
)
"""Restricted rows (path, rule, detail); SI3 adds four vault rows after SI0."""'''
assert s.count(old_tail) == 1
s = s.replace(
    old_tail,
    '''    ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'signed_challenge'"),
    ("src/trader_safebox/gate/bench.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/gate/peerauth.py", "SCOPE-CRED", "imports cryptography"),
    ("src/trader_safebox/gate/portal.py", "SCOPE-CRED", "imports cryptography"),
)
"""Restricted rows (path, rule, detail); SI3 adds four vault rows after SI0."""''',
)
p.write_text(s, encoding="utf-8", newline="\n")

p = Path("tests/architecture/test_tripwires.py")
s = p.read_text(encoding="utf-8")
old = '''        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'signed_challenge'"),
    )
    assert [(grant.path, grant.rule, grant.detail) for grant in added] == list(PINNED_SB_RESTRICTED)'''
assert s.count(old) == 1
s = s.replace(
    old,
    '''        ("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "literal 'signed_challenge'"),
        ("src/trader_safebox/gate/bench.py", "SCOPE-CRED", "imports cryptography"),
        ("src/trader_safebox/gate/peerauth.py", "SCOPE-CRED", "imports cryptography"),
        ("src/trader_safebox/gate/portal.py", "SCOPE-CRED", "imports cryptography"),
    )
    assert [(grant.path, grant.rule, grant.detail) for grant in added] == list(PINNED_SB_RESTRICTED)''',
)
for old, new in (
    ('("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier ListenKeys", 2),',
     '("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier ListenKeys", 3),'),
    ('("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier listen_keys", 3),',
     '("src/trader_safebox/gate/websock.py", "SCOPE-STREAM", "identifier listen_keys", 4),'),
):
    assert s.count(old) == 1, old
    s = s.replace(old, new)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
