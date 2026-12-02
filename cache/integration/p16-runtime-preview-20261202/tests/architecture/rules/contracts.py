"""The import-linter contracts of pyproject.toml, the document each one comes from, and a
violating fixture for each (tests/architecture/test_import_contracts.py).

Two tables:

* ``CONTRACTS``: every contract that is enforced now. ``options`` repeats the set-valued options
  of the contract so that shrinking a source list in pyproject.toml fails a test; ``fixture`` is
  a set of files (relative to ``src/``) that, added to an otherwise empty mirror of the package
  skeleton, breaks exactly this contract and no other.
* ``NOT_YET_ENFORCED``: rules a document states that cannot be written yet because the packages
  they name do not exist (or because the documents leave the rule open), each with the phase
  that owns it. They are data so that a later phase finds them; none is a test.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from tests.architecture.rules.imports import PROJECT_PACKAGES
from tests.architecture.rules.imports import SATELLITES as SATELLITE_PROCESSES

SATELLITES = frozenset(SATELLITE_PROCESSES)
DATABASE_LIBRARIES = frozenset({"sqlite3", "sqlalchemy", "alembic", "apsw"})
# AR-D-06: HTTP and socket libraries, and the two concrete HttpTransport implementations, are
# imported by trader.adapters.base.transport only (AR-D-06-SEAM; the scope tripwire of
# tests/architecture/rules/scope.py enforces the same for every file of src/).
HTTP_LIBRARIES = frozenset(
    {
        "httpx2", "httpcore2", "h11", "http", "socket", "ssl", "requests", "aiohttp", "urllib3",
        "websockets",
    }
)  # fmt: skip
TRANSPORT_IMPLEMENTATIONS = frozenset(
    {
        "trader.adapters.base.transport.httpx2_transport",
        "trader.adapters.base.transport.stdlib_transport",
    }
)
# AR-D-06-WS (Phase 3): the WebSocket implementation of the stream seam is a module of the same
# transport package and the only one that imports websockets. A later task of the phase creates
# the module; the contract names it already, so the codec and the hub can never import it.
WEBSOCKET_IMPLEMENTATION = "trader.adapters.base.transport.ws_transport"
WEBSOCKET_LIBRARIES = frozenset(
    {
        "websockets", "socket", "ssl",
        # the lower doors to the same network (Phase 3 review, scope finding F6): the C modules
        # behind socket and ssl, the other async and WebSocket stacks, the selector loop, and
        # ctypes (the Vault and the Store use it; the codec and the hub never do)
        "_socket", "_ssl", "anyio", "sniffio", "wsproto", "trio", "selectors", "ctypes",
    }
)  # fmt: skip
# trader.obs (Phase 18 FN15, .cache/p17-design/PLAN.md) is a core package like the others: every
# contract built from this list binds it as a source or forbids it to the pure packages (review of
# PR #27). A later task that needs a pure package to import it names that opening itself.
CORE_PACKAGES = frozenset(
    {
        "trader.config", "trader.store", "trader.bus", "trader.sys", "trader.marketdata",
        "trader.intel", "trader.risk", "trader.execution", "trader.recon", "trader.adapters",
        "trader.plans", "trader.agent", "trader.tools", "trader.learn", "trader.admin",
        "trader.obs", "trader.positions", "trader.labdata",
    }
)  # fmt: skip
# AR-D-08-MD: the market-data hub imports the L0 ports of trader_domain and its own modules, and no
# other package of the process core (Phase 3 plan section 1.1; review finding F9: the first list
# named three packages and left the Store, the bus, Sys and every engine open).
MARKETDATA_PACKAGE = "trader.marketdata"
MARKETDATA_FORBIDDEN = CORE_PACKAGES - {MARKETDATA_PACKAGE}
ROOT_PACKAGES = frozenset(PROJECT_PACKAGES)
# AR-P-04-RISK (Phase 4 plan, sections 2 and task R0): trader.risk is a thin application layer over
# the pure L0 risk modules of trader_domain. Of the project it imports trader_domain only: every
# other package of the process core and every satellite is forbidden, indirect imports included.
RISK_PACKAGE = "trader.risk"
RISK_FORBIDDEN = (CORE_PACKAGES - {RISK_PACKAGE}) | SATELLITES
# The multi-venue plan (.cache/mv-design/PLAN.md, task MV0): the Bybit and OKX adapters get the
# forbidden lists of AR-D-06-SEAM and AR-D-06-WS in two contracts of their own (the pinned two stay
# untouched), and the three venue adapters are independent of one another.
BINANCE_ADAPTER = "trader.adapters.binance"
VENUE_ADAPTERS_MV = frozenset({"trader.adapters.bybit", "trader.adapters.okx"})
# The Kraken plan (.cache/kr-design/PLAN.md, task KR0): the Kraken adapter gets the same two
# forbidden lists in two contracts of its own (the pinned four stay untouched) and joins the
# independence contract of the venue adapters.
KRAKEN_ADAPTER = "trader.adapters.kraken"
VENUE_ADAPTERS = VENUE_ADAPTERS_MV | {BINANCE_ADAPTER, KRAKEN_ADAPTER}
SEAM_FORBIDDEN = HTTP_LIBRARIES | TRANSPORT_IMPLEMENTATIONS
WS_FORBIDDEN = WEBSOCKET_LIBRARIES | {WEBSOCKET_IMPLEMENTATION}
# The safe box (.cache/si-design/PLAN.md conflict C28, section 4.9 TW3, task SI0): trader_safebox
# imports no other project package (AR-SB-01), no other project package imports it (AR-SB-02), and
# outside it nothing imports a signing or AEAD library or smtplib (AR-SB-03). The legacy signer and
# vault of the core are not sources of AR-SB-03 until Phase 5 and LX L6 move them into the safe box
# (NOT_YET_ENFORCED "AR-SB-03 legacy holders").
SAFEBOX_PACKAGE = "trader_safebox"
TRADER_PACKAGES = ROOT_PACKAGES - {SAFEBOX_PACKAGE}
SIGNING_AND_MAIL_LIBRARIES = frozenset({"cryptography", "smtplib"})
LEGACY_SIGNING_HOLDERS = frozenset({"trader.adapters.base.transport", "trader.admin.vault"})
SB03_SOURCES = (
    (SATELLITES | {"trader_domain"})
    | (CORE_PACKAGES - {"trader.adapters", "trader.admin"})
    | {
        "trader.adapters.binance", "trader.adapters.bybit", "trader.adapters.okx",
        "trader.adapters.kraken", "trader.adapters.paper", "trader.adapters.sim",
        "trader.admin.ctl", "trader.admin.audit", "trader.admin.api",
    }
)  # fmt: skip

# P5 E0: exact_optional_forbidden delegates to the native forbidden contract, omitting only
# its six explicitly named, absent future source leaves. Grimp ** needs one or more segments
# and cannot encode the zero-segment/direct-leaf alternative. No producer stub is created.
P5_DISPATCH_SOURCES = frozenset(
    {
        "trader.execution.dispatch", "trader.execution.emergency",
        "trader.execution.ejournal", "trader.execution.volatile",
        "trader.sys.control.emergency_mode",
    }
)  # fmt: skip
P5_DISPATCH_FORBIDDEN = frozenset(
    {
        "trader.store", "trader.execution.oms", "trader.bus", "trader.recon", "trader.risk",
        "trader.agent", "trader.tools", "trader.learn", "trader.admin.api", "trader_dash",
        "trader_ctl", "trader_harness", "trader_shim", "trader_lab",
        "trader.plans", "trader.intel",
    }
)  # fmt: skip
P5_TRADE_FACE_MODULES = frozenset(
    {
        "trader.adapters.binance.trade_face", "trader.adapters.binance.trade_endpoints",
        "trader.adapters.binance.user_stream", "trader.adapters.binance.recon_reads",
        "trader.adapters.binance.license",
    }
)  # fmt: skip
# With as_packages=false, trader.sys covers its __init__ only. Its explicit package frontier
# excludes ONLY the service. A coverage assertion fails if a new non-service Sys module is not
# covered; widening trader.sys itself would also forbid the service's legitimate composition.
P5_TRADE_FACE_SOURCES = (
    (CORE_PACKAGES - {"trader.sys"})
    | frozenset(f"{name}.**" for name in CORE_PACKAGES - {"trader.sys"})
) | {
    "trader",
    "trader.sys",
    "trader.sys.preflight",
    "trader.sys.marketcheck",
    "trader.sys.preflight.**",
    "trader.sys.marketcheck.**",
    "trader.sys.control",
    "trader.sys.control.**",
    "trader.sys.power",
    "trader.sys.power.**",
    "trader.sys.venues",
    "trader.sys.venues.**",
}
# OP0 reuses the explicit Sys frontier. The service alone composes plans and intel;
# each pure package may import itself, never the other package or another core home.
P10_ENGINE_PACKAGES = frozenset({"trader.intel", "trader.plans"})
P10_ROOT_ONLY_SOURCES = (
    (P5_TRADE_FACE_SOURCES - P10_ENGINE_PACKAGES - {f"{name}.**" for name in P10_ENGINE_PACKAGES})
    | SATELLITES
    | {f"{name}.**" for name in SATELLITES}
)
P10_ENGINE_TARGETS = P10_ENGINE_PACKAGES | {f"{name}.**" for name in P10_ENGINE_PACKAGES}

# control's package itself is absent in E0. Its creation must register the exact parent
# before holding code: the independent real-tree frontier check fails until then. No
# seventh optional source or placeholder is introduced to hide that future obligation.
P5_FUTURE_MODULES = P5_TRADE_FACE_MODULES | {
    "trader.execution.dispatch",
    "trader.execution.emergency",
    "trader.execution.ejournal",
    "trader.execution.volatile",
    "trader.execution.guard",
    "trader.execution.oms",
    "trader.sys.control.emergency_mode",
    "trader.admin.api",
}


# B7: the primary list of existing core modules and the named external boundaries.
# Every internal target exists; missing-source/optional plugins are not used here.
BRAIN_AGENT_FORBIDDEN = frozenset(
    {
        "trader.adapters", "trader.admin", "trader.config", "trader.execution",
        "trader.marketdata", "trader.risk", "trader.store", "trader.sys", "trader.tools",
        "trader.learn", "trader_harness", "cryptography", "socket", "ssl", "httpx2",
        "websockets", "subprocess", "multiprocessing", "pty",
    }
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class ContractSpec:
    """One enforced contract."""

    contract_id: str
    name: str
    kind: str
    document: str
    options: Mapping[str, frozenset[str]]
    fixture: Mapping[str, str]
    scalars: Mapping[str, str | bool | int] = field(default_factory=dict)


P11_FRONTIER_SOURCES = frozenset({"trader.positions", "trader.positions.**"})
# Native import-linter models external package roots only. Pure urllib.parse stays
# available; the existing SCOPE-NET AST rule rejects the actual urllib clients.
P11_POSITIONS_FORBIDDEN = frozenset(
    {
        "trader.adapters",
        "trader.admin",
        "trader.agent",
        "trader.bus",
        "trader.config",
        "trader.execution",
        "trader.intel",
        "trader.learn",
        "trader.labdata",
        "trader.marketdata",
        "trader.obs",
        "trader.plans",
        "trader.recon",
        "trader.risk",
        "trader.store",
        "trader.sys",
        "trader.tools",
        "trader_ctl",
        "trader_dash",
        "trader_harness",
        "trader_lab",
        "trader_safebox",
        "trader_shim",
        "cryptography",
        "smtplib",
        "sqlite3",
        "sqlalchemy",
        "alembic",
        "apsw",
        "win32cred",
        "win32crypt",
        "socket",
        "ssl",
        "_socket",
        "_ssl",
        "httpx2",
        "requests",
        "http",
        "websockets",
        "subprocess",
        "multiprocessing",
        "pty",
    }
)


P12_LABDATA_FORBIDDEN = frozenset(
    {
        "requests",
        "apsw",
        "pty",
        "selectors",
        "trader.admin",
        "trader.config",
        "trader.agent",
        "http",
        "socket",
        "multiprocessing",
        "trader.sys",
        "trader.execution",
        "trader.adapters",
        "aiohttp",
        "trader.recon",
        "trader_dash",
        "win32crypt",
        "trader.positions",
        "urllib3",
        "trader.tools",
        "sqlite3",
        "trader.bus",
        "subprocess",
        "trader_safebox",
        "trader.risk",
        "trader_harness",
        "alembic",
        "ssl",
        "trio",
        "httpx2",
        "wsproto",
        "trader.marketdata",
        "trader.obs",
        "trader_ctl",
        "httpcore2",
        "trader.learn",
        "_ssl",
        "cryptography",
        "websockets",
        "trader.intel",
        "trader.plans",
        "anyio",
        "_socket",
        "sniffio",
        "sqlalchemy",
        "win32cred",
        "h11",
        "trader.store",
        "trader_shim",
        "ctypes",
        "smtplib",
        "trader_lab",
    }
)


# PLAN4.2; existing direct SQL, credential and process contracts remain binding.
P14_LEARN_FORBIDDEN = frozenset(
    {
        "trader.adapters",
        "trader.admin.vault",
        "trader.execution",
        "trader.marketdata",
        "trader.recon",
        "trader.risk",
        "trader_dash",
        "trader_harness",
    }
)


CONTRACTS: tuple[ContractSpec, ...] = (
    ContractSpec(
        contract_id="AR-R-01",
        name="AR-R-01: satellite processes never import the process core",
        kind="forbidden",
        document="ARCHITECTURE AR-R-01; RT-R03",
        options={"source_modules": SATELLITES, "forbidden_modules": frozenset({"trader"})},
        fixture={"trader_shim/leak.py": "import trader.store\n"},
    ),
    ContractSpec(
        contract_id="AR-R-01-IND",
        name="AR-R-01: satellite processes do not import each other",
        kind="independence",
        document="ARCHITECTURE AR-R-01 (domain and third-party packages only)",
        options={"modules": SATELLITES},
        fixture={"trader_dash/leak.py": "import trader_lab\n"},
    ),
    ContractSpec(
        contract_id="AR-D-01-L0",
        name="AR-D-01: trader_domain (L0) imports no other project package",
        kind="forbidden",
        document="ARCHITECTURE AR-D-01, section 6 (L0)",
        options={
            "source_modules": frozenset({"trader_domain"}),
            "forbidden_modules": (SATELLITES | {"trader", "trader_safebox"}),
        },
        fixture={"trader_domain/leak.py": "import trader_harness\n"},
    ),
    ContractSpec(
        contract_id="SW-4",
        name="SW-4: shim, harness, lab and the shared domain never import a database library",
        kind="forbidden",
        document="ARCHITECTURE AR-D-07 SW-4",
        options={
            "source_modules": frozenset(
                {"trader_shim", "trader_harness", "trader_lab", "trader_domain"}
            ),
            "forbidden_modules": DATABASE_LIBRARIES,
        },
        # Through the domain: proves the check is transitive (the domain must stay DB-free).
        fixture={
            "trader_domain/db.py": "import sqlalchemy\n",
            "trader_shim/use.py": "from trader_domain import db\n",
        },
    ),
    ContractSpec(
        contract_id="AR-B-01-NOCRED",
        name="AR-B-01: satellite processes and the shared domain hold no credentials",
        kind="forbidden",
        document="GLOSSARY 1.1; SECURITY sections 3 and 4; ARCHITECTURE AR-B-01",
        options={
            "source_modules": SATELLITES | {"trader_domain"},
            "forbidden_modules": frozenset({"win32cred", "win32crypt", "keyring", "cryptography"}),
        },
        fixture={
            "trader_domain/keys.py": "import win32cred\n",
            "trader_harness/use.py": "from trader_domain import keys\n",
        },
    ),
    ContractSpec(
        contract_id="AR-R-01-ENG",
        name="AR-R-01: engines never import adapters",
        kind="forbidden",
        document="ARCHITECTURE AR-R-01 (spec item M18), AR-D-01",
        options={
            "source_modules": frozenset({"trader.risk", "trader.execution", "trader.recon"}),
            "forbidden_modules": frozenset({"trader.adapters"}),
        },
        fixture={"trader/execution/leak.py": "import trader.adapters.binance\n"},
    ),
    ContractSpec(
        contract_id="AR-R-01-SQL",
        name="AR-R-01: SQL lives in the store package only",
        kind="forbidden",
        document="ARCHITECTURE AR-R-01, AR-D-07 SW-1",
        options={
            "source_modules": (CORE_PACKAGES - {"trader.store"}) | {"trader.positions"},
            "forbidden_modules": DATABASE_LIBRARIES,
        },
        fixture={"trader/risk/leak.py": "import sqlite3\n"},
        scalars={"allow_indirect_imports": True},
    ),
    ContractSpec(
        contract_id="AR-B-01-VAULT",
        name="AR-B-01: credential backends stay within the admin package",
        kind="forbidden",
        document="GLOSSARY 2.2 (Vault); SECURITY section 4; ARCHITECTURE section 6",
        options={
            "source_modules": (CORE_PACKAGES - {"trader.admin"}) | {"trader.positions"},
            "forbidden_modules": frozenset({"win32cred", "win32crypt"}),
        },
        fixture={"trader/adapters/binance/leak.py": "import win32crypt\n"},
        scalars={"allow_indirect_imports": True},
    ),
    ContractSpec(
        contract_id="AR-D-01-ACYC",
        name="AR-D-01: core sub-packages form no import cycle",
        kind="acyclic_siblings",
        document="ARCHITECTURE AR-D-01 (downwards only implies no cycle)",
        options={"ancestors": frozenset({"trader", "trader.adapters"})},
        fixture={
            "trader/store/leak.py": "import trader.bus\n",
            "trader/bus/leak.py": "import trader.store\n",
        },
        scalars={"depth": 0},
    ),
    ContractSpec(
        contract_id="AR-D-06-SEAM",
        name="AR-D-06: the Binance adapter reaches HTTP only through the HttpTransport seam",
        kind="forbidden",
        document="ARCHITECTURE AR-D-06, AR-P-02 (Phase 2)",
        options={
            "source_modules": frozenset({"trader.adapters.binance"}),
            "forbidden_modules": HTTP_LIBRARIES | TRANSPORT_IMPLEMENTATIONS,
        },
        fixture={"trader/adapters/binance/leak.py": "import httpx2\n"},
        scalars={"allow_indirect_imports": True},
    ),
    ContractSpec(
        contract_id="AR-D-08-MD",
        name="AR-D-08: market data imports L0 ports, never adapters, admin or config",
        kind="forbidden",
        document="ARCHITECTURE AR-L-01, AR-D-01, AR-R-01, AR-P-03 (Phase 3 plan, section 1.1)",
        options={
            "source_modules": frozenset({MARKETDATA_PACKAGE}),
            "forbidden_modules": (MARKETDATA_FORBIDDEN) | {"trader.positions"},
        },
        fixture={"trader/marketdata/leak.py": "import trader.adapters.binance\n"},
        # Indirect imports ARE checked: an engine that imports marketdata must not reach the
        # adapters through it (AR-R-01-ENG). Pinned to False, not merely absent.
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-D-06-WS",
        name="AR-D-06: only the transport package speaks WebSocket",
        kind="forbidden",
        document="ARCHITECTURE AR-D-06, AR-T-05, AR-P-03 (Phase 3)",
        options={
            "source_modules": frozenset({"trader.adapters.binance", "trader.marketdata"}),
            "forbidden_modules": WEBSOCKET_LIBRARIES | {WEBSOCKET_IMPLEMENTATION},
        },
        fixture={"trader/marketdata/leak.py": "import websockets\n"},
        scalars={"allow_indirect_imports": True},
    ),
    ContractSpec(
        contract_id="AR-T-NOKEYRING",
        name="AR-T-03: keyring is not used anywhere (CRED-04)",
        kind="forbidden",
        document="ARCHITECTURE section 7 'Not used'; CRED-04",
        options={"source_modules": ROOT_PACKAGES, "forbidden_modules": frozenset({"keyring"})},
        fixture={"trader/admin/leak.py": "import keyring\n"},
    ),
    ContractSpec(
        contract_id="AR-P-04-RISK",
        name="AR-P-04: the risk engine imports no other core package and no satellite",
        kind="forbidden",
        document="ARCHITECTURE AR-P-04, AR-R-01, AR-D-01 (Phase 4 plan section 2, task R0)",
        options={
            "source_modules": frozenset({RISK_PACKAGE}),
            "forbidden_modules": (RISK_FORBIDDEN) | {"trader.positions"},
        },
        fixture={"trader/risk/leak.py": "import trader.config\n"},
        # Indirect imports ARE checked (pinned to False, not merely absent).
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-D-06-SEAM-MV",
        name="AR-D-06: the Bybit and OKX adapters reach HTTP only through the seam",
        kind="forbidden",
        document="ARCHITECTURE AR-D-06; multi-venue plan (.cache/mv-design/PLAN.md) task MV0",
        options={"source_modules": VENUE_ADAPTERS_MV, "forbidden_modules": SEAM_FORBIDDEN},
        fixture={"trader/adapters/bybit/leak.py": "import httpx2\n"},
        scalars={"allow_indirect_imports": True},
    ),
    ContractSpec(
        contract_id="AR-D-06-WS-MV",
        name="AR-D-06: the Bybit and OKX adapters do not speak WebSocket themselves",
        kind="forbidden",
        document="ARCHITECTURE AR-D-06, AR-T-05; multi-venue plan task MV0",
        options={"source_modules": VENUE_ADAPTERS_MV, "forbidden_modules": WS_FORBIDDEN},
        # ctypes is in this list and not in the HTTP list, so this contract alone breaks
        fixture={"trader/adapters/okx/leak.py": "import ctypes\n"},
        scalars={"allow_indirect_imports": True},
    ),
    ContractSpec(
        contract_id="AR-MV-INDEP",
        name="AR-MV: the four venue adapters do not import each other",
        kind="independence",
        document=(
            "multi-venue plan (.cache/mv-design/PLAN.md) section 4.2, task MV0; Kraken plan "
            "(.cache/kr-design/PLAN.md) task KR0"
        ),
        options={"modules": VENUE_ADAPTERS},
        fixture={"trader/adapters/bybit/leak.py": "import trader.adapters.binance\n"},
    ),
    ContractSpec(
        contract_id="AR-D-06-SEAM-KR",
        name="AR-D-06: the Kraken adapter reaches HTTP only through the seam",
        kind="forbidden",
        document="ARCHITECTURE AR-D-06; Kraken plan (.cache/kr-design/PLAN.md) task KR0",
        options={
            "source_modules": frozenset({KRAKEN_ADAPTER}),
            "forbidden_modules": SEAM_FORBIDDEN,
        },
        fixture={"trader/adapters/kraken/leak.py": "import httpx2\n"},
        scalars={"allow_indirect_imports": True},
    ),
    ContractSpec(
        contract_id="AR-D-06-WS-KR",
        name="AR-D-06: the Kraken adapter does not speak WebSocket itself",
        kind="forbidden",
        document="ARCHITECTURE AR-D-06, AR-T-05; Kraken plan task KR0",
        options={"source_modules": frozenset({KRAKEN_ADAPTER}), "forbidden_modules": WS_FORBIDDEN},
        # ctypes is in this list and not in the HTTP list, so this contract alone breaks
        fixture={"trader/adapters/kraken/leak.py": "import ctypes\n"},
        scalars={"allow_indirect_imports": True},
    ),
    ContractSpec(
        contract_id="AR-SB-01",
        name="AR-SB-01: the safe box imports no trader package",
        kind="forbidden",
        document="SAFE BOX plan (.cache/si-design/PLAN.md) C28, 4.3, 4.9 TW3, task SI0",
        options={
            "source_modules": frozenset({SAFEBOX_PACKAGE}),
            "forbidden_modules": TRADER_PACKAGES,
        },
        fixture={"trader_safebox/leak.py": "import trader.config\n"},
    ),
    ContractSpec(
        contract_id="AR-SB-02",
        name="AR-SB-02: no trader package imports the safe box",
        kind="forbidden",
        document="SAFE BOX plan (.cache/si-design/PLAN.md) C28, C29, 4.9 TW3, task SI0",
        options={
            "source_modules": TRADER_PACKAGES,
            "forbidden_modules": frozenset({SAFEBOX_PACKAGE}),
        },
        fixture={"trader/execution/leak.py": "import trader_safebox.wire\n"},
        # Indirect imports ARE checked (pinned to False, not merely absent).
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-SB-03",
        name="AR-SB-03: outside the safe box nothing signs, seals or mails",
        kind="forbidden",
        document="SAFE BOX plan (.cache/si-design/PLAN.md) 4.9 TW3, task SI0; P5 AMENDMENT 5 E0",
        options={
            "source_modules": (SB03_SOURCES) | {"trader.positions"},
            "forbidden_modules": SIGNING_AND_MAIL_LIBRARIES,
        },
        fixture={
            "trader/execution/leak.py": (
                "from cryptography.hazmat.primitives.asymmetric import ed25519\n"
            )
        },
        scalars={"allow_indirect_imports": True},
    ),
    ContractSpec(
        contract_id="AR-B-01-VAULT-PRIMITIVES",
        name="AR-B-01: cipher and KDF primitives stay in admin",
        kind="vault_primitive_imports",
        document="Q-SI3-1/A3; Linux L6/L7; SECURITY section 4",
        options={
            "source_modules": (CORE_PACKAGES - {"trader.admin"}) | {"trader.positions"},
            "forbidden_modules": frozenset(
                {
                    "cryptography.hazmat.primitives.ciphers",
                    "cryptography.hazmat.primitives.kdf",
                }
            ),
        },
        fixture={
            "trader/adapters/base/vault_primitive_leak.py": (
                "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\n"
            )
        },
    ),
    ContractSpec(
        contract_id="AR-P-05-DISPATCH",
        name="AR-P-05: dispatch and emergency never reach durable services or engines",
        kind="exact_optional_forbidden",
        document="P5 PLAN 4.1(c), E0; EX-T06 / RC-14",
        options={"source_modules": P5_DISPATCH_SOURCES, "forbidden_modules": P5_DISPATCH_FORBIDDEN},
        fixture={"trader/execution/dispatch.py": "import trader.store\n"},
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-P-05-GUARD",
        name="AR-P-05: protection and reconciliation never call the risk engine",
        kind="exact_optional_forbidden",
        document="P5 PLAN 4.1(c), E0; P4 H5-06 / RK-17",
        options={
            "source_modules": frozenset({"trader.execution.guard", "trader.recon"}),
            "forbidden_modules": frozenset({"trader.risk"}),
        },
        fixture={"trader/execution/guard.py": "import trader.risk\n"},
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-P-05-TRADEFACE",
        name="AR-P-05: only the service composes the private Binance faces",
        kind="forbidden",
        document="P5 PLAN 4.1(c), E0; AMENDMENT 5 (request builders, never a core signer)",
        options={
            "source_modules": (P5_TRADE_FACE_SOURCES) | P11_FRONTIER_SOURCES,
            "forbidden_modules": P5_TRADE_FACE_MODULES,
        },
        fixture={
            "trader/admin/ctl/leak.py": "import trader.adapters.binance.trade_face\n",
            "trader/adapters/binance/trade_face.py": "",
        },
        scalars={"allow_indirect_imports": False, "as_packages": False},
    ),
    ContractSpec(
        contract_id="AR-P-05-VENUES",
        name="AR-P-05: simulation and paper never reach Binance or a database",
        kind="forbidden",
        document="P5 PLAN 4.1(c), E0; C-07 / C-28",
        options={
            "source_modules": frozenset({"trader.adapters.sim", "trader.adapters.paper"}),
            "forbidden_modules": frozenset(
                {"trader.adapters.binance", "sqlite3", "sqlalchemy", "alembic"}
            ),
        },
        fixture={"trader/adapters/sim/leak.py": "import trader.adapters.binance\n"},
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-P-05-INV03",
        name="AR-P-05: AI-facing code ends at an intent and never reaches execution",
        kind="forbidden",
        document="P5 PLAN 4.1(c), E0; INV-03 / AR-L-08",
        options={
            "source_modules": frozenset(
                {
                    "trader.tools",
                    "trader.agent",
                    "trader.learn",
                    "trader_dash",
                    "trader_ctl",
                    "trader_harness",
                    "trader_shim",
                }
            ),
            "forbidden_modules": frozenset(
                {"trader.execution", "trader.adapters.binance.trade_face"}
            ),
        },
        fixture={"trader/tools/leak.py": "import trader.execution\n"},
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-B-10-AGENT",
        name="AR-B-10: the Core brain stays within its declared import boundary",
        kind="forbidden",
        document=".cache/brain-design/PLAN.md B7; AR-B-10-AGENT",
        options={
            "source_modules": frozenset({"trader.agent"}),
            "forbidden_modules": BRAIN_AGENT_FORBIDDEN,
        },
        fixture={"trader/agent/brain/leak.py": "import trader.config\n"},
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-P-10-INTEL",
        name="AR-P-10: intelligence imports only its own package and L0 ports",
        kind="forbidden",
        document="ARCHITECTURE AR-P-10; .cache/p10-design/PLAN.md OP0",
        options={
            "source_modules": frozenset({"trader.intel"}),
            "forbidden_modules": ((CORE_PACKAGES - {"trader.intel"}) | SATELLITES)
            | {"trader.positions"},
        },
        fixture={"trader/intel/leak.py": "import trader.marketdata\n"},
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-P-10-PLANS",
        name="AR-P-10: plans import only their own package and L0 ports",
        kind="forbidden",
        document="ARCHITECTURE AR-P-10; .cache/p10-design/PLAN.md OP0",
        options={
            "source_modules": frozenset({"trader.plans"}),
            "forbidden_modules": ((CORE_PACKAGES - {"trader.plans"}) | SATELLITES)
            | {"trader.positions"},
        },
        fixture={"trader/plans/leak.py": "import trader.execution\n"},
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-P-10-ROOT-ONLY",
        name="AR-P-10: only the service composes intelligence and plans",
        kind="forbidden",
        document="ARCHITECTURE AR-P-10; .cache/p10-design/PLAN.md OP0",
        options={
            "source_modules": (P10_ROOT_ONLY_SOURCES) | P11_FRONTIER_SOURCES,
            "forbidden_modules": P10_ENGINE_TARGETS,
        },
        fixture={"trader/agent/leak.py": "import trader.plans\n"},
        scalars={"allow_indirect_imports": False, "as_packages": False},
    ),
    ContractSpec(
        contract_id="AR-P-11-POSITIONS",
        name="AR-P-11: position management imports only its own package and L0 ports",
        kind="forbidden",
        document="ARCHITECTURE AR-P-11; .cache/p10-design/PLAN.md OP16",
        options={
            "source_modules": frozenset({"trader.positions"}),
            "forbidden_modules": P11_POSITIONS_FORBIDDEN,
        },
        fixture={"trader/positions/leak.py": "import trader.tools\n"},
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-P-12-LABDATA",
        name="AR-P-12: tape ingestion imports only its own package and L0 ports",
        kind="forbidden",
        document="ARCHITECTURE AR-P-12; .cache/p12-design/PLAN.md BT3/4.2",
        options={
            "source_modules": frozenset({"trader.labdata"}),
            "forbidden_modules": P12_LABDATA_FORBIDDEN,
        },
        fixture={"trader/labdata/leak.py": "import trader.tools\n"},
        scalars={"allow_indirect_imports": False},
    ),
    ContractSpec(
        contract_id="AR-P-14-LEARN",
        name="AR-P-14: learning uses L0 ports and the existing Store, bus and configuration",
        kind="forbidden",
        document="ARCHITECTURE AR-P-14; learning PLAN4.2 and LE0/LE4/LE5/LE10/LE11",
        options={
            "source_modules": frozenset({"trader.learn"}),
            "forbidden_modules": P14_LEARN_FORBIDDEN,
        },
        fixture={"trader/learn/leak.py": "import trader.marketdata\n"},
        scalars={"allow_indirect_imports": False},
    ),
)


@dataclass(frozen=True, slots=True)
class Deferred:
    """A documented rule that is not enforced yet."""

    rule_id: str
    document: str
    rule: str
    owning_phase: str
    why_not_now: str


NOT_YET_ENFORCED: tuple[Deferred, ...] = (
    Deferred(
        "private stream path / listenKey allow-list",
        "ARCHITECTURE AR-P-05, AR-FM-02; RECONCILIATION RC-N04",
        "The stream seam admits the PUBLIC and MARKET routes only; a private stream path, a "
        "listenKey request and the user-data stream are reachable only through an explicit "
        "allow-list with its own settings and contract case (Phase 3 refuses all of them by the "
        "SCOPE-STREAM tripwire and the closed StreamRoute / StreamAccess enums).",
        "Phase 5 E9 (AR-P-05)",
        "There is no private stream, no listenKey and no key in Phase 3 (public market data, read "
        "only); the allow-list is data of the Phase 5 user stream and does not exist yet.",
    ),
    Deferred(
        "RK-76 / INV-17",
        "RISK_PORTFOLIO.md RK-76",
        "Evidence, ToolGateway, Scheduler and Trigger have no import path to the benchmark module.",
        "Phase 6 (AR-P-06)",
        "Neither the benchmark module nor those components exist. The RiskEngine part is enforced "
        "from Phase 4 (task R0 of its plan): tests/architecture/test_risk_static.py refuses any "
        "import, name or string with 'bench' in src/trader/risk, src/trader_domain/risk_*.py "
        "and the L0 modules of its DOMAIN_RISK_EXTRA, and the contract AR-P-04-RISK keeps "
        "trader.risk on trader_domain alone.",
    ),
    Deferred(
        "AR-D-01 layers",
        "ARCHITECTURE AR-D-01, section 6",
        "Layers (domain, engines, services, adapters, app) import downwards only: a full "
        "import-linter 'layers' contract over the packages of trader.",
        "Phase 2 (AR-P-02), first inter-package imports; needs the architect's layer map",
        "The documents name five layers but map only trader_domain (L0), the engines "
        "(risk, execution, recon) and adapters to them; inventing the rest would be a design "
        "decision. AR-D-01-ACYC (no cycles) is the part that follows from the text alone.",
    ),
    Deferred(
        "AR-R-01-ENG scope",
        "EXECUTION.md (adapter interface); ARCHITECTURE AR-R-01",
        "Whether ExecEngine and Guard may import the ExchangeAdapter interface in "
        "trader.adapters.base.",
        "Phase 5 E1 (AR-P-05) for execution; answered for risk in Phase 4 (AR-P-04)",
        "Answered for the risk engine in Phase 4 (task R0 of its plan): it takes every input "
        "through L0 ports and values of trader_domain and imports no part of trader.adapters "
        "(AR-R-01-ENG and AR-P-04-RISK, unchanged and new). Still open for execution: AR-R-01 "
        "says engines never import adapters/ and the contract forbids the whole package; "
        "EXECUTION.md says ExecEngine and Guard depend on Adapter without saying where the "
        "interface lives; if it stays in trader.adapters.base the contract needs a documented "
        "narrowing to the concrete adapters.",
    ),
    Deferred(
        "AR-R-01-IND scope",
        "ARCHITECTURE AR-R-01, AR-RV-04; SECURITY SC-D01",
        "Where the ADMIN client shared by ctl and dash lives: AR-R-01 lets a satellite import "
        "trader_domain and third-party packages only, so the shared client and its message "
        "schemas must sit in trader_domain (or be written twice) unless a documented decision "
        "narrows the independence contract.",
        "Phase 5 (AR-P-05, minimal Ctl and AdminApi) and Phase 17 (AR-P-17)",
        "AR-RV-04 leaves the AdminApi transport and IPC type open, and neither client exists.",
    ),
    Deferred(
        "SW-1 / SW-2",
        "ARCHITECTURE AR-D-07 (enforcement line)",
        "Only trader.store opens core.db and market.db read-write; every other opener passes "
        "mode=ro and query_only and never calls wal_checkpoint (a scan of every connection "
        "opener, and a read-write open from dash fails).",
        "single_writer_test of Step 1b (Store opener); dash side in Phase 17 (AR-P-17)",
        "It is the Store opener's own gate (single_writer_test), not part of the boundary test; "
        "dash does not exist yet.",
    ),
    Deferred(
        "AR-B-03 / AR-B-04 channels",
        "ARCHITECTURE AR-B-03, AR-B-04; SECURITY SC-D01",
        "Only the shim calls the TOOL channel, only ctl and dash call the ADMIN channel.",
        "Phase 5 (AR-P-05, AdminApi, Ctl) and Phase 6 (AR-P-06, TOOL)",
        "The IPC modules do not exist.",
    ),
    Deferred(
        "AR-P-13 transport allow-list",
        "ARCHITECTURE AR-P-13",
        "The transport spy permits only the SHADOW allow-list of HTTP methods and paths.",
        "Phase 13 (AR-P-13)",
        "There is no transport and no PaperBroker.",
    ),
    Deferred(
        "AR-SB-03 legacy holders",
        "SAFE BOX plan (.cache/si-design/PLAN.md) 4.9 TW3, C29; P5 AMENDMENT 5 E0",
        "Outside trader_safebox no module signs or seals: the legacy request signer "
        "(trader.adapters.base.transport.signing) and the legacy vault (trader.admin.vault) "
        "become sources of AR-SB-03 (with indirect imports checked) once they are gone.",
        "Phase 5 (AR-P-05; P5 AMENDMENT 5: every signature moves into the safe box) and LX L6 "
        "(the vault is built as trader_safebox/vault)",
        "Both hold cryptography today (the Phase 2 read signer and vault); enforcing the rule on "
        "them now would break the real tree, and the plans move them rather than the contract.",
    ),
    Deferred(
        "PRV-02 provider credential files",
        "AI_PROVIDERS.md PRV-02; GLOSSARY 1.1",
        "The harness never reads a provider credential file.",
        "Phase 6 and Phase 7 (AR-P-06, AR-P-07)",
        "The harness is empty; the path literals to forbid do not exist yet.",
    ),
)
