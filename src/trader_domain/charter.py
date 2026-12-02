"""Public read-only identity of one SafeBox-owned charter revision."""

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CharterDigest:
    """Revision and SHA-256 of the exact stored UTF-8 core bytes; DATA only."""

    revision: int
    sha256: str

    def __post_init__(self) -> None:
        if (
            type(self.revision) is not int
            or not 0 < self.revision <= (1 << 63) - 1
            or type(self.sha256) is not str
            or re.fullmatch(r"[0-9a-f]{64}", self.sha256) is None
        ):
            raise ValueError("charter digest refused")
