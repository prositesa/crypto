import pathlib

p = pathlib.Path("tests/unit/store/test_faults_inprocess.py")
s = p.read_text(encoding="utf-8")
s = s.replace("import errno\nimport sqlite3\nfrom pathlib import Path\nfrom typing import cast\n", "import errno\nfrom pathlib import Path\nfrom typing import TYPE_CHECKING, cast\n")
s = s.replace("from trader.store import (\n    DatabaseSettings,", "if TYPE_CHECKING:\n    import sqlite3\n\nfrom trader.store import (\n    DatabaseSettings,", 1) if False else s
s = s.replace("from trader.store import connection as connection_module\nfrom trader.store import writer_lock as writer_lock_module\n", "from trader.store import connection as connection_module\n")
s = s.replace('patch.setattr(writer_lock_module.sys, "platform", "linux")', 'patch.setattr("trader.store.writer_lock.sys.platform", "linux")')
s = s.replace('patch.setattr(writer_lock_module.msvcrt, "locking", failing_locking)', 'patch.setattr("trader.store.writer_lock.msvcrt.locking", failing_locking)')
s = s.replace('''        assert store.latest_grade is None
        store.open_writer(core_settings)
        first = store.latest_grade
        assert first is not None
        clock.advance_ns(1_000)
        store.open_reader(core_settings)
        second = store.latest_grade
        assert second is not None
        assert second.ts_utc_ns == first.ts_utc_ns + 1_000''', '''        none_yet = store.latest_grade
        store.open_writer(core_settings)
        first = store.latest_grade
        clock.advance_ns(1_000)
        store.open_reader(core_settings)
        second = store.latest_grade
        assert none_yet is None
        assert first is not None
        assert second is not None
        assert second.ts_utc_ns == first.ts_utc_ns + 1_000''')
# TYPE_CHECKING import block after the stdlib imports
s = s.replace("import pytest\n\nfrom tests.unit.store.support import windows_only\n", "import pytest\n\nfrom tests.unit.store.support import windows_only\n", 1)
s = s.replace("pytestmark = windows_only\n", "if TYPE_CHECKING:\n    import sqlite3\n\npytestmark = windows_only\n", 1)
p.write_text(s, encoding="utf-8", newline="\n")
