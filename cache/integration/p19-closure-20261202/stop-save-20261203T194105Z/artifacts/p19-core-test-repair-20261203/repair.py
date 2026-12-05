"""Apply only the three authorized causal test repairs to the pinned carrier."""

from pathlib import Path


ROOT = Path("C:/Users/NSDAA/.codex/worktrees/phase19-core-content-join/CRYPTO")
FILES = (
    Path("tests/unit/store/test_existing_core_terminal_io.py"),
    Path("tests/unit/store/test_existing_core_open.py"),
    Path("tests/unit/service/test_existing_core_startup.py"),
)


def replace_once(text: str, before: str, after: str) -> str:
    assert text.count(before) == 1, before
    return text.replace(before, after)


def main() -> None:
    resolved = ROOT.resolve(strict=True)
    targets = tuple((ROOT / item).resolve(strict=True) for item in FILES)
    assert all(path.is_relative_to(resolved) for path in targets)
    terminal, opened, startup = (
        path.read_text(encoding="utf-8") for path in targets
    )
    terminal = replace_once(
        terminal,
        "from trader.store import Store, WriterLock, WriterLockHeldError, core_database_settings\n"
        "from trader.store.migrate import migrate, observe_schema\n",
        "from trader.store import Store, WriterLock, WriterLockHeldError, core_database_settings\n"
        "from trader.store.audit_db import AuditContext, AuditLog\n"
        "from trader.store.migrate import migrate, observe_schema\n",
    )
    terminal = replace_once(
        terminal,
        "    mounts = local_disk_mounts(data)\n    with Store(clock, mounts=mounts) as seed:\n",
        "    mounts = local_disk_mounts(data)\n"
        "    action = \"fn23.terminal_io.sample\"\n"
        "    prefix = \"fn23.terminal_io.\"\n"
        "    context = AuditContext(\"SYSTEM\", \"test.fn23.fixture\")\n"
        "    read_sql = (\n"
        "        \"SELECT action,payload_json FROM audit_log \"\n"
        "        \"WHERE substr(action,1,?)=? ORDER BY seq\"\n"
        "    )\n"
        "    def control_rows(handle):\n"
        "        return AuditLog(handle, clock).rows_with_prefix(prefix)\n"
        "    with Store(clock, mounts=mounts) as seed:\n",
    )
    terminal = replace_once(
        terminal,
        "        writer.execute(\"CREATE TABLE terminal_io_control(v INTEGER) STRICT\")\n"
        "        writer.execute(\"INSERT INTO terminal_io_control VALUES(41)\")\n",
        "        audit = AuditLog(writer, clock)\n"
        "        saved = audit.append(action, {\"v\": 41}, context)\n"
        "        assert audit.verify() == saved\n",
    )
    terminal = replace_once(
        terminal,
        'subject == "insert" and sql.startswith("INSERT INTO terminal_io_control")',
        'subject == "insert" and sql.startswith("INSERT INTO audit_log")',
    )
    terminal = replace_once(
        terminal,
        'and sql == "SELECT v FROM terminal_io_control"',
        'and sql == read_sql and parameters == (len(prefix), prefix)',
    )
    terminal = replace_once(
        terminal,
        '        writer.execute("INSERT INTO terminal_io_control VALUES(42)")\n'
        '    assert writer.query("SELECT v FROM terminal_io_control ORDER BY v") == [(41,), (42,)]\n',
        '        audit = AuditLog(writer, clock)\n'
        '        saved = audit.append_pending(action, {"v": 42}, context)\n'
        '    assert audit.verify() == saved\n'
        '    expected_rows = ((action, {"v": 41}), (action, {"v": 42}))\n'
        '    assert control_rows(writer) == expected_rows\n',
    )
    assert terminal.count('writer.execute("INSERT INTO terminal_io_control VALUES(43)")') == 2
    terminal = terminal.replace(
        'writer.execute("INSERT INTO terminal_io_control VALUES(43)")',
        'audit.append_pending(action, {"v": 43}, context)',
    )
    assert terminal.count('assert read.query("SELECT v FROM terminal_io_control") == [(41,), (42,)]') == 1
    terminal = terminal.replace(
        'assert read.query("SELECT v FROM terminal_io_control") == [(41,), (42,)]',
        'assert control_rows(read) == expected_rows',
    )
    assert terminal.count('read.query("SELECT v FROM terminal_io_control")') == 1
    terminal = terminal.replace(
        'read.query("SELECT v FROM terminal_io_control")',
        'control_rows(read)',
    )
    terminal = replace_once(
        terminal,
        'assert reader.query("SELECT v FROM terminal_io_control") == [(41,), (42,)]',
        'assert control_rows(reader) == expected_rows',
    )
    terminal = replace_once(
        terminal,
        'reader.query("SELECT v FROM terminal_io_control")',
        'control_rows(reader)',
    )
    assert "terminal_io_control" not in terminal

    assert opened.count("assert retired is caught.value") == 3
    opened = opened.replace("assert retired is caught.value", "assert retired is None")
    opened = replace_once(
        opened,
        "    deadline = clock.monotonic_ns() + allowance\n\n    def current() -> None:\n"
        '        if clock.monotonic_ns() >= deadline:\n            raise TimeoutError("original startup deadline")\n',
        "    deadline = clock.monotonic_ns() + allowance\n"
        '    expired = TimeoutError("original startup deadline")\n\n    def current() -> None:\n'
        "        if clock.monotonic_ns() >= deadline:\n            raise expired\n",
    )
    opened = replace_once(
        opened,
        "    # Ordinary deadline expiry is not fatal storage poison: actual cleanup completes.\n"
        "    assert retired is None\n",
        "    # Ordinary deadline expiry is not fatal storage poison: actual cleanup completes.\n"
        "    assert caught.value is expired\n    assert retired is None\n",
    )
    opened = replace_once(
        opened,
        "            assert retired is None\n            assert not refused.existing_core_debt\n",
        "            assert retired is None\n"
        "            assert not refused.existing_core_debt\n"
        "            assert core_fds == []\n"
        "            assert writer.lock_still_held()\n"
        '            assert writer.query("PRAGMA synchronous") == [(2,)]\n',
    )
    # Preserve and inspect the actual native refusal after the successful cleanup.
    opened = replace_once(
        opened,
        "            assert retired is None\n            assert not refused.existing_core_debt\n",
        "            assert isinstance(caught.value, WriterLockHeldError)\n"
        "            assert retired is None\n            assert not refused.existing_core_debt\n",
    )
    startup = replace_once(
        startup,
        'assert audit.rows_with_prefix("fn23.cancelled_startup") == ()',
        'assert audit.rows_with_prefix("fn23.") == ()',
    )

    for path, text in zip(targets, (terminal, opened, startup), strict=True):
        path.write_text(text, encoding="utf-8", newline="\n")
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
