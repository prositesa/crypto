"""Independent breaking fixtures for the first P5 E0 static guardrail component."""

import ast
import hashlib
from contextlib import nullcontext
from inspect import getsource, getsourcefile
from pathlib import Path
from textwrap import dedent
from typing import TYPE_CHECKING

import pytest

from tests.architecture.rules.exec_static import (
    AUTHORITY,
    CORE_A3_VAULT_AST,
    DISPATCH,
    EXECUTION_ROOTS,
    LEGACY_SIGNING_AST,
    LICENSE,
    VENUE_WRITES,
    is_execution_source,
    scan_exec_boundaries,
    scan_exec_controls,
    scan_signing_boundary,
    signing_findings,
)
from tests.architecture.rules.sources import (
    SRC_ROOT,
    Resolver,
    label_of,
    parse_source,
    python_files,
    scan_text,
)
from trader.config.phase_gate import live_lock_open as native_live_lock_open

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractContextManager

ENGINE = "src/trader/execution/engine.py"


@pytest.mark.parametrize(
    "source",
    [
        "try: work()\nexcept: recover()\n",
        "try: work()\nexcept BaseException: recover()\n",
        (
            "from builtins import BaseException as Crash\n"
            "try: work()\nexcept (ValueError, Crash): recover()\n"
        ),
        "import builtins as b\ntry: work()\nexcept b.BaseException: recover()\n",
    ],
)
def test_a_crash_cannot_be_swallowed(source: str) -> None:
    assert any(row.rule == "EXC-1" for row in scan_text(scan_exec_controls, source, ENGINE))


@pytest.mark.parametrize(
    "source",
    [
        "try: work()\nexcept BaseException: cleanup(); raise\n",
        "try: work()\nexcept BaseException as error:\n    owner.error = error\n    raise\n",
        (
            "try: work()\nexcept BaseException as error:\n"
            "    if cancelled is not None:\n"
            "        raise BaseExceptionGroup('both', [cancelled, error]) from None\n"
            "    raise\n"
        ),
    ],
)
def test_cleanup_that_propagates_the_original_crash_is_valid_work(source: str) -> None:
    source = "def consume():\n" + "".join(
        "    " + line for line in source.splitlines(keepends=True)
    )
    assert scan_text(scan_exec_controls, source, ENGINE) == []


@pytest.mark.parametrize(
    "source",
    [
        "try: work()\nexcept BaseException:\n    if flag: raise\n",
        "try: work()\nexcept BaseException:\n    if flag: return\n    raise\n",
        "try: work()\nexcept BaseException:\n    try: raise\n    finally: return\n",
        "try: work()\nexcept BaseException: raise\nfinally: return\n",
        (
            "try: work()\nexcept BaseException as error:\n"
            "    raise BaseExceptionGroup('lost', [ValueError('other')])\n"
        ),
        (
            "try: work()\nexcept BaseException as error:\n"
            "    error = ValueError('other')\n"
            "    raise BaseExceptionGroup('lost', [error])\n"
        ),
    ],
)
def test_conditional_or_replaced_crashes_are_still_refused(source: str) -> None:
    source = "def consume():\n" + "".join(
        "    " + line for line in source.splitlines(keepends=True)
    )
    assert any(row.rule == "EXC-1" for row in scan_text(scan_exec_controls, source, ENGINE))


@pytest.mark.parametrize(
    "source",
    [
        "import time\ntime.time()",
        "from time import sleep as pause\npause(1)",
        "import time as t\nnow = t.time\nnow()",
        "from datetime import datetime as dt\ndt.now()",
        "import random as r\nr.random()",
        "from random import choice as pick\npick([1])",
        "import uuid\nuuid.uuid4()",
        "from os import urandom as entropy\nentropy(4)",
        "import os\nread = os.urandom\nread(4)",
    ],
)
def test_execution_uses_injected_time_and_deterministic_ids(source: str) -> None:
    assert scan_text(scan_exec_controls, source, ENGINE)


@pytest.mark.parametrize(
    "source",
    [
        "from trader_domain.posture import Rung\nvalue = Rung.LIVE",
        "from trader_domain.posture import CODE_CONSTANTS as c\nvalue = c.margin_type",
        "from trader_domain.posture import CODE_CONSTANTS\nvalue = CODE_CONSTANTS.ceiling_at_start",
        "import bench.plan as p\np.order()",
        "import bench.plan",
        "from bench import intent",
        "from trader_domain.posture import Rung",
        "value = 'bench.intent'",
    ],
)
def test_void_posture_and_bench_inputs_are_refused(source: str) -> None:
    assert scan_text(scan_exec_controls, source, ENGINE)


@pytest.mark.parametrize(
    "source",
    [
        "def decide(clock):\n    return clock.now_utc_ns()",
        "try: work()\nexcept ValueError: recover()",
        "from decimal import Decimal\nvalue = Decimal('0.1')",
        "live_authorization_record = {'consent_id': 'consent'}",
        "label = 'benchmark display'",
    ],
)
def test_injected_sources_and_durable_authorization_are_allowed(source: str) -> None:
    assert scan_text(scan_exec_controls, source, ENGINE) == []


@pytest.mark.parametrize("root", EXECUTION_ROOTS)
def test_every_execution_package_is_covered(root: str) -> None:
    label = root + "module.py"
    assert is_execution_source(label)
    assert scan_text(scan_exec_controls, "try: work()\nexcept: pass", label)


@pytest.mark.parametrize(
    "label",
    [
        "src/trader_domain/exec_ids.py",
        "src/trader_domain/venue_ports.py",
        "src/trader_domain/paper_financial.py",
        "src/trader_domain/paper_cash.py",
        "src/trader_domain/venue_gap.py",
    ],
)
def test_l0_execution_vocabulary_is_covered(label: str) -> None:
    assert scan_text(scan_exec_controls, "import uuid", label)


def test_future_module_rules_do_not_reclassify_other_phases() -> None:
    assert not is_execution_source("src/trader_domain/risk_policy.py")
    assert not is_execution_source("src/trader/execution_extra.py")
    assert scan_text(scan_exec_controls, "import uuid", "src/trader_domain/clock.py") == []


@pytest.mark.parametrize("method", sorted(VENUE_WRITES))
def test_venue_writes_are_confined_to_dispatch(method: str) -> None:
    source = f"venue.{method}(token, request)"
    assert scan_text(scan_exec_boundaries, source, ENGINE)
    assert scan_text(scan_exec_boundaries, source, DISPATCH) == []


