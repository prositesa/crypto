"""Original label kernel error and pack read port; no label owner."""

from collections.abc import Callable

from trader_domain.brain_pack import EvidencePack

type PackLoader = Callable[[str], EvidencePack | None]


class LabelRefusedError(RuntimeError):
    """A typed refusal of the whole labelling pass; ``code`` names the cause."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
