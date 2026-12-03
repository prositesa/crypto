"""Closed durable SETTINGS FULL effect DATA; native restoration supplies its source.

Neither model authenticates a caller. The native Core reader must verify the
same original audit chain, admission, five current effects and committed seal.
No replayed device ticket, operational default or per-call/model grant exists.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from trader_domain.ollama_settings_write import OllamaSettingsIntent

_Sequence = Annotated[int, Field(strict=True, ge=1, le=(1 << 63) - 1)]
_Count = Annotated[int, Field(strict=True, ge=0, le=(1 << 63) - 1)]
_Sha256 = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]


class SettingsAuthenticatedAdmission(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, hide_input_in_errors=True)

    session_id: Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{32}$")]
    intent_sha256: _Sha256
    peer_pid: _Sequence
    peer_uid: Literal[1002]
    peer_gid: _Count
    device_digest: _Sha256
    custody_revision: _Sequence
    purpose: Literal["SETTINGS"]
    method: Literal["POST"]
    accepted_utc_ns: _Count


class OllamaSettingsFullEffect(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, hide_input_in_errors=True)

    v: Literal[1]
    intent: OllamaSettingsIntent
    admission_sequence: _Sequence
    row_sequences: Annotated[tuple[_Sequence, ...], Field(min_length=5, max_length=5)]

    @model_validator(mode="after")
    def _same_atomic_unit(self) -> Self:
        if self.row_sequences != tuple(
            range(self.admission_sequence + 1, self.admission_sequence + 6)
        ):
            raise ValueError("SETTINGS_FULL_EFFECT_SEQUENCE_REFUSED")
        return self

    @property
    def commit_sequence(self) -> int:
        return self.admission_sequence + 6