def test_binding_a_write_to_a_local_name_does_not_hide_the_call() -> None:
    source = "send = venue.submit_order\nlater = send\nlater(token, request)"
    assert scan_text(scan_exec_boundaries, source, ENGINE)
    assert scan_text(scan_exec_boundaries, source, DISPATCH) == []


@pytest.mark.parametrize(
    ("constructor", "owner"),
    [
        ("DispatchToken", DISPATCH),
        ("LiveLockOpen", LICENSE),
        ("LiveAuthorization", AUTHORITY),
        ("BinanceTradeFace", "src/trader/sys/service/trade_wiring.py"),
        ("BinanceReconReads", "src/trader/sys/service/trade_wiring.py"),
        ("BinanceUserStream", "src/trader/sys/service/trade_wiring.py"),
        ("SignedVenueClient", "src/trader/sys/service/trade_wiring.py"),
        ("SoftwareLiveLock", LICENSE),
    ],
)
def test_capabilities_are_constructed_only_by_their_owner(constructor: str, owner: str) -> None:
    source = f"from example import {constructor} as Make\nMake(value)"
    assert scan_text(scan_exec_boundaries, source, ENGINE)
    owned_source = source
    if constructor == "SignedVenueClient":
        owned_source = (
            "from example import SignedVenueClient as Make\n"
            "from trader.adapters.binance.license import software_live_lock\n"
            "Make(clock, profile_source=profile, live_lock=software_live_lock(check, settings))"
        )
    if constructor == "LiveLockOpen":
        owned_source = (
            "from example import LiveLockOpen\nfrom trader.config import phase_gate\n"
            "from trader.config import keys\n"
            "LiveLockOpen(phase_gate.live_lock_open("
            "passed, settings.get(keys.PHASE_LIVE_REQUIRES)))"
        )
    assert scan_text(scan_exec_boundaries, owned_source, owner) == []
    assert scan_text(scan_exec_boundaries, source, "src/trader/sys/service_extra/trade_wiring.py")


SERVICE = "src/trader/sys/service/trade_wiring.py"


@pytest.mark.parametrize(
    "source",
    [
        "SignedVenueClient(clock, profile_source=profile, live_lock=lock)",
        "SignedVenueClient(clock, profile_source=profile, live_lock=None)",
        "SignedVenueClient(clock, profile_source=profile)",
        (
            "from trader.adapters.binance.license import software_live_lock\n"
            "SignedVenueClient(clock, **options, live_lock=software_live_lock(check, settings))"
        ),
        (
            "from example import software_live_lock\n"
            "SignedVenueClient(clock, profile_source=p, live_lock=software_live_lock(c, s))"
        ),
        (
            "from trader.adapters.binance.license import SoftwareLiveLock\n"
            "SignedVenueClient(clock, profile_source=p, live_lock=SoftwareLiveLock(c, s))"
        ),
    ],
)
def test_the_gate_client_takes_its_live_lock_only_from_the_licence(source: str) -> None:
    assert scan_text(scan_exec_boundaries, source, SERVICE)


@pytest.mark.parametrize(
    "lock",
    [
        "from trader.adapters.binance.license import software_live_lock as lock",
        "from trader.adapters.binance import license as lic\nlock = lic.software_live_lock",
        "import trader.adapters.binance.license as lic\nlock = lic.software_live_lock",
    ],
)
def test_the_gate_client_accepts_the_licence_lock_by_its_native_names(lock: str) -> None:
    source = (
        f"{lock}\nfrom trader.adapters.base.sbox_client import SignedVenueClient\n"
        "SignedVenueClient(clock, profile_source=profile, live_lock=lock(check, settings))"
    )
    assert scan_text(scan_exec_boundaries, source, SERVICE) == []
    assert scan_text(scan_exec_boundaries, source, ENGINE)


@pytest.mark.parametrize(
    "source",
    [
        "from trader.adapters.base.sbox_client import SignedVenueClient",
        "from trader.adapters.base.sbox_client import ChannelFailureError as Failure",
        "import trader.adapters.base.sbox_client",
        "import trader.adapters.base.sbox_client as gate",
        "from trader.adapters.base import sbox_client",
        "from trader.adapters import base\nclient = base.sbox_client.SignedVenueClient",
        "import importlib\nimportlib.import_module('trader.adapters.base.sbox_client')",
    ],
)
def test_the_gate_client_module_is_reached_only_by_the_face_and_the_service(source: str) -> None:
    for outsider in (
        ENGINE,
        DISPATCH,
        LICENSE,
        "src/trader/adapters/binance/recon_reads.py",
        "src/trader/adapters/binance/trade_face_extra.py",
        "src/trader/sys/service_extra/trade_wiring.py",
    ):
        assert scan_text(scan_exec_boundaries, source, outsider), outsider
    for owner in (
        "src/trader/adapters/binance/trade_face.py",
        SERVICE,
        "src/trader/adapters/base/sbox_client.py",
    ):
        assert scan_text(scan_exec_boundaries, source, owner) == [], owner


def test_a_well_formed_gate_client_is_still_constructed_only_by_the_service() -> None:
    """The licence lock is right here, so only the constructor home can refuse."""
    source = (
        "from trader.adapters.base.sbox_client import SignedVenueClient\n"
        "from trader.adapters.binance.license import software_live_lock\n"
        "SignedVenueClient(clock, profile_source=profile, live_lock=software_live_lock(c, s))"
    )
    assert scan_text(scan_exec_boundaries, source, SERVICE) == []
    # Both may import the client module, so the constructor home is the only rule left.
    for outsider in (
        "src/trader/adapters/binance/trade_face.py",
        "src/trader/adapters/base/sbox_client.py",
    ):
        findings = scan_text(scan_exec_boundaries, source, outsider)
        assert [row.detail for row in findings] == [
            "SignedVenueClient is constructed only by the service"
        ], outsider


def test_the_base_adapter_package_alone_does_not_reach_the_gate_client() -> None:
    source = "from trader.adapters.base import license\nlicense.software_phase_check(p, 19)"
    assert scan_text(scan_exec_boundaries, source, ENGINE) == []


def test_dispatch_owner_is_an_exact_file() -> None:
    assert scan_text(scan_exec_boundaries, "DispatchToken(value)", DISPATCH + ".backup.py")


