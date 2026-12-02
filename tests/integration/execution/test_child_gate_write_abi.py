"""The functional child gates accept the actual write-port ABI before any I/O."""

from typing import TYPE_CHECKING, cast

import pytest

from tests.integration.execution.child_core import LoopbackGate
from tests.integration.execution.native_power_core import NativePowerGate

if TYPE_CHECKING:
    from trader_domain.guard_wire import WriteRequest


@pytest.mark.parametrize("gate_type", [LoopbackGate, NativePowerGate])
def test_child_gate_accepts_original_write_hooks(gate_type: type[LoopbackGate]) -> None:
    gate = object.__new__(gate_type)
    pending = gate.write(
        cast("WriteRequest", None),
        send_by_ns=1,
        deadline_ns=2,
        before_send=None,
        on_outcome=None,
    )
    pending.close()
