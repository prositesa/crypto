"""Helpers that damage a Store handle the way code outside the Store's rules could (Step 1b).

The start-time check (``Store.verify_handles``) must catch a handle whose state drifted. The writer
connection refuses the statements that would cause the drift (``WriterAuthorizer``, SWSC-08), so a
test that wants the drift lifts the authorizer for one statement on the raw connection.
"""

import sqlite3

from trader.store import WriterConnection


def raw_connection(writer: WriterConnection) -> sqlite3.Connection:
    """The ``sqlite3`` connection behind an open writer handle."""
    conn = writer._conn
    assert conn is not None
    return conn


def run_unfenced(writer: WriterConnection, sql: str) -> None:
    """Run ``sql`` on the raw connection of ``writer`` with its authorizer lifted for the call."""
    conn = raw_connection(writer)
    conn.set_authorizer(None)
    try:
        conn.execute(sql).close()
    finally:
        conn.set_authorizer(writer._authorizer)
