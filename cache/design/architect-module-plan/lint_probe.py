"""Probe module for the ruff configuration of the project."""

import asyncio


async def receive(timeout: float) -> str:
    """A coroutine with a timeout parameter."""
    await asyncio.sleep(timeout)
    return "x"


async def wait_a_bit() -> None:
    """Magic number and a sleep."""
    await asyncio.sleep(0.25)


def handler(value: str) -> int:
    """Broad except."""
    try:
        return int(value)
    except Exception:
        return 0


def flag(verbose: bool) -> None:
    """Boolean positional."""
    print(verbose)