@pytest.mark.parametrize(
    "source",
    [
        "LiveLockOpen(True)",
        "from example import live_lock_open\nLiveLockOpen(live_lock_open(passed, requires))",
        "from trader.config import phase_gate\nLiveLockOpen(phase_gate.live_lock_open(passed, ()))",
        (
            "from trader.config import phase_gate\n"
            "phase_gate.live_lock_open(passed, requires)\nLiveLockOpen()"
        ),
    ],
)
def test_live_lock_requires_the_native_gate_and_the_configured_phase_requirements(
    source: str,
) -> None:
    assert scan_text(scan_exec_boundaries, source, LICENSE)


def test_native_live_lock_origin_is_the_independently_named_config_module() -> None:
    """Bind the real function independently of the static rule's accepted-name literal."""
    assert native_live_lock_open.__module__ == "trader.config.phase_gate"
    assert native_live_lock_open.__qualname__ == "live_lock_open"
    source_file = getsourcefile(native_live_lock_open)
    assert source_file is not None
    assert Path(source_file).resolve() == (SRC_ROOT / "trader/config/phase_gate.py").resolve()


@pytest.mark.parametrize(
    ("module_import", "gate_name"),
    [
        ("from trader.config import phase_gate", "phase_gate.live_lock_open"),
        ("from trader.config import phase_gate as pg", "pg.live_lock_open"),
        ("import trader.config.phase_gate as pg", "pg.live_lock_open"),
        ("import trader.config.phase_gate", "trader.config.phase_gate.live_lock_open"),
        ("from trader.config.phase_gate import live_lock_open", "live_lock_open"),
        ("from trader.config.phase_gate import live_lock_open as gate", "gate"),
    ],
)
def test_live_lock_accepts_the_real_native_module_and_aliases(
    module_import: str, gate_name: str
) -> None:
    # Settings.get(Key[int]) supplies live_requires: int, rather than the key descriptor.
    source = (
        f"{module_import}\nfrom trader.config import keys\n"
        f"LiveLockOpen({gate_name}(passed, settings.get(keys.PHASE_LIVE_REQUIRES)))"
    )
    assert scan_text(scan_exec_boundaries, source, LICENSE) == []


@pytest.mark.parametrize(
    ("module_import", "gate_name"),
    [
        ("from trader_domain import phase_gate", "phase_gate.live_lock_open"),
        ("from trader_domain.phase_gate import live_lock_open as gate", "gate"),
        ("from example import phase_gate", "phase_gate.live_lock_open"),
        ("from trader.config_extra import phase_gate", "phase_gate.live_lock_open"),
        ("from trader.config import phase_gate_extra as pg", "pg.live_lock_open"),
        ("from trader.config.phase_gate import live_lock_open_extra as gate", "gate"),
    ],
)
def test_live_lock_refuses_the_old_namespace_and_native_name_lookalikes(
    module_import: str, gate_name: str
) -> None:
    source = (
        f"{module_import}\nfrom trader.config import keys\n"
        f"LiveLockOpen({gate_name}(passed, settings.get(keys.PHASE_LIVE_REQUIRES)))"
    )
    assert scan_text(scan_exec_boundaries, source, LICENSE)


@pytest.mark.parametrize(
    "source",
    [
        "live_authorized = True",
        "state.live_authorized = True",
        "AuthorityState(live_authorized=True)",
    ],
)
def test_only_authority_sets_live_authorized_true(source: str) -> None:
    assert scan_text(scan_exec_boundaries, source, ENGINE)
    assert scan_text(scan_exec_boundaries, source, AUTHORITY) == []


@pytest.mark.parametrize(
    "source",
    [
        "import hmac\nhmac.digest(key, message, 'sha256')",
        "from hmac import new as make\nmake(key, message, 'sha256')",
        "key.sign(message)",
        "from cryptography.hazmat.primitives import hashes",
        "headers = {'APIKey': key}",
        "headers = [('Authent', value)]",
        "headers = {'x-mbx-apikey': value}",
        "query = {'signature': value}",
        "headers = dict(APIKey=value)",
        "headers['Authent'] = value",
        "headers = [['APIKey', value]]",
        "key_name = 'APIKey'\nheaders = {key_name: value}",
        "key_name = 'APIKey'\nheaders = {key_name: value}\nkey_name = 'Accept'",
        "import hmac\nhmac.HMAC(key, message, 'sha256')",
        "value = response['listenKey']",
    ],
)
def test_only_the_safe_box_signs_or_builds_secret_headers(source: str) -> None:
    assert scan_text(scan_signing_boundary, source, ENGINE)
    assert scan_text(scan_signing_boundary, source, "src/trader_safebox/gate.py") == []


def test_scrubbing_header_names_does_not_construct_a_header() -> None:
    source = "names = ('apikey', 'authent', 'x-mbx-apikey')\n"
    assert scan_text(scan_signing_boundary, source, ENGINE) == []


def test_inherited_read_signers_are_explicit_frozen_migration_debt() -> None:
    assert set(LEGACY_SIGNING_AST) == {
        "src/trader/adapters/base/transport/signing.py",
        "src/trader/adapters/binance/client.py",
    }
    assert LEGACY_SIGNING_AST == {
        "src/trader/adapters/base/transport/signing.py": (
            "1c09417e18247e5966a2c35cb8c4d2609581ed6c8c5918177709e3e26bbead84"
        ),
        "src/trader/adapters/binance/client.py": (
            "3a1c2a121ea0f427fffd9f8f969cea44d3828b2222a0e48b094b227e110ff32f"
        ),
    }
    for label in LEGACY_SIGNING_AST:
        path = SRC_ROOT.parent / label
        tree = parse_source(path.read_bytes(), label)
        assert signing_findings(tree, label), label
        assert scan_signing_boundary(tree, label) == [], label
        copied = "src/trader/execution/copied.py"
        assert scan_signing_boundary(tree, copied), label
        changed = parse_source(path.read_bytes() + b"\nunused = 1\n", label)
        assert scan_signing_boundary(changed, label), label


def test_a3_program_vault_pins_are_exact_and_separate_from_read_signing_debt() -> None:
    """Independent literals bind the two Linux sources accepted in PR18 under user A3."""
    assert CORE_A3_VAULT_AST == {
        "src/trader/admin/vault/keypairs.py": (
            "aa740cd94fd70590172f24d1f4af698fb6e95eb9b2db10af36f1fd46fba76646"
        ),
        "src/trader/admin/vault/fileformat.py": (
            "f606699cadf5d4b38a15d6dc86c64c35547d8decd31ae6bce6115dac1a6d771c"
        ),
    }
    assert not CORE_A3_VAULT_AST.keys() & LEGACY_SIGNING_AST.keys()


