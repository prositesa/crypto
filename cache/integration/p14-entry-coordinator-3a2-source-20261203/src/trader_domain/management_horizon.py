"""The original management Core UTC/monotonic horizon, independent of P6 positions."""

from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from trader_domain.brain_ids import MAX_INT64, EvidenceRef

ManagementTime = Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]

_BOOT_PATTERN = r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$"
_TIME_DOMAIN_PATTERN = r"^(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)$"


class ManagementOperationHorizonV1(BaseModel):
    """The original Core call and native monotonic cap, never a renewed timeout.

    A conservative native bracket can shorten the UTC duration. A later result or
    reboot cannot manufacture a new bracket for this original request reference.
    """

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)

    v: Literal[1] = 1
    original_request_ref: EvidenceRef
    issued_utc_ns: ManagementTime
    deadline_utc_ns: ManagementTime
    issued_mono_ns: ManagementTime
    deadline_mono_ns: ManagementTime
    boot_id: Annotated[StrictStr, Field(pattern=_BOOT_PATTERN)]
    time_namespace: Annotated[StrictStr, Field(pattern=_TIME_DOMAIN_PATTERN)]

    @field_validator("v", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("native management horizon version1 required")
        return value

    @model_validator(mode="after")
    def _original_bounds(self) -> Self:
        utc_duration = self.deadline_utc_ns - self.issued_utc_ns
        mono_duration = self.deadline_mono_ns - self.issued_mono_ns
        if utc_duration <= 0 or mono_duration <= 0 or mono_duration > utc_duration:
            raise ValueError("original positive management horizon required")
        return self

    def remaining_ns(self, *, monotonic_ns: int, boot_id: str, time_namespace: str) -> int | None:
        """The same native domain's remaining cap; unknown or retired domains return None."""
        if (
            type(monotonic_ns) is not int
            or monotonic_ns < self.issued_mono_ns
            or (boot_id, time_namespace) != (self.boot_id, self.time_namespace)
            or monotonic_ns >= self.deadline_mono_ns
        ):
            return None
        return self.deadline_mono_ns - monotonic_ns
