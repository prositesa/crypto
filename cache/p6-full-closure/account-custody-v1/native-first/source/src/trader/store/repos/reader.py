"""Typed reads through an already-open Store read-only/query-only handle."""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.store.repos.base import load_row
from trader.store.repos.models import Record

if TYPE_CHECKING:
    from trader.store.connection import ReaderConnection, SqlValue
    from trader_domain.clock import Clock


class ReaderRepository:
    def __init__(self, reader: ReaderConnection, clock: Clock) -> None:
        self.reader, self.clock = reader, clock

    def get[R: Record](self, cls: type[R], *key: SqlValue) -> R | None:
        return load_row(self.reader, cls, key, self.clock)