@pytest.mark.parametrize(
    ("label", "accepted_ast"),
    [
        (
            "src/trader/admin/vault/keypairs.py",
            "aa740cd94fd70590172f24d1f4af698fb6e95eb9b2db10af36f1fd46fba76646",
        ),
        (
            "src/trader/admin/vault/fileformat.py",
            "f606699cadf5d4b38a15d6dc86c64c35547d8decd31ae6bce6115dac1a6d771c",
        ),
    ],
)
def test_a3_program_vault_allows_only_its_accepted_source_at_its_exact_path(
    label: str, accepted_ast: str
) -> None:
    path = SRC_ROOT.parent / label
    assert path.is_file()
    tree = parse_source(path.read_bytes(), label)
    actual_ast = hashlib.sha256(
        ast.dump(tree, include_attributes=False).encode("utf-8")
    ).hexdigest()
    assert actual_ast == accepted_ast, label
    assert signing_findings(tree, label), label
    assert scan_signing_boundary(tree, label) == [], label
    copied = "src/trader/execution/copied.py"
    assert scan_signing_boundary(tree, copied), label
    for lookalike in (label.removesuffix(".py") + "_copy.py", label + ".backup.py"):
        assert scan_signing_boundary(tree, lookalike), lookalike
    changed = parse_source(path.read_bytes() + b"\nunused = 1\n", label)
    assert scan_signing_boundary(changed, label), label
    other_holder = parse_source("import cryptography\n", label)
    assert signing_findings(other_holder, label), label
    assert scan_signing_boundary(other_holder, label), label


def test_the_real_core_has_no_new_signer_or_secret_header_builder() -> None:
    paths = python_files("src")
    assert len(paths) > len(LEGACY_SIGNING_AST) + len(CORE_A3_VAULT_AST)
    findings = []
    for path in paths:
        label = label_of(path)
        findings.extend(scan_signing_boundary(parse_source(path.read_bytes(), label), label))
    assert findings == [], "\n".join(row.render() for row in findings)


def test_the_real_tree_confines_execution_capabilities_and_venue_writes_to_their_owner() -> None:
    paths = python_files("src")
    assert paths
    findings = [
        row
        for path in paths
        for row in scan_exec_boundaries(
            parse_source(path.read_bytes(), label_of(path)), label_of(path)
        )
    ]
    assert findings == [], "\n".join(row.render() for row in findings)


def test_current_phase5_packages_use_only_allowed_controls() -> None:
    findings = []
    for path in python_files("src"):
        label = label_of(path)
        if is_execution_source(label):
            tree = parse_source(path.read_bytes(), label)
            findings.extend(scan_exec_controls(tree, label))
    assert SRC_ROOT.is_dir()
    assert findings == [], "\n".join(row.render() for row in findings)


_FINANCIAL_CONSTRUCTION = {
    "NativeFinancialStore": (
        "src/trader/risk/durable_repository.py",
        "_issue_native_financial_store",
    ),
    "_issue_native_financial_store": (
        "src/trader/store/repos/risk_publication.py",
        "RiskPublicationRepository.native_binding",
    ),
    "DurableRiskRepository": (
        "src/trader/sys/service/risk_wiring.py",
        "DurableRiskPublication.__init__",
    ),
}


def _financial_target(target: str | None) -> str | None:
    if target in _FINANCIAL_CONSTRUCTION:
        return target
    if target is not None and target.startswith("trader.risk.durable_repository."):
        candidate = target.rsplit(".", 1)[-1]
        if candidate in _FINANCIAL_CONSTRUCTION:
            return candidate
    return None


def _financial_construction(tree: ast.Module, label: str) -> tuple[list[str], dict[str, int]]:
    resolver = Resolver(tree)
    findings: list[str] = []
    counts = dict.fromkeys(_FINANCIAL_CONSTRUCTION, 0)
    stack: list[str] = []

    class Visitor(ast.NodeVisitor):
        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            stack.append(node.name)
            self.generic_visit(node)
            stack.pop()

        def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
            for value in (*node.decorator_list, *node.args.defaults, *node.args.kw_defaults):
                if value is not None:
                    self.visit(value)
            stack.append(node.name)
            for child in node.body:
                self.visit(child)
            stack.pop()

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            self.visit_FunctionDef(node)

        def visit_Call(self, node: ast.Call) -> None:
            name = _financial_target(resolver.qualified(node.func))
            if name is not None:
                counts[name] += 1
                if (label, ".".join(stack)) != _FINANCIAL_CONSTRUCTION[name]:
                    findings.append(f"{label}:{node.lineno}: foreign financial construction {name}")
            self.generic_visit(node)

    Visitor().visit(tree)
    return findings, counts


@pytest.mark.parametrize(
    ("source", "label", "accepted"),
    [
        (
            """
def _issue_native_financial_store():
 return NativeFinancialStore()
""",
            "src/trader/risk/durable_repository.py",
            True,
        ),
        (
            """
from trader.risk.durable_repository import _issue_native_financial_store as mint
class RiskPublicationRepository:
 def native_binding(self):
  return mint()
""",
            "src/trader/store/repos/risk_publication.py",
            True,
        ),
        (
            """
from trader.risk.durable_repository import DurableRiskRepository as Repository
class DurableRiskPublication:
 def __init__(self):
  Repository()
""",
            "src/trader/sys/service/risk_wiring.py",
            True,
        ),
        (
            """
from trader.risk.durable_repository import NativeFinancialStore
NativeFinancialStore()
""",
            "src/trader/sys/service/risk_wiring.py",
            False,
        ),
        (
            """
def copied_issuer():
 return NativeFinancialStore()
""",
            "src/trader/risk/durable_repository.py",
            False,
        ),
        (
            """
from trader.risk.durable_repository import _issue_native_financial_store as mint
class RiskPublicationRepository:
 def foreign(self):
  return mint()
""",
            "src/trader/store/repos/risk_publication.py",
            False,
        ),
        (
            """
from trader.risk.durable_repository import DurableRiskRepository
class Foreign:
 def __init__(self):
  DurableRiskRepository()
""",
            "src/trader/sys/service/risk_wiring.py",
            False,
        ),
        (
            """
from trader.risk.durable_repository import DurableRiskRepository
DurableRiskRepository()
""",
            "src/trader/execution/engine.py",
            False,
        ),
    ],
)
def test_native_financial_store_construction_has_exact_owned_origins(
    source: str, label: str, *, accepted: bool
) -> None:
    findings, counts = _financial_construction(ast.parse(source), label)
    assert sum(counts.values()) == 1
    assert (not findings) is accepted


