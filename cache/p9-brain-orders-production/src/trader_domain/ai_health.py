"""The AI-health facts of the operating builders (readme-answers AI-HEALTH-PRODUCER-20261121).

RISK_PORTFOLIO G07/RK-81 refuses every risk-increasing intent, manual ones included, unless the
operating facts say ``ai_available is True`` and ``malformed_ai_response is False``. These are the
two facts; the producer that measures them lives with the brain (``trader.agent.brain.health``).
Amendment AI-HEALTH-QUORUM-ONE-20261121: one healthy external brain is enough. None is not known,
which the engine reads as failing, so every default here is unknown, never a favourable value.
"""

from dataclasses import dataclass
from typing import Final, Protocol


@dataclass(frozen=True, slots=True)
class AiHealthFacts:
    """``ai_available`` and ``malformed_ai_response`` of OperatingFacts; None means unknown."""

    ai_available: bool | None
    malformed_ai_response: bool | None


UNKNOWN_AI_HEALTH: Final = AiHealthFacts(ai_available=None, malformed_ai_response=None)


class AiHealthPort(Protocol):
    """The one AI-health producer an operating-facts builder reads at its own read moment."""

    def facts(self) -> AiHealthFacts: ...


class UnknownAiHealth:
    """No producer is wired (no brain, or the brain did not start): both facts stay unknown."""

    def facts(self) -> AiHealthFacts:
        return UNKNOWN_AI_HEALTH


class BoundAiHealth:
    """A composition-owned slot: unknown until its one producer is bound, then that producer.

    Builders constructed before the brain started hold this slot, so they read the producer
    bound later in the same startup. Binding twice is refused: one producer per service.
    """

    __slots__ = ("_port",)

    def __init__(self) -> None:
        self._port: AiHealthPort | None = None

    def bind(self, port: AiHealthPort) -> None:
        if self._port is not None:
            raise RuntimeError("AI_HEALTH_PRODUCER_ALREADY_BOUND")
        self._port = port

    def facts(self) -> AiHealthFacts:
        port = self._port
        return UNKNOWN_AI_HEALTH if port is None else port.facts()
