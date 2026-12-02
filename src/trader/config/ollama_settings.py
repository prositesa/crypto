"""Explicit P8 local-call settings; unset values keep Ollama startup held.

These are the existing adapter's engineering bounds, not selected operational
values or native measurements. Only the original validated Settings rows feed
the IMAGE compiler; this module grants no process, profile or model authority.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Final

from pydantic import Field

from trader.config.registry import Key, unset
from trader.config.vocab import KeyClass

if TYPE_CHECKING:
    from trader.config.settings import Settings

_SOURCE: Final = (
    "P8 owned local server contract 2026-12-02; LocalLimits engineering ceilings; "
    "explicit configuration after native measurement, no operational defaults"
)


def _integer(name: str, low: int, high: int) -> Key[int]:
    return Key(
        name="provider.ollama." + name,
        cls=KeyClass.H,
        annotation=Annotated[int, Field(strict=True, ge=low, le=high)],
        type_name="int",
        default=unset(),
        source=_SOURCE,
    )


OLLAMA_NUM_THREAD: Final = _integer("num_thread", 1, 16)
OLLAMA_NUM_CTX: Final = _integer("num_ctx", 1, 131_072)
OLLAMA_NUM_PREDICT: Final = _integer("num_predict", 1, 32_768)
OLLAMA_TIMEOUT_S: Final = _integer("timeout_s", 60, 900)
OLLAMA_MAX_RESPONSE_BYTES: Final = _integer("max_response_bytes", 1, 4 * 1024 * 1024)
OLLAMA_KEYS: Final = (
    OLLAMA_NUM_THREAD,
    OLLAMA_NUM_CTX,
    OLLAMA_NUM_PREDICT,
    OLLAMA_TIMEOUT_S,
    OLLAMA_MAX_RESPONSE_BYTES,
)


@dataclass(frozen=True, slots=True)
class SettingsLocalLimits:
    """Five produced values only; no readiness, version, identity or installation."""

    num_thread: int
    num_ctx: int
    num_predict: int
    timeout_s: int
    max_response_bytes: int

    def __post_init__(self) -> None:
        for value, low, high in (
            (self.num_thread, 1, 16),
            (self.num_ctx, 1, 131_072),
            (self.num_predict, 1, 32_768),
            (self.timeout_s, 60, 900),
            (self.max_response_bytes, 1, 4 * 1024 * 1024),
        ):
            if type(value) is not int or not low <= value <= high:
                raise ValueError("LOCAL_LIMITS_SETTINGS")

    @classmethod
    def from_settings(cls, settings: "Settings") -> "SettingsLocalLimits":
        """Missing values retain the original Settings.get ConfigError; never default."""
        return cls(
            settings.get(OLLAMA_NUM_THREAD),
            settings.get(OLLAMA_NUM_CTX),
            settings.get(OLLAMA_NUM_PREDICT),
            settings.get(OLLAMA_TIMEOUT_S),
            settings.get(OLLAMA_MAX_RESPONSE_BYTES),
        )

    def policy_fields(self) -> dict[str, int]:
        """Project only the five validated values, without other Settings or authority."""
        return {
            "num_thread": self.num_thread,
            "num_ctx": self.num_ctx,
            "num_predict": self.num_predict,
            "timeout_s": self.timeout_s,
            "max_response_bytes": self.max_response_bytes,
        }

    def runner_arguments(self) -> tuple[str, ...]:
        """Closed value-only compiler output for the original IMAGE runner declaration."""
        return (
            "--local-num-thread",
            str(self.num_thread),
            "--local-num-ctx",
            str(self.num_ctx),
            "--local-num-predict",
            str(self.num_predict),
            "--local-timeout-s",
            str(self.timeout_s),
            "--local-max-response-bytes",
            str(self.max_response_bytes),
        )