def test_real_financial_store_constructor_and_issuer_have_exact_single_owned_calls() -> None:
    findings = []
    counts = dict.fromkeys(_FINANCIAL_CONSTRUCTION, 0)
    for path in python_files("src"):
        label = label_of(path)
        rows, observed = _financial_construction(parse_source(path.read_bytes(), label), label)
        findings.extend(rows)
        for name, count in observed.items():
            counts[name] += count
    assert findings == []
    assert counts == dict.fromkeys(_FINANCIAL_CONSTRUCTION, 1)


_PREPARED_CONSTRUCTION = {
    "PreparedEntry": ("src/trader/risk/prepared.py", "_issue_prepared_entry"),
    "_issue_prepared_entry": ("src/trader/risk/engine.py", "RiskEngine.prepare_entry"),
    "_retire_prepared_entry": ("src/trader/risk/engine.py", "RiskEngine.prepare_entry"),
}


def _prepared_construction(tree: ast.Module, label: str) -> tuple[list[str], dict[str, int]]:
    resolver = Resolver(tree)
    findings: list[str] = []
    counts = dict.fromkeys(_PREPARED_CONSTRUCTION, 0)
    stack: list[str] = []

    class Visitor(ast.NodeVisitor):
        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            stack.append(node.name)
            self.generic_visit(node)
            stack.pop()

        def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
            for value in (*node.decorator_list, *node.args.defaults, *node.args.kw_defaults):
                if value is not None:
                    self.visit(value)
            stack.append(node.name)
            for child in node.body:
                self.visit(child)
            stack.pop()

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            self.visit_FunctionDef(node)

        def visit_Call(self, node: ast.Call) -> None:
            target = resolver.qualified(node.func)
            name = target
            if target is not None and target.startswith("trader.risk.prepared."):
                name = target.rsplit(".", 1)[-1]
            if name in _PREPARED_CONSTRUCTION:
                counts[name] += 1
                if (label, ".".join(stack)) != _PREPARED_CONSTRUCTION[name]:
                    findings.append(f"{label}:{node.lineno}: foreign prepared entry origin {name}")
            self.generic_visit(node)

    Visitor().visit(tree)
    return findings, counts


@pytest.mark.parametrize(
    ("source", "label", "accepted"),
    [
        (
            """
def _issue_prepared_entry():
 return PreparedEntry()
""",
            "src/trader/risk/prepared.py",
            True,
        ),
        (
            """
from trader.risk.prepared import _issue_prepared_entry as mint
class RiskEngine:
 async def prepare_entry(self):
  return mint()
""",
            "src/trader/risk/engine.py",
            True,
        ),
        (
            """
from trader.risk.prepared import _retire_prepared_entry as close
class RiskEngine:
 async def prepare_entry(self):
  close()
""",
            "src/trader/risk/engine.py",
            True,
        ),
        (
            """
def copied():
 return PreparedEntry()
""",
            "src/trader/risk/prepared.py",
            False,
        ),
        (
            """
def _issue_prepared_entry():
 return PreparedEntry()
""",
            "src/trader/risk/prepared_extra.py",
            False,
        ),
        (
            """
from trader.risk.prepared import _issue_prepared_entry as mint
class RiskEngine:
 async def evaluate(self):
  return mint()
""",
            "src/trader/risk/engine.py",
            False,
        ),
        (
            """
from trader.risk.prepared import _retire_prepared_entry as close
class RiskEngine:
 async def prepare_entry(self):
  close()
""",
            "src/trader/risk/engine.py.backup.py",
            False,
        ),
    ],
)
def test_native_prepared_entry_issuer_and_lifetime_have_exact_origins(
    source: str, label: str, *, accepted: bool
) -> None:
    findings, counts = _prepared_construction(ast.parse(source), label)
    assert sum(counts.values()) == 1
    assert (not findings) is accepted


def test_real_native_prepared_entry_has_only_the_three_owned_origin_calls() -> None:
    findings: list[str] = []
    counts = dict.fromkeys(_PREPARED_CONSTRUCTION, 0)
    for path in python_files("src"):
        label = label_of(path)
        rows, observed = _prepared_construction(parse_source(path.read_bytes(), label), label)
        findings.extend(rows)
        for name, count in observed.items():
            counts[name] += count
    assert findings == []
    assert counts == dict.fromkeys(_PREPARED_CONSTRUCTION, 1)


_FILL_CONSTRUCTION = {
    "PreparedFill": ("src/trader_domain/exec_publication.py", "_issue_prepared_fill"),
    "_issue_prepared_fill": ("src/trader/execution/oms.py", "OMS.prepare_fill"),
    "NativeOutcomeStore": ("src/trader/risk/durable_repository.py", "_issue_native_outcome_store"),
    "_issue_native_outcome_store": (
        "src/trader/sys/service/oms_publication.py",
        "NativeOmsPublication.__init__",
    ),
}


def _fill_construction(tree: ast.Module, label: str) -> tuple[list[str], dict[str, int]]:
    resolver = Resolver(tree)
    findings: list[str] = []
    counts = dict.fromkeys(_FILL_CONSTRUCTION, 0)
    stack: list[str] = []

    class Visitor(ast.NodeVisitor):
        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            stack.append(node.name)
            self.generic_visit(node)
            stack.pop()

        def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
            for value in (*node.decorator_list, *node.args.defaults, *node.args.kw_defaults):
                if value is not None:
                    self.visit(value)
            stack.append(node.name)
            for child in node.body:
                self.visit(child)
            stack.pop()

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            self.visit_FunctionDef(node)

        def visit_Call(self, node: ast.Call) -> None:
            target = resolver.qualified(node.func)
            name = target
            if target is not None and target.startswith(
                ("trader.risk.durable_repository.", "trader_domain.exec_publication.")
            ):
                name = target.rsplit(".", 1)[-1]
            if name in _FILL_CONSTRUCTION:
                counts[name] += 1
                if (label, ".".join(stack)) != _FILL_CONSTRUCTION[name]:
                    findings.append(f"{label}:{node.lineno}: foreign native fill origin {name}")
            self.generic_visit(node)

    Visitor().visit(tree)
    return findings, counts


