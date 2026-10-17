"""Dynamic audit: does the ``market`` group read the environment, build the Vault or call win32cred?

Runs the REAL entry point (``entry.main``) of the COPY for ``market universe`` and ``market check``
against loopback stand-ins of the exchange (the REST fakes and the scripted WebSocket servers of
the repository's own tests), with every read of ``os.environ`` recorded together with its stack,
every function of ``win32cred`` replaced by a recorder, and ``WindowsVault.__init__`` recorded.
The production wiring function is ALSO called once (it reads the registry defaults), and the TLS
context of production is built once, both under the recorder. No live network is touched.

Run: python -I -X utf8 env_vault_audit.py
"""

import io
import os
import sys
import threading
import traceback
from pathlib import Path

WORK = Path(__file__).resolve().parent / "work2"
sys.path[:0] = [str(WORK / "src"), str(WORK)]

SRC = str(WORK / "src")
PHASE = ["startup"]
READS: list[tuple[str, str, str, str]] = []  # phase, key, innermost file:line, our frame or ''


def _record(key: object) -> None:
    stack = traceback.extract_stack()[:-2]
    ours = [f for f in stack if f.filename.startswith(SRC)]
    readers = [f for f in stack if not (f.filename.startswith("<frozen") or f.filename.endswith(("os.py", "_collections_abc.py")))]
    inner = readers[-1] if readers else None
    where = (f"{inner.filename.split('site-packages')[-1].split('Lib')[-1][-48:]}:{inner.lineno}" if inner else "?")
    our = f"{Path(ours[-1].filename).relative_to(WORK).as_posix()}:{ours[-1].lineno}" if ours else ""
    READS.append((PHASE[0], str(key), where, our + f" [{threading.current_thread().name}]"))


class RecordingEnviron(type(os.environ)):  # type: ignore[misc]
    def __getitem__(self, key):  # type: ignore[no-untyped-def]
        _record(key)
        return super().__getitem__(key)

    def __contains__(self, key):  # type: ignore[no-untyped-def]
        _record(key)
        return super().__contains__(key)

    def __iter__(self):  # type: ignore[no-untyped-def]
        _record("<iterate all>")
        return super().__iter__()

    def copy(self):  # type: ignore[no-untyped-def]
        _record("<copy all>")
        return super().copy()


os.environ.__class__ = RecordingEnviron

CRED_CALLS: list[str] = []
import win32cred  # noqa: E402

for _name in dir(win32cred):
    _value = getattr(win32cred, _name)
    if callable(_value) and not isinstance(_value, type):

        def _make(name: str):  # type: ignore[no-untyped-def]
            def _rec(*args: object, **kwargs: object) -> object:
                CRED_CALLS.append(f"{PHASE[0]}: win32cred.{name}")
                raise RuntimeError("win32cred call refused by the audit")

            return _rec

        setattr(win32cred, _name, _make(_name))

PHASE[0] = "import entry"
from trader.admin.ctl import entry  # noqa: E402
from trader.admin.vault import windows as vault_windows  # noqa: E402

VAULT_BUILT: list[str] = []
_original_init = vault_windows.WindowsVault.__init__


def _vault_init(self, *args, **kwargs):  # type: ignore[no-untyped-def]
    VAULT_BUILT.append(PHASE[0])
    return _original_init(self, *args, **kwargs)


vault_windows.WindowsVault.__init__ = _vault_init  # type: ignore[method-assign]

PHASE[0] = "import loopback kit"
from tests.unit.binance_read.rig import loopback_rig  # noqa: E402
from tests.unit.ctl.test_market_loopback_hub import LoopbackStreams, serve_rest  # noqa: E402
from trader.adapters.base.transport.tls import build_tls_context  # noqa: E402
from trader.admin.ctl.market_real_wiring import (  # noqa: E402
    BinanceMarketWiring,
    production_market_config,
    production_read_settings,
)


def run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = out, err
    try:
        code = entry.main(argv)
    finally:
        sys.stdout, sys.stderr = old
    return code, out.getvalue(), err.getvalue()


def main() -> None:
    PHASE[0] = "production wiring (registry)"
    production = entry.production_market_wiring()
    assert production.market_settings() is not None
    PHASE[0] = "production TLS context"
    build_tls_context(None)
    PHASE[0] = "loopback setup"
    with LoopbackStreams() as streams, loopback_rig() as rig:
        serve_rest(rig)
        read = production_read_settings().model_copy(
            update={"futures_origin": rig.futures.origin, "coin_m_origin": rig.coin_m.origin}
        )
        wiring = BinanceMarketWiring(
            production_market_config(), read, stream_origins=streams.origins,
            allow_plaintext_loopback=True,
        )
        entry.production_market_wiring = lambda: wiring  # type: ignore[assignment]
        results = {}
        for argv in (
            ["market", "universe"],
            ["market", "check", "--seconds", "6", "--symbols", "BTCUSDT,BTCUSD_PERP"],
            ["market", "book", "BTCUSDT", "--seconds", "4"],
        ):
            PHASE[0] = "run " + " ".join(argv[:2])
            results[" ".join(argv)] = run(argv)
        PHASE[0] = "loopback teardown"
        rest = [*rig.futures.requests, *rig.coin_m.requests]
    PHASE[0] = "done"
    for name, (code, out, err) in results.items():
        print(f"RUN {name}: exit {code}, {len(out.splitlines())} lines out, err={err[:200]!r}")
    print("REST requests:", len(rest), "methods", sorted({r.method for r in rest}),
          "api-key header", any(r.has_api_key_header for r in rest))
    print("WS upgrade requests:", [
        (r.path, sorted(r.headers)) for s in (streams.fstream, streams.dstream) if s for r in s.requests
    ][:4])
    print("WindowsVault built in phases:", VAULT_BUILT)
    print("win32cred calls:", CRED_CALLS)
    print("win32cred module imported:", "win32cred" in sys.modules,
          "| vault.windows imported:", "trader.admin.vault.windows" in sys.modules)
    print("\nENVIRONMENT READS (phase | key | innermost frame | our innermost frame [thread])")
    from collections import Counter
    counts = Counter((phase, key, where) for phase, key, where, _our in READS)
    ours_of = {}
    for phase, key, where, our in READS:
        ours_of.setdefault((phase, key, where), our)
    for (phase, key, where), n in counts.items():
        print(f"  {phase:<30} | {key:<34} | x{n:<3} | reader {where:<52} | ours {ours_of[(phase, key, where)]}")


if __name__ == "__main__":
    main()
