from pathlib import Path

p = Path("src/trader_safebox/gate/bench.py")
s = p.read_text(encoding="utf-8")
pairs = [
    (
        '    state.execute("PRAGMA synchronous=NORMAL")\n',
        '    state.execute("PRAGMA synchronous=NORMAL")\n'
        '    state.execute("PRAGMA wal_autocheckpoint=0")  # checkpoints run on the 1 s tick\n',
    ),
    (
        "        with _Load() as load:\n",
        "        with _Load(directory / \"sbox.db\") as load:\n",
    ),
    (
        '''    def __init__(self) -> None:
        self._stop = threading.Event()
        self.documents = 0
''',
        '''    def __init__(self, database: Path) -> None:
        self._stop = threading.Event()
        self.documents = 0
        self._database = database
''',
    ),
    (
        '''    def _run(self) -> None:
        while not self._stop.is_set():
''',
        '''    def _run(self) -> None:
        # sbx's 1 s tick: the WAL checkpoint runs here, never inside a write's commit.
        ticker = sqlite3.connect(self._database, isolation_level=None)
        try:
            self._loop(ticker)
        finally:
            ticker.close()

    def _loop(self, ticker: sqlite3.Connection) -> None:
        while not self._stop.is_set():
            ticker.execute("PRAGMA wal_checkpoint(PASSIVE)")
''',
    ),
    (
        "core. The per-write commit is WAL with synchronous=NORMAL: 4.18 keeps synchronous=FULL for state\n",
        "core. The per-write commit is WAL with synchronous=NORMAL and its checkpoint runs on the 1 s tick\n"
        "(wal_autocheckpoint=0), never inside a write: 4.18 keeps synchronous=FULL for state\n",
    ),
]
for old, new in pairs:
    assert s.count(old) == 1, old[:70]
    s = s.replace(old, new)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
