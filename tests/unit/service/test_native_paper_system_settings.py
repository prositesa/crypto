"""Defining originals for the native settings producer, not operational acceptance.

The genuine owner/setting FULL cases accompany the shared-source handback. These
controls exercise actual defining modules in fresh native interpreters; they do
not construct a fake Runtime, approval, Store or settings-send permission.
"""

import os
import sys
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded

_DEFINING_CONTROL = r"""
import importlib
import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "src"))
producer, mutation = sys.argv[2:]
module_name, public_name = {
    "envelope": ("trader_domain.exec_plan", "_envelope"),
    "h5": ("trader_domain.risk_evaluate", "check_setting_change"),
    "writer": ("trader.execution.settings_writes", "SettingsWriter"),
}[producer]
module = importlib.import_module(module_name)
original = vars(module)[public_name]
calls = 0
def donor(*args, **kwargs):
    global calls
    calls += 1
    raise AssertionError("donated operation executed")

if mutation == "before-import":
    setattr(module, public_name, donor)
settings = importlib.import_module("trader.sys.service.paper_settings")
if mutation == "after-import":
    setattr(module, public_name, donor)
try:
    try:
        settings._definitions()
    except ValueError as error:
        assert str(error).startswith("PAPER_SETTINGS_ORIGINAL_"), str(error)
    else:
        raise AssertionError("replaced defining operation was accepted")
    assert calls == 0
finally:
    setattr(module, public_name, original)
settings._definitions()
assert calls == 0
print("PAPER_SETTINGS_DEFINING_ORIGINAL_AND_RESTORED_OK")
"""


@pytest.mark.parametrize("producer", ["envelope", "h5", "writer"])
@pytest.mark.parametrize("mutation", ["before-import", "after-import"])
def test_defining_originals_refuse_replacement_before_binding(producer: str, mutation: str) -> None:
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-W",
            "error",
            "-c",
            _DEFINING_CONTROL,
            str(root),
            producer,
            mutation,
        ],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == ["PAPER_SETTINGS_DEFINING_ORIGINAL_AND_RESTORED_OK"]
