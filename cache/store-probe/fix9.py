import pathlib

ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO/tests/unit/store")


def edit(name, pairs):
    p = ROOT / name
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert old in s, (name, old[:60])
        s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8", newline="\n")


edit("opener_scan.py", [(
'''    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module is not None and node.level == 0:
            names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
        for name in names:''',
'''    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module is not None and node.level == 0:
            names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
        else:
            continue
        for name in names:''')])

edit("test_ar_vp01.py", [
('''@pytest.fixture
def lab(tmp_path: Path) -> "tuple[Path, sqlite3.Connection]":
    """A WAL database with 200 rows still in the WAL and its writer connection."""
    directory = tmp_path / "lab"
    directory.mkdir()
    database, writer = make_wal_database(directory)
    yield database, writer  # type: ignore[misc]
    writer.close()''',
'''@pytest.fixture
def lab(tmp_path: Path) -> Iterator[tuple[Path, sqlite3.Connection]]:
    """A WAL database with 200 rows still in the WAL and its writer connection."""
    directory = tmp_path / "lab"
    directory.mkdir()
    database, writer = make_wal_database(directory)
    yield database, writer
    writer.close()'''),
("import re\nimport sqlite3\nfrom concurrent.futures import ThreadPoolExecutor\n", "import re\nimport sqlite3\nfrom collections.abc import Iterator\nfrom concurrent.futures import ThreadPoolExecutor\n"),
])

edit("test_writer_lock.py", [(
'''    lock = WriterLock(db_path, clock)
    assert not lock.held
    result = lock.acquire()
    assert lock.held
    assert result.previous_exit_unclean is False''',
'''    lock = WriterLock(db_path, clock)
    held_before = lock.held
    result = lock.acquire()
    held_after = lock.held
    assert (held_before, held_after) == (False, True)
    assert result.previous_exit_unclean is False''')])

edit("test_opener.py", [(
'''CREATE_PARENT_CHILD = (
    "CREATE TABLE parent (id INTEGER PRIMARY KEY) STRICT",
    "CREATE TABLE child (id INTEGER PRIMARY KEY, "
    "parent_id INTEGER NOT NULL REFERENCES parent(id)) STRICT",
)''',
'''CREATE_PARENT_CHILD = (
    "CREATE TABLE parent (id INTEGER PRIMARY KEY) STRICT",
    (
        "CREATE TABLE child (id INTEGER PRIMARY KEY, "
        "parent_id INTEGER NOT NULL REFERENCES parent(id)) STRICT"
    ),
)''')])

edit("test_store_properties.py", [(
'''def run_transaction(writer: WriterConnection, values: list[str], *, commit: bool) -> bool:
    """Insert ``values`` in one transaction that ends in COMMIT or ROLLBACK; True if committed."""
    try:
        with writer.transaction():
            for value in values:
                writer.execute("INSERT INTO kv (v) VALUES (?)", (value,))
            if not commit:
                raise _Rollback
    except _Rollback:''',
'''def _abort() -> None:
    """Leave the transaction block by an exception, which rolls the transaction back."""
    raise _Rollback


def run_transaction(writer: WriterConnection, values: list[str], *, commit: bool) -> bool:
    """Insert ``values`` in one transaction that ends in COMMIT or ROLLBACK; True if committed."""
    try:
        with writer.transaction():
            for value in values:
                writer.execute("INSERT INTO kv (v) VALUES (?)", (value,))
            if not commit:
                _abort()
    except _Rollback:''')])
print("ok")
