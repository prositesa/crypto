import pathlib

ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO/src/trader/store")

p = ROOT / "connection.py"
s = p.read_text(encoding="utf-8")

old_common_end = '''def _wrap_open_error(path: Path, exc: sqlite3.Error) -> StoreError:
    """Translate a SQLite error during open into a refusal."""
    return StoreError(StoreRefusal.OPEN_FAILED, f"cannot open {path}: {exc}")
'''
new_helpers = '''def _writer_problems(conn: sqlite3.Connection, settings: DatabaseSettings) -> list[str]:
    """Differences between the wanted writer state and the connection's (empty when sound)."""
    problems = _common_problems(conn, settings)
    found = _scalar(conn, "query_only")
    if found != QUERY_ONLY_OFF:
        problems.append(f"PRAGMA query_only is {found!r}, expected {QUERY_ONLY_OFF!r}")
    return problems


def _reader_problems(conn: sqlite3.Connection, settings: DatabaseSettings) -> list[str]:
    """Differences between the wanted reader state and the connection's.

    The reader sets no ``synchronous``, ``wal_autocheckpoint`` or journal mode (it cannot
    change them), so only what it controls is compared; the journal mode must read ``wal``.
    """
    problems: list[str] = []
    expected: dict[str, SqlValue] = {
        "journal_mode": JOURNAL_MODE_WAL,
        "foreign_keys": FOREIGN_KEYS_ON,
        "busy_timeout": settings.busy_timeout_ms,
        "query_only": QUERY_ONLY_ON,
    }
    for name, wanted in expected.items():
        found = _scalar(conn, name)
        if found != wanted:
            problems.append(f"PRAGMA {name} is {found!r}, expected {wanted!r}")
    problems.extend(_hardening_problems(conn))
    return problems


def _configure_writer(conn: sqlite3.Connection, settings: DatabaseSettings) -> None:
    """Apply and verify the documented pragmas on a fresh read-write connection."""
    _require_config_api(conn)
    _apply_hardening(conn)
    wal = _scalar(conn, f"journal_mode={JOURNAL_MODE_WAL}")
    if wal != JOURNAL_MODE_WAL:
        raise StoreError(
            StoreRefusal.NOT_WAL,
            f"{settings.path} refused WAL (journal_mode={wal!r}); a local disk is required",
        )
    conn.execute(f"PRAGMA synchronous={settings.synchronous.value}").close()
    conn.execute(f"PRAGMA foreign_keys={FOREIGN_KEYS_ON}").close()
    conn.execute(f"PRAGMA busy_timeout={settings.busy_timeout_ms}").close()
    conn.execute(f"PRAGMA wal_autocheckpoint={settings.wal_autocheckpoint_pages}").close()
    problems = _writer_problems(conn, settings)
    if problems:
        raise StoreError(StoreRefusal.PRAGMA_MISMATCH, f"{settings.path}: " + "; ".join(problems))


def _configure_reader(conn: sqlite3.Connection, settings: DatabaseSettings) -> None:
    """Apply and verify the read-only state on a fresh ``mode=ro`` connection."""
    _require_config_api(conn)
    conn.execute(f"PRAGMA query_only={QUERY_ONLY_ON}").close()
    _apply_hardening(conn)
    conn.execute(f"PRAGMA foreign_keys={FOREIGN_KEYS_ON}").close()
    conn.execute(f"PRAGMA busy_timeout={settings.busy_timeout_ms}").close()
    conn.set_authorizer(read_only_authorizer)
    problems = _reader_problems(conn, settings)
    if problems:
        raise StoreError(StoreRefusal.PRAGMA_MISMATCH, f"{settings.path}: " + "; ".join(problems))


def _wrap_open_error(path: Path, exc: sqlite3.Error) -> StoreError:
    """Translate a SQLite error during open into a refusal."""
    return StoreError(StoreRefusal.OPEN_FAILED, f"cannot open {path}: {exc}")


def _in_transaction(conn: sqlite3.Connection) -> bool:
    """Whether SQLite reports an open transaction (a function: no stale type narrowing)."""
    return conn.in_transaction
'''
assert old_common_end in s
s = s.replace(old_common_end, new_helpers, 1)

# writer open body
start = s.index(
    "        try:\n            _require_config_api(conn)\n            _apply_hardening(conn)\n            wal = _scalar"
)
end = s.index("        return self\n", start) + len("        return self\n")
s = (
    s[:start]
    + """        try:
            _configure_writer(conn, settings)
        except sqlite3.Error as exc:
            conn.close()
            raise _wrap_open_error(settings.path, exc) from exc
        except BaseException:
            conn.close()
            raise
        return cls(settings, conn, lock, acquisition)
"""
    + s[end:]
)

