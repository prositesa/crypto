"""Neutral public settings/output and optional native static-book construction.

Fresh interpreters prove the public import path loads no credential implementation. Native
account cases at the end require the product's Linux runtime; no platform stub or skip is used.
"""

import io
import json
import subprocess
import sys
from decimal import Decimal
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from trader.admin.ctl.output import StreamSink
from trader.admin.ctl.public_settings import RegistryDefaults, production_read_settings
from trader.config import keys
from trader.config.secret_scan import REDACTED


def _fresh(code: str) -> Any:
    result = subprocess.run(
        [sys.executable, "-I", "-c", code],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize(
    "module",
    [
        "trader.admin.ctl.entry",
        "trader.admin.ctl.public_settings",
        "trader.admin.ctl.market_wiring",
        "trader.admin.ctl.market_real_wiring",
        "trader.admin.ctl.clock_service",
    ],
)
def test_public_dependency_imports_load_no_credentials_in_a_fresh_interpreter(module: str) -> None:
    result = _fresh(
        "import importlib,json,sys\n"
        f"importlib.import_module({module!r})\n"
        "bad=[m for m in sys.modules if m.startswith(('trader.admin.vault',"
        "'trader_safebox','cryptography')) or '.signing' in m or '.read_adapter' in m]\n"
        "print(json.dumps(bad))\n"
    )
    assert result == []


@pytest.mark.parametrize("module_route", [False, True], ids=["entry", "python-m"])
@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        (["market"], 2),
        (["risk", "limits"], 0),
        (["risk", "bogus"], 2),
        (["market", "--vault-key-fd", "3"], 2),
        (["--vault-key-fd", "3", "exchange", "ping"], 2),
        (["key", "list"], 2),
        (["exchange", "status"], 2),
    ],
)
def test_actual_public_entry_and_module_routes_load_no_custody_or_read_a_key_fd(
    module_route: bool, arguments: list[str], expected: int
) -> None:
    result = _fresh(
        "import io,json,os,runpy,sys\n"
        "from trader.admin.ctl import entry\n"
        "def forbidden(*args,**kwargs): raise AssertionError('public custody operation')\n"
        "assert not hasattr(entry,'guard_process') and not hasattr(entry,'production_vault')\n"
        "os.read=forbidden\n"
        "out,err=io.StringIO(),io.StringIO()\n"
        "sys.stdout,sys.stderr=out,err\n"
        f"arguments={arguments!r}\n"
        f"if {module_route!r}:\n"
        " sys.argv=['ctl',*arguments]\n"
        " try: runpy.run_module('trader.admin.ctl',run_name='__main__')\n"
        " except SystemExit as ended: code=ended.code\n"
        "else: code=entry.main(arguments)\n"
        "bad=[m for m in sys.modules if m.startswith(('trader.admin.vault',"
        "'trader_safebox','cryptography')) or '.signing' in m or '.read_adapter' in m]\n"
        "sys.__stdout__.write(json.dumps([code,bad,out.getvalue(),err.getvalue()]))\n"
    )
    assert result[0] == expected
    assert result[1] == []
    if expected == 0:
        assert result[2].startswith("RISK LIMITS")
        assert result[3] == ""
    else:
        assert result[2] == ""
        assert result[3]


def test_signing_exports_remain_lazy_and_keep_the_original_class_identity() -> None:
    result = _fresh(
        "import json,sys\n"
        "import trader.adapters.base.transport as t\n"
        "before='trader.adapters.base.transport.signing' in sys.modules\n"
        "try: getattr(t,'no_such_public_export')\n"
        "except AttributeError: pass\n"
        "else: raise AssertionError('unknown export accepted')\n"
        "unknown='trader.adapters.base.transport.signing' in sys.modules\n"
        "from trader.adapters.base.transport import RequestSigner\n"
        "from trader.adapters.base.transport.signing import RequestSigner as Native\n"
        "print(json.dumps([before,unknown,RequestSigner is Native,t.RequestSigner is Native]))\n"
    )
    assert result == [False, False, True, True]


def test_late_public_signer_replacement_never_receives_native_client_trust() -> None:
    result = _fresh(
        "import json\n"
        "import trader.adapters.base.transport as t\n"
        "import trader.adapters.base.transport.signing as signing\n"
        "from trader.adapters.binance.client import ReadClient\n"
        "from trader.adapters.binance.settings import BinanceReadSettings\n"
        "calls=[]\n"
        "class Foreign:\n"
        " def require_time_source(self,source): calls.append('foreign')\n"
        "signing.RequestSigner=Foreign\n"
        "t.RequestSigner=Foreign\n"
        "settings=BinanceReadSettings(futures_origin='https://fixture.example.invalid')\n"
        "transport=object()\n"
        "handler=lambda:None\n"
        "client=ReadClient(settings=settings,transport=transport,budgets={},"
        "signer=Foreign(),on_clock_refused=handler)\n"
        "try:\n"
        " client.require_clock_binding(settings=settings,transport=transport,"
        "on_clock_refused=handler,time_source=object())\n"
        "except TypeError: rejected=True\n"
        "else: rejected=False\n"
        "print(json.dumps([rejected,calls]))\n"
    )
    assert result == [True, []]


