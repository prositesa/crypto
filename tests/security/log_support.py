"""Opt-in synthetic diagnostic sinks; restore the exact prior process hooks/handlers."""

import io
import logging
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TextIO

import pytest

from trader.obs.log_sink import (
    CoreLogSinks,
    install_core_log_sinks,
    installed_core_log_sinks,
)


@contextmanager
def isolated_core_log_sinks(stream: TextIO) -> Iterator[CoreLogSinks]:
    """Install only for the explicit caller; preserve any foreign process setup."""
    root = logging.getLogger()
    handlers = list(root.handlers)
    last_resort = logging.lastResort
    hooks = sys.excepthook, threading.excepthook, sys.unraisablehook
    assert installed_core_log_sinks() is None
    sinks = install_core_log_sinks(stream)
    try:
        yield sinks
    finally:
        sinks.bind_mask(None)
        root.handlers[:] = handlers
        logging.lastResort = last_resort
        sys.excepthook, threading.excepthook, sys.unraisablehook = hooks


@pytest.fixture
def core_diagnostic_sinks() -> Iterator[CoreLogSinks]:
    """Only marked service cases opt in; no global/autouse process changes."""
    with isolated_core_log_sinks(io.StringIO()) as sinks:
        yield sinks
