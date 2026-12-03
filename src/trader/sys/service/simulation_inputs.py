"""Bind the existing configured SIM Risk source to actual post-fill observations.

Only the original initial request can use its original entry source before
binding. Once the actual account/collector is bound, every request uses that
source, including after flat. There is no second RiskEngine, ledger or answer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.risk.engine import PreviewPacket, PreviewSource
    from trader.risk.inputs import RiskCollector
    from trader.risk.memory_store import AdmissionStamp, MemoryRiskRepository
    from trader.sys.service.gate_timeouts import GateTimeouts
    from trader.sys.service.simulation_account import SimulationAccountReader
    from trader_domain.risk_intent import TradeIntent


class SimulationInputsUnavailableError(ValueError):
    """An absent source/owner/bound never becomes a favorable input packet."""


class SimulationManagementInputs:
    """One initial entry followed by the same repository's actual account source.

    The existing factory selects this object before the initial request. Its
    owner binds the actual account/collector after the real protected fill.
    Read deadlines come from the existing DATA policy and original caller cap;
    they neither create nor renew a management execution horizon.
    """

    def __init__(
        self,
        repository: MemoryRiskRepository,
        original: PreviewSource,
        *,
        initial: TradeIntent,
        timeouts: GateTimeouts,
        caller_deadline_ns: Callable[[], int],
    ) -> None:
        if (
            initial.book is not RiskBook.SIMULATION
            or timeouts.clock is not repository.clock_source()._clock  # noqa: SLF001 -- Original repository clock.
        ):
            raise SimulationInputsUnavailableError("original SIM request and Core clock required")
        self._repository, self._original, self._initial = repository, original, initial
        self._timeouts, self._caller_deadline_ns = timeouts, caller_deadline_ns
        self._bound: tuple[SimulationAccountReader, RiskCollector] | None = None

    def bind(self, account: SimulationAccountReader, collector: RiskCollector) -> None:
        if self._bound is not None:
            raise SimulationInputsUnavailableError("SIM management source already bound")
        # These are actual borrowed roots, not a caller readiness/authority flag.
        scope = account._exchange.scope  # noqa: SLF001 -- Same account source owner.
        venue = collector._venues.get(scope.venue_id)  # noqa: SLF001 -- Actual R11 account mapping.
        if (
            scope.book is not RiskBook.SIMULATION
            or account._exchange.clock is not self._timeouts.clock  # noqa: SLF001 -- One Core clock.
            or collector._repository is not self._repository  # noqa: SLF001 -- One risk repository.
            or venue is None
            or venue.account is not account
        ):
            raise SimulationInputsUnavailableError("SIM management account/collector owner changed")
        self._bound = account, collector

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        if intent.book is not RiskBook.SIMULATION:
            raise SimulationInputsUnavailableError("SIM management source serves its original book")
        if self._bound is None:
            if intent != self._initial:
                raise SimulationInputsUnavailableError("actual SIM account has not been bound")
            return await self._original.collect(intent, expected)
        account, collector = self._bound
        caller = self._caller_deadline_ns()
        if type(caller) is not int or caller <= 0:
            raise SimulationInputsUnavailableError("original caller monotonic bound required")
        deadline = min(caller, self._timeouts.read_deadline_ns())
        await account.capture(deadline_ns=deadline)
        return await collector.collect(intent, expected)