@pytest.mark.parametrize(
    ("source", "label", "accepted"),
    [
        (
            "def _issue_prepared_fill():\n return PreparedFill()",
            "src/trader_domain/exec_publication.py",
            True,
        ),
        (
            (
                "from trader_domain.exec_publication import _issue_prepared_fill as mint\n"
                "class OMS:\n def prepare_fill(self):\n  return mint()"
            ),
            "src/trader/execution/oms.py",
            True,
        ),
        (
            "def _issue_native_outcome_store():\n return NativeOutcomeStore()",
            "src/trader/risk/durable_repository.py",
            True,
        ),
        (
            (
                "from trader.risk.durable_repository import _issue_native_outcome_store as mint\n"
                "class NativeOmsPublication:\n def __init__(self):\n  mint()"
            ),
            "src/trader/sys/service/oms_publication.py",
            True,
        ),
        ("def copied():\n return PreparedFill()", "src/trader_domain/exec_publication.py", False),
        (
            "def _issue_prepared_fill():\n return PreparedFill()",
            "src/trader_domain/exec_publication_extra.py",
            False,
        ),
        (
            (
                "from trader_domain.exec_publication import _issue_prepared_fill as mint\n"
                "class OMS:\n def fill(self):\n  return mint()"
            ),
            "src/trader/execution/oms.py",
            False,
        ),
        (
            "def copied():\n return NativeOutcomeStore()",
            "src/trader/risk/durable_repository.py",
            False,
        ),
        (
            (
                "from trader.risk.durable_repository import _issue_native_outcome_store as mint\n"
                "class NativeOmsPublication:\n def __init__(self):\n  mint()"
            ),
            "src/trader/sys/service/oms_publication.py.backup.py",
            False,
        ),
    ],
)
def test_native_fill_data_and_publication_have_exact_issuer_origins(
    source: str, label: str, *, accepted: bool
) -> None:
    findings, counts = _fill_construction(ast.parse(source), label)
    assert sum(counts.values()) == 1
    assert (not findings) is accepted


def test_real_native_fill_issuers_have_only_four_exact_owned_calls() -> None:
    findings: list[str] = []
    counts = dict.fromkeys(_FILL_CONSTRUCTION, 0)
    for path in python_files("src"):
        label = label_of(path)
        rows, observed = _fill_construction(parse_source(path.read_bytes(), label), label)
        findings.extend(rows)
        for name, count in observed.items():
            counts[name] += count
    assert findings == []
    assert counts == dict.fromkeys(_FILL_CONSTRUCTION, 1)


_ORDER_OUTCOME_CONSTRUCTION = {
    "PreparedOrderOutcome": (
        "src/trader_domain/exec_publication.py",
        "_issue_prepared_order_outcome",
    ),
    "_issue_prepared_order_outcome": ("src/trader/execution/oms.py", "OMS.prepare_order_outcome"),
    "NativeOrderOutcomeStore": (
        "src/trader/risk/durable_repository.py",
        "_issue_native_order_outcome_store",
    ),
    "_issue_native_order_outcome_store": (
        "src/trader/sys/service/oms_publication.py",
        "NativeOmsPublication.__init__",
    ),
}


def _order_outcome_construction(tree: ast.Module, label: str) -> tuple[list[str], dict[str, int]]:
    resolver = Resolver(tree)
    findings: list[str] = []
    counts = dict.fromkeys(_ORDER_OUTCOME_CONSTRUCTION, 0)
    stack: list[str] = []

    class Visitor(ast.NodeVisitor):
        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            stack.append(node.name)
            self.generic_visit(node)
            stack.pop()

        def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
            for value in (*node.decorator_list, *node.args.defaults, *node.args.kw_defaults):
                if value is not None:
                    self.visit(value)
            stack.append(node.name)
            for child in node.body:
                self.visit(child)
            stack.pop()

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            self.visit_FunctionDef(node)

        def visit_Call(self, node: ast.Call) -> None:
            target = resolver.qualified(node.func)
            name = target
            if target is not None and target.startswith(
                ("trader.risk.durable_repository.", "trader_domain.exec_publication.")
            ):
                name = target.rsplit(".", 1)[-1]
            if name in _ORDER_OUTCOME_CONSTRUCTION:
                counts[name] += 1
                if (label, ".".join(stack)) != _ORDER_OUTCOME_CONSTRUCTION[name]:
                    findings.append(
                        f"{label}:{node.lineno}: foreign native order outcome origin {name}"
                    )
            self.generic_visit(node)

    Visitor().visit(tree)
    return findings, counts


@pytest.mark.parametrize(
    ("source", "label", "accepted"),
    [
        (
            "def _issue_prepared_order_outcome():\n return PreparedOrderOutcome()",
            "src/trader_domain/exec_publication.py",
            True,
        ),
        (
            (
                "from trader_domain.exec_publication import _issue_prepared_order_outcome as mint\n"
                "class OMS:\n def prepare_order_outcome(self):\n  return mint()"
            ),
            "src/trader/execution/oms.py",
            True,
        ),
        (
            "def _issue_native_order_outcome_store():\n return NativeOrderOutcomeStore()",
            "src/trader/risk/durable_repository.py",
            True,
        ),
        (
            (
                "from trader.risk.durable_repository import "
                "_issue_native_order_outcome_store as mint\n"
                "class NativeOmsPublication:\n def __init__(self):\n  mint()"
            ),
            "src/trader/sys/service/oms_publication.py",
            True,
        ),
        (
            "def copied():\n return PreparedOrderOutcome()",
            "src/trader_domain/exec_publication.py",
            False,
        ),
        (
            "def _issue_prepared_order_outcome():\n return PreparedOrderOutcome()",
            "src/trader_domain/exec_publication_extra.py",
            False,
        ),
        (
            (
                "from trader_domain.exec_publication import _issue_prepared_order_outcome as mint\n"
                "class OMS:\n def outcome(self):\n  return mint()"
            ),
            "src/trader/execution/oms.py",
            False,
        ),
        (
            "def copied():\n return NativeOrderOutcomeStore()",
            "src/trader/risk/durable_repository.py",
            False,
        ),
        (
            (
                "from trader.risk.durable_repository import "
                "_issue_native_order_outcome_store as mint\n"
                "class NativeOmsPublication:\n def __init__(self):\n  mint()"
            ),
            "src/trader/sys/service/oms_publication.py.backup.py",
            False,
        ),
    ],
)
def test_native_order_outcome_data_and_binding_have_exact_issuer_origins(
    source: str, label: str, *, accepted: bool
) -> None:
    findings, counts = _order_outcome_construction(ast.parse(source), label)
    assert sum(counts.values()) == 1
    assert (not findings) is accepted


