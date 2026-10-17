import json
import sys

from trader.config.bootstrap import parse_bootstrap
from trader.config.errors import ConfigError
from trader.config.keys import default_registry

reg = default_registry()
key = reg.resolve("trigger.session_filter.windows_utc")
print("recursion limit", sys.getrecursionlimit())
for depth in (100, 400, 700, 900, 950, 990, 1100):
    text = "[" * depth + "]" * depth
    try:
        reg.parse_value(key, text)
        print("row depth", depth, "-> accepted?!")
    except ConfigError as e:
        print("row depth", depth, "-> ConfigError", [i.kind.value for i in e.issues])
    except BaseException as e:  # noqa
        print("row depth", depth, "-> NON-ConfigError", type(e).__name__)

base = r"""
[paths]
data_dir = 'C:\TD\data'
backups_dir = 'C:\TD\backups'
logs_dir = 'C:\TD\logs'
run_dir = 'C:\TD\run'
[dashboard]
port = 8765
[ipc]
kind = 'named_pipe'
[release]
current = '0.1.0'
"""
for depth in (100, 400, 700, 900, 990):
    arr = "[" * depth + "]" * depth
    text = base + f"\nextra = {arr}\n"
    try:
        parse_bootstrap(text)
        print("toml depth", depth, "-> accepted?!")
    except ConfigError as e:
        print("toml depth", depth, "-> ConfigError", [i.kind.value for i in e.issues])
    except BaseException as e:  # noqa
        print("toml depth", depth, "-> NON-ConfigError", type(e).__name__)
