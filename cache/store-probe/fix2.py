import pathlib

p = pathlib.Path("src/trader/store/connection.py")
s = p.read_text(encoding="utf-8")
s = s.replace('''def _in_transaction(conn: sqlite3.Connection) -> bool:''', '''_NOT_AUTHORIZED = "not authorized"


def _is_authorization_error(exc: sqlite3.DatabaseError) -> bool:
    """True when the authorizer refused the statement.

    SQLite reports most refusals as ``SQLITE_AUTH``, but a refused function call comes back as a
    plain ``SQLITE_ERROR`` whose message starts with "not authorized".
    """
    return exc.sqlite_errorcode == sqlite3.SQLITE_AUTH or _NOT_AUTHORIZED in str(exc)


def _in_transaction(conn: sqlite3.Connection) -> bool:''', 1)
s = s.replace('''        except sqlite3.DatabaseError as exc:
            if exc.sqlite_errorcode == sqlite3.SQLITE_AUTH:
                raise ReadOnlyViolationError(f"read-only connection refused: {sql!r}") from exc
            raise''', '''        except sqlite3.DatabaseError as exc:
            if _is_authorization_error(exc):
                raise ReadOnlyViolationError(f"read-only connection refused: {sql!r}") from exc
            raise''')
p.write_text(s, encoding="utf-8", newline="\n")

t = pathlib.Path("tests/unit/store/test_reader.py")
u = t.read_text(encoding="utf-8")
u = u.replace('''    "CREATE INDEX t_v ON t (v)",''', '''    "CREATE INDEX t_v2 ON t (v)",''')
u = u.replace('''    "REINDEX",
''', '''    "REINDEX",
    "REINDEX t",
    "REINDEX t_v",
''')
u = u.replace('''    writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
    with writer.transaction():''', '''    writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
    writer.execute("CREATE INDEX t_v ON t (v)")  # gives REINDEX something to rebuild
    with writer.transaction():''')
t.write_text(u, encoding="utf-8", newline="\n")