def test_real_native_order_outcome_issuers_have_only_four_exact_owned_calls() -> None:
    findings: list[str] = []
    counts = dict.fromkeys(_ORDER_OUTCOME_CONSTRUCTION, 0)
    for path in python_files("src"):
        label = label_of(path)
        rows, observed = _order_outcome_construction(parse_source(path.read_bytes(), label), label)
        findings.extend(rows)
        for name, count in observed.items():
            counts[name] += count
    assert findings == []
    assert counts == dict.fromkeys(_ORDER_OUTCOME_CONSTRUCTION, 1)


@pytest.mark.parametrize(
    "source",
    [
        (
            "try: work()\nexcept BaseException as original:\n    try: cleanup()\n    e"
            "xcept BaseException as closing: raise BaseExceptionGroup('both', [orig"
            "inal, closing])\n    raise\n"
        ),
        (
            "try: work()\nexcept BaseException as original:\n    try: cleanup()\n    e"
            "xcept ValueError: note()\n    else: note()\n    finally: release()\n    r"
            "aise\n"
        ),
        (
            "try: work()\nexcept BaseException:\n    tr"
            "y: cleanup()\n    finally: release()\n    "
            "raise\n"
        ),
        "try: work()\nexcept BaseException:\n    try: return\n    finally: raise\n",
        (
            "try: work()\nexcept BaseException as original:\n    try: cleanup()\n    e"
            "xcept BaseException as closing:\n        try: record()\n        finally:"
            " raise BaseExceptionGroup('both', [original, closing])\n    raise\n"
        ),
    ],
)
def test_original_crash_survives_cleanup_try_else_and_finally(source: str) -> None:
    wrapped = "def consume():\n" + "".join(
        "    " + line for line in source.splitlines(keepends=True)
    )
    assert scan_text(scan_exec_controls, wrapped, ENGINE) == []


@pytest.mark.parametrize(
    "source",
    [
        "try: work()\nexcept BaseException:\n    try: cleanup()\n    finally: pass\n",
        (
            "try: work()\nexcept BaseException:\n    tr"
            "y: cleanup()\n    except ValueError: retu"
            "rn\n    raise\n"
        ),
        "try: work()\nexcept BaseException:\n    try: cleanup()\n    finally: return\n    raise\n",
        "try: work()\nexcept BaseException:\n    try: raise\n    except BaseException: pass\n",
        (
            "try: work()\nexcept BaseException as original:\n    try: cleanup()\n    e"
            "xcept BaseException as closing: raise BaseExceptionGroup('lost', [clos"
            "ing])\n    raise\n"
        ),
        (
            "try: work()\nexcept BaseException:\n    try: cleanup()\n    except ValueE"
            "rror: pass\n    else: return\n    raise\n"
        ),
        (
            "try: work()\nexcept BaseException:\n    tr"
            "y: raise\n    finally: raise ValueError('"
            "replacement')\n"
        ),
        (
            "try: work()\nexcept BaseException: raise\nfinally:\n    try: cleanup()\n  "
            "  except ValueError: return\n"
        ),
    ],
)
def test_cleanup_flow_cannot_hide_a_crash_behind_try_or_an_unreachable_tail(source: str) -> None:
    wrapped = "def consume():\n" + "".join(
        "    " + line for line in source.splitlines(keepends=True)
    )
    assert any(row.rule == "EXC-1" for row in scan_text(scan_exec_controls, wrapped, ENGINE))


def _shadowed_cleanup_fixture(
    work_error: BaseException,
    cleanup_error: BaseException,
) -> None:
    try:
        raise work_error  # noqa: TRY301 -- Intentional crash-flow fixture.
    except BaseException as error:  # noqa: BLE001, F841 -- Intentional crash-flow fixture.
        try:
            raise cleanup_error  # noqa: TRY301 -- Intentional crash-flow fixture.
        except BaseException as error:  # noqa: BLE001 -- Intentional crash-flow fixture.
            raise BaseExceptionGroup(("cleanup only"), [error, error])  # noqa: B904 -- Intentional crash-flow fixture.


_SHADOWED_CLEANUP_SOURCE = dedent(getsource(_shadowed_cleanup_fixture))


def _outer_bare_shadow_fixture(
    work_error: BaseException,
    cleanup: "Callable[[], None]",
    recorded: list[BaseException],
) -> None:
    try:
        raise work_error  # noqa: TRY301 -- Intentional crash-flow fixture.
    except BaseException as error:  # noqa: F841 -- Intentional crash-flow fixture.
        try:
            cleanup()
        except ValueError as error:
            recorded.append(error)
        raise


_OUTER_BARE_SHADOW_SOURCE = dedent(getsource(_outer_bare_shadow_fixture))


def _filtered_group_fixture(
    work_error: BaseException,
    cleanup_error: BaseException,
) -> None:
    try:
        raise work_error  # noqa: TRY301 -- Intentional crash-flow fixture.
    except BaseException as error:  # noqa: BLE001 -- Intentional crash-flow fixture.
        try:
            raise BaseExceptionGroup("both", [error, cleanup_error])
        except* ValueError:
            pass


_FILTERED_GROUP_SOURCE = dedent(getsource(_filtered_group_fixture))


def _reraised_subgroup_fixture(
    work_error: BaseException,
    cleanup_error: BaseException,
) -> None:
    try:
        raise work_error  # noqa: TRY301 -- Intentional crash-flow fixture.
    except BaseException as error:  # noqa: BLE001 -- Intentional crash-flow fixture.
        try:
            raise BaseExceptionGroup("both", [error, cleanup_error])
        except* ValueError:  # noqa: TRY203 -- Intentional crash-flow fixture.
            raise


_RERAISED_SUBGROUP_SOURCE = dedent(getsource(_reraised_subgroup_fixture))


def _crash_from_fixture(operation: "Callable[[], None]") -> BaseException:
    with pytest.raises((ValueError, RuntimeError, BaseExceptionGroup)) as failure:
        operation()
    return failure.value


def test_a_shadowed_cleanup_name_cannot_stand_for_the_original_work_error() -> None:
    work_error: BaseException = ValueError("work")
    cleanup_error: BaseException = RuntimeError("cleanup")
    failure = _crash_from_fixture(
        lambda: _shadowed_cleanup_fixture(work_error, cleanup_error),
    )
    assert isinstance(failure, BaseExceptionGroup)
    assert failure.exceptions == (cleanup_error, cleanup_error)
    assert work_error not in failure.exceptions
    assert any(
        row.rule == "EXC-1"
        for row in scan_text(scan_exec_controls, _SHADOWED_CLEANUP_SOURCE, ENGINE)
    )