# reader open body
start = s.index('        try:\n            _require_config_api(conn)\n            conn.execute(f"PRAGMA query_only')
end = s.index("        return self\n", start) + len("        return self\n")
s = (
    s[:start]
    + """        try:
            _configure_reader(conn, settings)
        except sqlite3.Error as exc:
            conn.close()
            raise _wrap_open_error(settings.path, exc) from exc
        except BaseException:
            conn.close()
            raise
        return cls(settings, conn)
"""
    + s[end:]
)

# pragma_problems methods
a = s.index('    def pragma_problems(self) -> list[str]:\n        """Differences between the wanted writer state')
b = s.index("    def lock_still_held")
s = (
    s[:a]
    + '''    def pragma_problems(self) -> list[str]:
        """Differences between the wanted writer state and the connection's (empty when sound)."""
        return _writer_problems(self._connection(), self._settings)

'''
    + s[b:]
)
a = s.index('    def pragma_problems(self) -> list[str]:\n        """Differences between the wanted reader state')
b = s.index("    def checkpoint_is_refused")
s = (
    s[:a]
    + '''    def pragma_problems(self) -> list[str]:
        """Differences between the wanted reader state and the connection's (empty when sound)."""
        return _reader_problems(self._connection(), self._settings)

'''
    + s[b:]
)

s = s.replace(
    "if self._in_transaction or conn.in_transaction:",
    "if self._in_transaction or _in_transaction(conn):",
)
s = s.replace(
    '            if conn.in_transaction:\n                conn.execute("ROLLBACK").close()',
    '            if _in_transaction(conn):\n                conn.execute("ROLLBACK").close()',
)
p.write_text(s, encoding="utf-8", newline="\n")

g = ROOT / "grade.py"
t = g.read_text(encoding="utf-8")
t = t.replace(
    '            [f"SQLite {version_text} carries the WAL-reset fix; single-writer invariants not needed"],',
    '            [f"SQLite {version_text} carries the WAL-reset fix; invariants not needed"],',
)
t = t.replace(
    '''        [
            f"SQLite {version_text} is an affected release (WAL-reset bug, fixed in 3.51.3, "
            "3.50.7 and 3.44.6); all single-writer invariants verified"
        ],''',
    '''        [
            (
                f"SQLite {version_text} is an affected release (WAL-reset bug, fixed in 3.51.3, "
                "3.50.7 and 3.44.6); all single-writer invariants verified"
            )
        ],''',
)
g.write_text(t, encoding="utf-8", newline="\n")

r = ROOT / "runtime_facts.py"
u = r.read_text(encoding="utf-8")
u = u.replace(
    '''def _config_round_trip(conn: sqlite3.Connection, option: int, value: bool) -> bool:  # noqa: FBT001
    """Set a DBCONFIG option and read it back."""
    try:
        conn.setconfig(option, value)
        return conn.getconfig(option) is value
    except (sqlite3.Error, AttributeError):
        return False
''',
    '''def _config_round_trip(conn: sqlite3.Connection, option: int, *, enabled: bool) -> bool:
    """Set a DBCONFIG option and read it back."""
    try:
        conn.setconfig(option, enabled)
        return conn.getconfig(option) is enabled
    except (sqlite3.Error, AttributeError):
        return False
''',
)
u = u.replace(
    '''            defensive_round_trip=_config_round_trip(conn, sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True),
            trusted_schema_round_trip=_config_round_trip(
                conn, sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA, False
            ),''',
    '''            defensive_round_trip=_config_round_trip(
                conn, sqlite3.SQLITE_DBCONFIG_DEFENSIVE, enabled=True
            ),
            trusted_schema_round_trip=_config_round_trip(
                conn, sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA, enabled=False
            ),''',
)
u = u.replace(
    '''def _authorizer_denies(conn: sqlite3.Connection) -> bool:
    """True when a callback returning ``SQLITE_DENY`` makes a prepare fail with SQLITE_AUTH."""
    try:
        conn.set_authorizer(lambda *_args: sqlite3.SQLITE_DENY)
        try:
            conn.execute("SELECT 1")
        except sqlite3.DatabaseError as exc:
            return exc.sqlite_errorcode == sqlite3.SQLITE_AUTH
        return False
    except AttributeError:
        return False
    finally:
        conn.set_authorizer(None)
''',
    '''def _deny_everything(*_args: object) -> int:
    """Authorizer callback that refuses every action."""
    return sqlite3.SQLITE_DENY


def _authorizer_denies(conn: sqlite3.Connection) -> bool:
    """True when a callback returning ``SQLITE_DENY`` makes a prepare fail with SQLITE_AUTH."""
    set_authorizer = getattr(conn, "set_authorizer", None)
    if not callable(set_authorizer):
        return False
    set_authorizer(_deny_everything)
    denied = False
    try:
        conn.execute("SELECT 1")
    except sqlite3.DatabaseError as exc:
        denied = exc.sqlite_errorcode == sqlite3.SQLITE_AUTH
    finally:
        set_authorizer(None)
    return denied
''',
)
r.write_text(u, encoding="utf-8", newline="\n")
print("ok")
