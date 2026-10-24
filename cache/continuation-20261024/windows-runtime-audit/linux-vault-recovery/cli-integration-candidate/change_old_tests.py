"""Only approved old test seam/catalogue deltas in the cache candidate."""
from pathlib import Path

SOURCE = Path(__file__).resolve().parent / "source"


def replace(name, before, after, count=1):
    p = SOURCE / name
    text = p.read_text(encoding="utf-8")
    assert text.count(before) == count, (name, before, text.count(before))
    p.write_bytes(text.replace(before, after).encode())


imports = '''from trader.admin.vault.fileformat import FileKeys
from trader.admin.vault.production import ProductionVault
from trader.admin.vault.scrub import Masker
'''
name = "tests/unit/ctl/test_entry.py"
replace(name, 'from trader.admin.vault.memory import InMemoryVault\n', 'from trader.admin.vault.memory import InMemoryVault\n' + imports)
replace(name, '    monkeypatch.setattr(entry, "WindowsVault", lambda: vault)\n', '''    monkeypatch.setattr(entry, "guard_process", lambda: None)

    def composed(clock: SystemClock, *, key_fd: int | None = None) -> ProductionVault:
        assert key_fd is None
        return ProductionVault(vault, Masker(), FileKeys(None, None, ()), "/data/vault", 0, "trader", clock)

    monkeypatch.setattr(entry, "production_vault", composed)
''')
name = "tests/unit/ctl/test_market_entry.py"
replace(name, 'monkeypatch.setattr(entry, "WindowsVault", forbidden)', 'monkeypatch.setattr(entry, "production_vault", forbidden)')
replace(name, 'monkeypatch.setattr(entry, "StdConsole", forbidden)', 'monkeypatch.setattr(entry, "production_console", forbidden)')
replace(name, 'monkeypatch.setattr(entry, "BinanceWiring", forbidden)', 'monkeypatch.setattr(entry, "production_exchange_wiring", forbidden)\n    monkeypatch.setattr(entry, "guard_process", forbidden)')
replace(name, 'getattr(node.func, "id", "") == "WindowsVault"', 'getattr(node.func, "id", "") == "_main_private"')
name = "tests/unit/ctl/test_key_model_wiring.py"
replace(name, 'from trader.admin.vault.memory import InMemoryVault\n', 'from trader.admin.vault.memory import InMemoryVault\n' + imports)
replace(name, '    monkeypatch.setattr(entry, "WindowsVault", InMemoryVault)\n', '''    monkeypatch.setattr(entry, "guard_process", lambda: None)
    monkeypatch.setattr(
        entry, "production_vault",
        lambda clock, *, key_fd=None: ProductionVault(
            InMemoryVault(), Masker(), FileKeys(None, None, ()), "/data/vault", 0, "trader", clock
        ),
    )
''')
name = "tests/unit/vault/test_commands.py"
replace(name, 'from trader.admin.vault.memory import InMemoryVault\n', 'from trader.admin.vault.memory import InMemoryVault\n' + imports)
replace(name, '        ("secret", "delete"),\n    }', '''        ("secret", "delete"),
        ("vault", "new-key"),
        ("vault", "init"),
        ("vault", "status"),
        ("vault", "check"),
        ("vault", "rotate"),
        ("vault", "backup"),
        ("vault", "restore"),
    }''')
replace(name, '    names = {name for _, name in command_registry()}\n', '    names = {name for group, name in command_registry() if group in {"key", "secret"}}\n')
replace(name, '    monkeypatch.setattr(entry, "WindowsVault", lambda: vault)\n', '''    monkeypatch.setattr(entry, "guard_process", lambda: None)
    monkeypatch.setattr(
        entry, "production_vault",
        lambda clock, *, key_fd=None: ProductionVault(
            vault, Masker(), FileKeys(None, None, ()), "/data/vault", 0, "trader", clock
        ),
    )
''', count=2)
replace(name, 'monkeypatch.setattr(entry, "StdConsole", FakeConsole)', 'monkeypatch.setattr(entry, "production_console", FakeConsole)')

name = "tests/unit/ctl/test_risk_command.py"
replace(name, '    """The stand-in of ``WindowsVault`` was called."""', '    """The live forbidden secret-capable route was called."""')
replace(name, '    def vault() -> None:\n        called.append("WindowsVault")', '    def vault(_arguments: Sequence[str]) -> None:\n        called.append("_main_private")')
replace(name, '        "WindowsVault": vault,', '        "_main_private": vault,\n        "EXIT_USAGE": EXIT_USAGE,')
replace(name, 'assert called == ["_main_market", "WindowsVault"]', 'assert called == ["_main_market", "_main_private"]')
replace(name, '''    ``market`` modules and stand-ins for the Vault and the market route. entry imports the Windows
    vault at module level until task L6, so it is read here, never imported."""''', '''    ``market`` modules and live forbidden stand-ins for the secret-capable and market routes.
    The separate native cold-process tests also run the actual entry/module paths."""''')
print("existing test seams/catalogue prepared; old outcome/privacy assertions retained")
