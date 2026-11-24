"""SI3 derived intake roles; master keys remain caller-owned and never retained."""

from dataclasses import dataclass

from trader_safebox.vault.envelope import _valid_subkeys
from trader_safebox.vault.errors import VaultUnavailableError
from trader_safebox.vault.subkeys import Subkeys, derive
from trader_safebox.vault.vaultkey import IntakeProblem, KeyIntake, VaultKey


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class FileKeys:
    """Derived roles and closed intake diagnostics; never retained master keys.

    The record is not a capability. Consumers capture and validate its native
    opaque holders before use. Current precedes next, including equal key IDs.
    """

    current: Subkeys | None
    next: Subkeys | None
    problems: tuple[IntakeProblem, ...]

    def __post_init__(self) -> None:
        valid = (
            (self.current is None or _valid_subkeys(self.current))
            and (self.next is None or _valid_subkeys(self.next))
            and type(self.problems) is tuple
            and all(type(problem) is IntakeProblem for problem in self.problems)
            and (
                (not self.problems and (self.current is not None or self.next is not None))
                or (bool(self.problems) and self.current is None and self.next is None)
            )
        )
        del self
        if not valid:
            raise VaultUnavailableError("vault key intake derivation refused")

    def __repr__(self) -> str:
        return "***"

    def __str__(self) -> str:
        return "***"

    def __format__(self, format_spec: str) -> str:
        del format_spec
        return "***"


def derive_intake(intake: KeyIntake) -> FileKeys:
    """Capture native parser roles, derive once, and leave masters caller-owned.

    Parser problems retain their exact distinction. Invalid constructed shape
    and foreign derivation failures produce a fixed unavailable error, never a
    fabricated missing/wrong-key state or arbitrary exception text.
    """
    result = current = next_key = problems = current_derived = next_derived = None
    try:
        if type(intake) is KeyIntake:
            current, next_key, problems = intake.current, intake.next, intake.problems
            if (
                (current is None or type(current) is VaultKey)
                and (next_key is None or type(next_key) is VaultKey)
                and type(problems) is tuple
                and all(type(problem) is IntakeProblem for problem in problems)
                and (
                    (not problems and (current is not None or next_key is not None))
                    or (bool(problems) and current is None and next_key is None)
                )
            ):
                current_derived = None if current is None else derive(current)
                next_derived = None if next_key is None else derive(next_key)
                result = FileKeys(current_derived, next_derived, problems)
    except Exception:  # noqa: BLE001 -- No master or foreign exception context escapes.
        result = None
    finally:
        del intake
        current = next_key = problems = current_derived = next_derived = None
    if result is None:
        raise VaultUnavailableError("vault key intake derivation refused")
    return result
