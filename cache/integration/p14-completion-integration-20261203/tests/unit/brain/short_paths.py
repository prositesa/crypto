"""Owned short native temporary paths for Unix-socket test preconditions.

This fixture changes only test path placement. Native file, socket, mode and UID
checks still run on the actual OS; it supplies no production or peer authority.
"""

from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest


@pytest.fixture
def tmp_path() -> Iterator[Path]:
    """Yield one private actual directory and clean only its owned tree."""
    with TemporaryDirectory(prefix="br-") as directory:
        path = Path(directory)
        path.chmod(0o700)
        yield path
