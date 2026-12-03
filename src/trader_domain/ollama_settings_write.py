"""Closed Ollama limits intent DATA, without authentication or write authority.

All five values and expected versions are explicit. Version zero expects an
absent row; a stored ConfigRow starts at one. Values retain the existing local
adapter's engineering bounds, not selected operating defaults. No decoder here
constructs a HUMAN actor, native session, settings mutation or execution grant.
"""

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field

from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.health_wire import MAX_FRAME_BYTES

_Version = Annotated[int, Field(strict=True, ge=0, le=(1 << 63) - 1)]


class OllamaSettingsIntentError(ValueError):
    def __init__(self) -> None:
        super().__init__("OLLAMA_SETTINGS_INTENT_REFUSED")


class _SettingsData(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
        allow_inf_nan=False,
        hide_input_in_errors=True,
    )


class OllamaSettingsValues(_SettingsData):
    num_thread: Annotated[int, Field(strict=True, ge=1, le=16)]
    num_ctx: Annotated[int, Field(strict=True, ge=1, le=131_072)]
    num_predict: Annotated[int, Field(strict=True, ge=1, le=32_768)]
    timeout_s: Annotated[int, Field(strict=True, ge=60, le=900)]
    max_response_bytes: Annotated[int, Field(strict=True, ge=1, le=4 * 1024 * 1024)]


class OllamaSettingsVersions(_SettingsData):
    """Expected current row versions only; zero never creates a version-zero row."""

    num_thread: _Version
    num_ctx: _Version
    num_predict: _Version
    timeout_s: _Version
    max_response_bytes: _Version


class OllamaSettingsIntent(_SettingsData):
    values: OllamaSettingsValues
    expected_versions: OllamaSettingsVersions

    def canonical_bytes(self) -> bytes:
        return canonical_bytes(self.model_dump(mode="python"))

    @property
    def body_sha256(self) -> str:
        """Bind all ten public DATA inputs; never hash a Settings/config object."""
        return canonical_sha256(self.model_dump(mode="python"))

    @classmethod
    def from_bytes(cls, raw: object) -> Self:
        """Strict canonical DATA only, under the existing bounded Core envelope.

        No frame header, action, challenge or authenticated purpose is introduced.
        """
        if type(raw) is not bytes or not 0 < len(raw) <= MAX_FRAME_BYTES:
            raise OllamaSettingsIntentError
        try:
            intent = cls.model_validate(loads_strict(raw), strict=True)
            if intent.canonical_bytes() != raw:
                raise OllamaSettingsIntentError
        except ValueError:
            raise OllamaSettingsIntentError from None
        return intent