def test_signed_factory_holds_original_constructor_before_a_key_callback_replaces_exports() -> None:
    result = _fresh(
        "import json,sys\n"
        f"sys.path.insert(0,{str(PROJECT_ROOT)!r})\n"
        "from tests.unit.ctl.test_clock_hooks import native_rig\n"
        "from trader.adapters.binance.adapter import ReadCredentials\n"
        "import trader.adapters.base.transport as transport\n"
        "import trader.adapters.base.transport.signing as signing\n"
        "from trader.adapters.base.transport.secret import Secret\n"
        "original=signing.RequestSigner\n"
        "foreign=[]\n"
        "class Foreign:\n"
        " def __init__(self,*args): foreign.append('constructed')\n"
        "class CallbackKey:\n"
        " def __getattribute__(self,name):\n"
        "  if name=='sign':\n"
        "   signing.RequestSigner=Foreign\n"
        "   transport.RequestSigner=Foreign\n"
        "  return object.__getattribute__(self,name)\n"
        " def sign(self,payload): raise AssertionError('no signing during construction')\n"
        "rig=native_rig()\n"
        "credentials=ReadCredentials(signing_key=CallbackKey(),api_key=Secret('SYNTHETIC-KEY'))\n"
        "client=rig.bundle.new_signed_read_client(credentials=credentials)\n"
        "print(json.dumps([type(client._signer) is original,foreign,"
        "len(rig.transport.requests)]))\n"
    )
    assert result == [True, [], 0]


def test_public_settings_retain_registry_numbers_and_disable_spot_and_implicit_sync() -> None:
    settings = production_read_settings(RegistryDefaults())
    assert settings.spot_origin is None
    assert settings.sync_clock_on_connect is False
    assert settings.recv_window_ms == keys.EXEC_RECV_WINDOW_MS.default.value
    assert settings.ip_weight_fraction == keys.RATE_IP_WEIGHT_FRACTION.default.value
    assert settings.clock_policy.offset_alarm_ms == keys.TIME_OFFSET_ALARM_MS.default.value
    assert settings.clock_policy.resync_interval_s == keys.TIME_RESYNC_INTERVAL_S.default.value


def test_former_composition_roots_reexport_the_same_public_helpers() -> None:
    # Credentialed root compatibility is tested separately from the fresh public import closure.
    from trader.admin.ctl import market_real_wiring, public_settings, real_wiring  # noqa: PLC0415

    assert market_real_wiring.production_read_settings is production_read_settings
    for name in (
        "PRODUCTION_FUTURES_ORIGIN",
        "PRODUCTION_SPOT_ORIGIN",
        "PRODUCTION_COIN_M_ORIGIN",
        "RegistryDefaults",
        "ConfigValues",
        "read_settings",
    ):
        assert getattr(real_wiring, name) is getattr(public_settings, name)


@pytest.mark.parametrize(
    ("line", "printed"),
    [
        ("ordinary public line", "ordinary public line"),
        ("-----BEGIN PUBLIC KEY-----", "-----BEGIN PUBLIC KEY-----"),
        ("-----BEGIN RSA PRIVATE KEY-----", REDACTED),
    ],
)
def test_public_output_redacts_only_a_private_pem_header(line: str, printed: str) -> None:
    new = io.StringIO()
    StreamSink(new).line(line)
    assert new.getvalue() == printed + "\n"


def test_native_static_positions_are_seeded_by_the_same_native_owner_before_genesis() -> None:
    # The real factory is Linux-only. The parent selects that supported leg explicitly.
    from tests.unit.ctl.test_virtual_account_wiring import _args  # noqa: PLC0415
    from tests.unit.ctl.virtual_account_support import run  # noqa: PLC0415
    from tests.unit.risk.input_support import make_position  # noqa: PLC0415
    from trader.admin.ctl.virtual_account import build_virtual_account_runtime  # noqa: PLC0415
    from trader_domain.venues import VenueId  # noqa: PLC0415
    from trader_domain.virtual_account import VirtualStaticPosition  # noqa: PLC0415

    row = VirtualStaticPosition(
        held=make_position(),
        contract_size=None,
        margin_usd_price=Decimal(1),
        predicted_funding_rate=Decimal(0),
        last_funding_rate=Decimal(0),
    )
    args = _args()
    result = run(build_virtual_account_runtime(**args, static_positions=(row,)))
    assert result.clock_bundle.repository.virtual_account(args["book"]) is result.account
    assert result.account.capture() == result.genesis
    account = result.account.account(args["book"], VenueId.BINANCE)
    assert account is not None
    assert len(account.positions) == 1
    assert account.positions[0].quantity == row.held.quantity
    original_quantity = row.held.quantity
    row.held.__dict__["quantity"] = Decimal(99)
    detached = result.account.account(args["book"], VenueId.BINANCE)
    assert detached is not None
    assert detached.positions[0].quantity == original_quantity
    assert args["transport"].paths() == ["/fapi/v1/time"]
    assert not args["transport"].closed


@pytest.mark.parametrize("bad", [[], (object(),)])
def test_native_static_positions_reject_non_native_data_before_probe(bad: Any) -> None:
    from tests.unit.ctl.test_virtual_account_wiring import _args  # noqa: PLC0415
    from tests.unit.ctl.virtual_account_support import run  # noqa: PLC0415
    from trader.admin.ctl.virtual_account import build_virtual_account_runtime  # noqa: PLC0415

    args = _args()
    with pytest.raises((TypeError, ValueError)):
        run(build_virtual_account_runtime(**args, static_positions=bad))
    assert args["clock"].trace == []
    assert args["transport"].paths() == []
