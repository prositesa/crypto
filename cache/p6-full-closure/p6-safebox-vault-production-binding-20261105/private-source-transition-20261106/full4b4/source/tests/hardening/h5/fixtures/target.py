"""The H5 self-test target: the harness mutates this module in memory, never on disk.

fixtures/rows/self.json names its anchors; each anchor below occurs exactly once in this file
except the deliberately repeated ``value`` (the ambiguous-anchor row).
"""

from typing import Final

LIMIT: Final = 10


def within(value: int) -> bool:
    """Whether ``value`` lies in 0..LIMIT."""
    return 0 <= value <= LIMIT


def checked(value: int) -> int:
    """``value`` itself when it lies in 0..LIMIT; ValueError otherwise."""
    if not within(value):
        raise ValueError(f"{value} is outside 0..{LIMIT}")
    return value
