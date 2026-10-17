from pathlib import Path

from trader_domain.clock import Clock


def stamp(clock: Clock, path: Path) -> int:
    path.write_text('x', encoding='utf-8')
    return clock.now_utc_ns()
