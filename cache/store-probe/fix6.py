import pathlib

t = pathlib.Path("tests/unit/store/test_ar_vp01.py")
u = t.read_text(encoding="utf-8")
u = u.replace('''        # Either SQLite refused (any error) or it reported zero frames checkpointed.
        assert outcome.startswith("OperationalError") or outcome.endswith(", 0)]"), (job, outcome)
''', '''        # Either SQLite refused (an error), or it answered busy (-1) or checkpointed no frame (0).
        assert outcome.startswith("OperationalError") or checkpointed_frames(outcome) in {0, -1}, (
            job,
            outcome,
        )
''')
u = u.replace('''CHECKPOINT_MODES = ["PASSIVE", "FULL", "RESTART", "TRUNCATE"]
''', '''CHECKPOINT_MODES = ["PASSIVE", "FULL", "RESTART", "TRUNCATE"]
_CHECKPOINT_ROW = re.compile(r"^rows=\[\((-?\d+), (-?\d+), (-?\d+)\)\]$")


def checkpointed_frames(outcome: str) -> int | None:
    """Third column of a ``wal_checkpoint`` result described by ``describe_outcome``."""
    match = _CHECKPOINT_ROW.fullmatch(outcome)
    return None if match is None else int(match.group(3))
''', 1)
u = u.replace("import sqlite3\nfrom concurrent.futures", "import re\nimport sqlite3\nfrom concurrent.futures", 1)
t.write_text(u, encoding="utf-8", newline="\n")
