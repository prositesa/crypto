from trader.config.bootstrap import parse_bootstrap
from trader.config.errors import ConfigError
from trader.config.keys import default_registry
from trader.config.settings import build_settings
from trader.config.bootstrap import parse_bootstrap as pb
from trader.config.rows import ConfigRow, ActorRef
from trader.config.vocab import ActorKind, KeyClass

SECRET = "sk-" + "A1b2C3d4E5f6G7h8I9j0" * 3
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
# 1. secret as an unknown TOML key name
try:
    parse_bootstrap(base + f"\n{SECRET} = 1\n")
except ConfigError as e:
    print("unknown-key name echoed:", SECRET in str(e), "|", str(e)[:150])
# 2. secret as an unknown table name
try:
    parse_bootstrap(base + f"\n[{SECRET}]\nx = 1\n")
except ConfigError as e:
    print("unknown-table name echoed:", SECRET in str(e))
# 3. secret as a config row key
try:
    row = ConfigRow(key=SECRET, key_class=KeyClass.H, type_name="bool", value_json="true", version=1,
                    ts_utc_ns=1, actor=ActorRef(kind=ActorKind.HUMAN))
    build_settings(parse_bootstrap(base.replace("'0.1.0'", "'1'")), [row])
except ConfigError as e:
    print("row key echoed:", SECRET in str(e), "|", str(e)[:120])
# 4. secret in a value of the wrong type for a bool key
try:
    row = ConfigRow(key="setup.complete", key_class=KeyClass.H, type_name="bool", value_json=f'"{SECRET}"', version=1,
                    ts_utc_ns=1, actor=ActorRef(kind=ActorKind.HUMAN))
    build_settings(parse_bootstrap(base), [row])
except ConfigError as e:
    print("row value echoed:", SECRET in str(e), "|", str(e)[:120])
# 5. non-cp1256 characters in a key name: printing the error on a cp1256 console
try:
    parse_bootstrap(base + "\n\u00e1\u00e9 = 1\n")
except ConfigError as e:
    s = str(e)
    try:
        s.encode("cp1256")
        print("cp1256 printable")
    except UnicodeEncodeError:
        print("error text NOT encodable in cp1256 (print() to a cp1256 console would raise):", ascii(s)[:100])
