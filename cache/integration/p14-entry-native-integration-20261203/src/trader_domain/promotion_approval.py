"""Original stage-read aliases; no approval issuer or HUMAN authority is installed."""

from typing import Annotated

from pydantic import Field

Ref = Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}$")]


Sha256 = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]


Count = Annotated[int, Field(strict=True, ge=0, le=(1 << 63) - 1)]


Sequence = Annotated[int, Field(strict=True, ge=1, le=(1 << 63) - 1)]