def test_outer_bare_raise_keeps_its_actual_error_after_a_shadowed_cleanup_binding() -> None:
    work_error: BaseException = RuntimeError("work")
    cleanup_error: BaseException = ValueError("reported cleanup")
    recorded: list[BaseException] = []

    def cleanup() -> None:
        raise cleanup_error

    failure = _crash_from_fixture(
        lambda: _outer_bare_shadow_fixture(work_error, cleanup, recorded),
    )
    assert failure is work_error
    assert recorded == [cleanup_error]
    assert scan_text(scan_exec_controls, _OUTER_BARE_SHADOW_SOURCE, ENGINE) == []


def test_except_star_cannot_hide_a_removed_original_leaf_behind_a_remaining_error() -> None:
    work_error: BaseException = ValueError("work")
    cleanup_error: BaseException = RuntimeError("cleanup")
    failure = _crash_from_fixture(
        lambda: _filtered_group_fixture(work_error, cleanup_error),
    )
    assert isinstance(failure, BaseExceptionGroup)
    assert failure.exceptions == (cleanup_error,)
    assert failure.subgroup(ValueError) is None
    assert any(
        row.rule == "EXC-1" for row in scan_text(scan_exec_controls, _FILTERED_GROUP_SOURCE, ENGINE)
    )


def test_except_star_that_reraises_every_selected_subgroup_keeps_both_errors() -> None:
    work_error: BaseException = ValueError("work")
    cleanup_error: BaseException = RuntimeError("cleanup")
    failure = _crash_from_fixture(
        lambda: _reraised_subgroup_fixture(work_error, cleanup_error),
    )
    assert isinstance(failure, BaseExceptionGroup)
    assert failure.subgroup(ValueError) is not None
    assert failure.subgroup(RuntimeError) is not None
    assert scan_text(scan_exec_controls, _RERAISED_SUBGROUP_SOURCE, ENGINE) == []


def _filtered_finally_fixture(
    work_error: BaseException,
    cleanup_error: BaseException,
) -> None:
    try:
        raise work_error  # noqa: TRY301 -- Intentional crash-flow fixture.
    except BaseException as error:  # noqa: BLE001 -- Intentional crash-flow fixture.
        try:
            try:
                raise BaseExceptionGroup("both", [error, cleanup_error])
            except* ValueError:
                pass
        finally:
            raise


_FILTERED_FINALLY_SOURCE = dedent(getsource(_filtered_finally_fixture))


def _for_new_error_finally_fixture(
    work_error: BaseException,
    cleanup_error: BaseException,
    _original_context: "AbstractContextManager[None]",
) -> None:
    try:
        raise work_error  # noqa: TRY301 -- Intentional crash-flow fixture.
    except BaseException:  # noqa: BLE001 -- Intentional crash-flow fixture.
        try:
            for _ in (None,):
                raise cleanup_error
        finally:
            raise


_FOR_NEW_ERROR_FINALLY_SOURCE = dedent(getsource(_for_new_error_finally_fixture))


def _with_new_error_finally_fixture(
    work_error: BaseException,
    cleanup_error: BaseException,
    original_context: "AbstractContextManager[None]",
) -> None:
    try:
        raise work_error  # noqa: TRY301 -- Intentional crash-flow fixture.
    except BaseException:  # noqa: BLE001 -- Intentional crash-flow fixture.
        try:
            with original_context:
                raise cleanup_error
        finally:
            raise


_WITH_NEW_ERROR_FINALLY_SOURCE = dedent(getsource(_with_new_error_finally_fixture))


def _unknown_finally_original_group_fixture(
    work_error: BaseException,
    cleanup_error: BaseException,
) -> None:
    try:
        raise work_error  # noqa: TRY301 -- Intentional crash-flow fixture.
    except BaseException as error:  # noqa: BLE001 -- Intentional crash-flow fixture.
        try:
            for _ in (None,):
                raise cleanup_error
        finally:
            raise BaseExceptionGroup("kept", [error, cleanup_error])


_UNKNOWN_FINALLY_ORIGINAL_GROUP_SOURCE = dedent(getsource(_unknown_finally_original_group_fixture))


def test_bare_finally_cannot_restore_an_original_leaf_removed_by_except_star() -> None:
    work_error: BaseException = ValueError("work")
    cleanup_error: BaseException = RuntimeError("cleanup")
    failure = _crash_from_fixture(
        lambda: _filtered_finally_fixture(work_error, cleanup_error),
    )
    assert isinstance(failure, BaseExceptionGroup)
    assert failure.exceptions == (cleanup_error,)
    assert failure.subgroup(ValueError) is None
    assert any(
        row.rule == "EXC-1"
        for row in scan_text(scan_exec_controls, _FILTERED_FINALLY_SOURCE, ENGINE)
    )


@pytest.mark.parametrize(
    ("source", "operation"),
    [
        (_FOR_NEW_ERROR_FINALLY_SOURCE, _for_new_error_finally_fixture),
        (_WITH_NEW_ERROR_FINALLY_SOURCE, _with_new_error_finally_fixture),
    ],
)
def test_bare_finally_cannot_relabel_a_new_error_inside_an_unmodeled_compound(
    source: str,
    operation: "Callable[[BaseException, BaseException, AbstractContextManager[None]], None]",
) -> None:
    work_error: BaseException = ValueError("work")
    cleanup_error: BaseException = RuntimeError("cleanup")
    failure = _crash_from_fixture(
        lambda: operation(work_error, cleanup_error, nullcontext()),
    )
    assert failure is cleanup_error
    assert failure is not work_error
    assert any(row.rule == "EXC-1" for row in scan_text(scan_exec_controls, source, ENGINE))


def test_explicit_final_group_can_keep_the_original_after_an_unmodeled_compound() -> None:
    work_error: BaseException = ValueError("work")
    cleanup_error: BaseException = RuntimeError("cleanup")
    failure = _crash_from_fixture(
        lambda: _unknown_finally_original_group_fixture(work_error, cleanup_error),
    )
    assert isinstance(failure, BaseExceptionGroup)
    assert failure.exceptions == (work_error, cleanup_error)
    assert scan_text(scan_exec_controls, _UNKNOWN_FINALLY_ORIGINAL_GROUP_SOURCE, ENGINE) == []
