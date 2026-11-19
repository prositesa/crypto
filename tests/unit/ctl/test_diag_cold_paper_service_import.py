"""DIAGNOSTIC ONLY (reverted after its run): what a cold paper_service import pulls in.

Measures, in fresh interpreters, the modules, credential-named modules, private Binance
faces, threads, file descriptors and audited open/socket/subprocess events that importing
trader.sys.service.paper_service adds, alone and after the ctl risk route modules, and the
answer of the actual cold risk check when that import precedes it. Never a product claim.
"""

import json
import sys
from pathlib import Path

import pytest

from tests.unit.scaffold.test_hypothesis import run_bounded

ROOT = Path(__file__).resolve().parents[3]

CHILD = r"""
import json, os, sys, threading
sys.path[:0] = [sys.argv[1] + "/src", sys.argv[1]]
mode = sys.argv[2]
events = {}
opened = []
def hook(event, args):
    if event.startswith(("socket.", "subprocess.", "os.system", "os.exec", "os.posix_spawn")):
        events[event] = events.get(event, 0) + 1
    elif event == "open" and active:
        path = args[0]
        if isinstance(path, (str, bytes)):
            text = os.fsdecode(path)
            if not text.endswith((".py", ".pyc", ".so", ".pth")) and "__pycache__" not in text:
                if len(opened) < 40:
                    opened.append(text)
active = False
sys.addaudithook(hook)
CRED = {"vault", "signing", "signer", "read_adapter"}
SIGNED = {"RequestSigner", "SigningKey", "Ed25519SigningKey", "Base64SigningKey", "RawSigner"}
FACES = {"trade_face", "trade_endpoints", "user_stream", "recon_reads", "license"}
def forbidden(name):
    parts = name.split(".")
    return parts[0] in {"trader_safebox", "cryptography"} or bool(CRED & set(parts)) or bool(SIGNED & set(parts))
def fds():
    found = {}
    for name in os.listdir("/proc/self/fd"):
        try:
            target = os.readlink("/proc/self/fd/" + name)
        except OSError:
            continue
        found[name] = target.split(":")[0] if ":" in target else "file"
    return found
if mode in ("route", "check"):
    import trader.admin.ctl.risk, trader.admin.ctl.risk_render, trader.admin.ctl.risk_wiring
modules0 = set(sys.modules)
threads0 = {t.name for t in threading.enumerate()}
fds0 = fds()
events.clear()
active = True
import trader.sys.service.paper_service
active = False
added = set(sys.modules) - modules0
report = {
    "mode": mode,
    "added_count": len(added),
    "added_trader": sorted(m for m in added if m.startswith("trader")),
    "added_external_top": sorted({m.split(".")[0] for m in added if not m.startswith(("trader", "tests"))}),
    "credential_named_loaded": sorted(m for m in sys.modules if forbidden(m)),
    "private_faces_loaded": sorted(m for m in sys.modules if m.split(".")[-1] in FACES),
    "new_threads": sorted({t.name for t in threading.enumerate()} - threads0),
    "new_fds": {k: v for k, v in fds().items() if k not in fds0},
    "import_events": events,
    "import_opened_non_source": opened,
}
if mode == "check":
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from tests.unit.ctl.risk_support import ScenarioRiskWiring, run_risk_check, scenario_intent
    with TemporaryDirectory() as directory:
        path = Path(directory) / "intent.json"
        path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
        wiring = ScenarioRiskWiring()
        code, out, err = run_risk_check(
            wiring, ["check", "--intent", str(path), "--wait-s", "10", "--equity", "10000"]
        )
        report["check_code"] = code
        report["check_out_head"] = out.splitlines()[:6]
        report["check_err_head"] = err.splitlines()[:6]
        report["check_results"] = len(wiring.results)
        report["check_hub_idle"] = bool(wiring.hub is not None and wiring.hub.live_tasks == 0 and not wiring.hub.running)
    report["credential_named_after_check"] = sorted(m for m in sys.modules if forbidden(m))
    report["threads_after_check"] = sorted(t.name for t in threading.enumerate())
print("DIAG-PS=" + json.dumps(report, sort_keys=True))
"""


@pytest.mark.parametrize("mode", ["alone", "route", "check"])
def test_diag_cold_paper_service_import(mode: str) -> None:
    result = run_bounded(
        [sys.executable, "-I", "-c", CHILD, str(ROOT), mode],
        cwd=ROOT,
        env=None,
        timeout_s=120,
    )
    lines = [line for line in result.stdout.splitlines() if line.startswith("DIAG-PS=")]
    report = json.loads(lines[0].removeprefix("DIAG-PS=")) if len(lines) == 1 else None
    pytest.fail(
        f"DIAG rc={result.returncode}\n"
        f"{json.dumps(report, indent=1, sort_keys=True) if report else result.stdout[-4000:]}\n"
        f"STDERR-TAIL {result.stderr[-3000:]}"
    )
