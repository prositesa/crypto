"""Build the precise ignored three-file source proposal, no imports or execution."""
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(__file__).parent / 'existing-ledger-guard'
for rel in ['src/trader_safebox/ledger.py', 'src/trader_safebox/sbx.py']:
    old = out / 'originals' / rel
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_bytes((root / rel).read_bytes())

def save(rel, text):
    path = out / 'files' / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='\n')

rel = 'src/trader_safebox/ledger.py'
text = (out / 'originals' / rel).read_text(encoding='utf-8')
text = text.replace('import sqlite3\n', 'import sqlite3\nimport stat\n').replace('from contextlib import contextmanager', 'from contextlib import closing, contextmanager\nfrom dataclasses import dataclass')
start = text.index('    def verify(self) -> None:')
end = text.index('    def rows(', start)
old = text[start:end]
body = old[old.index('        prev = GENESIS'):]
body = '\n'.join(line[4:] if line.startswith('    ') else line for line in body.splitlines())
body = body.replace('self._db.execute(', 'db.execute(')
body = body.replace('    prev = GENESIS', '    prev = GENESIS\n    first = None\n    sequence = 0')
body = body.replace('        prev = sha', '        if first is None:\n            first = sha\n        sequence = seq\n        prev = sha')
helper = '''@dataclass(frozen=True, slots=True)
class ExistingLedger:
    """Verified DATA only; a foreign valid chain is not vault/state authentication."""

    genesis_sha256: str
    head_sha256: str
    last_sequence: int


def _verify_connection(db: sqlite3.Connection) -> ExistingLedger | None:
''' + body + '''
    return None if first is None else ExistingLedger(first, prev, sequence)


def _existing_identity(path: Path) -> tuple[int, int, int, int, int]:
    info = path.lstat()
    if (not path.is_absolute() or path.resolve(strict=True) != path
        or not stat.S_ISREG(info.st_mode) or info.st_size <= 0 or info.st_nlink != 1):
        raise LedgerError("existing ledger unavailable")
    return info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns


def observe_existing_ledger(path: Path) -> ExistingLedger:
    """No create/migrate. SQLite may maintain operational WAL/SHM sidecars.

    Path checks are pre/post metadata fences, not an atomic SQLite fd binding.
    The read transaction includes committed WAL rows; immutable mode is forbidden.
    This DATA guard proves neither initialized vault/pins/STATE nor a hard deadline.
    """
    try:
        before = _existing_identity(path)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, isolation_level=None)) as db:
            db.execute("PRAGMA query_only=ON")
            if db.execute("PRAGMA query_only").fetchone() != (1,):
                raise LedgerError("existing ledger unavailable")
            if db.execute("PRAGMA journal_mode").fetchone() != ("wal",):
                raise LedgerError("existing ledger unavailable")
            db.execute("BEGIN")
            try:
                observed = _verify_connection(db)
                if observed is None or _existing_identity(path) != before:
                    raise LedgerError("existing ledger unavailable")
            finally:
                db.execute("ROLLBACK")
        if _existing_identity(path) != before:
            raise LedgerError("existing ledger unavailable")
    except (OSError, sqlite3.Error, ValueError, TypeError):
        raise LedgerError("existing ledger unavailable") from None
    return observed


'''
text = text[:start] + '''    def verify(self) -> None:
        """Walk the whole chain; LedgerError on any break."""
        _verify_connection(self._db)

''' + text[end:]
text = text.replace('class Ledger:\n', helper + 'class Ledger:\n')
save(rel, text)
rel = 'src/trader_safebox/sbx.py'
text = (out / 'originals' / rel).read_text(encoding='utf-8')
text = text.replace('from trader_safebox.ledger import Ledger, LedgerKind', 'from trader_safebox.ledger import Ledger, LedgerError, LedgerKind, observe_existing_ledger')
text = text.replace('    resource.setrlimit(resource.RLIMIT_NOFILE,', '''    try:
        observe_existing_ledger(layout.state / "sbox.db")
    except LedgerError:
        sys.stderr.write("SBOX_STARTUP_UNRESTORED\\n")
        return 78

    resource.setrlimit(resource.RLIMIT_NOFILE,''')
save(rel, text)
