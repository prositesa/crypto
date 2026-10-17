"""Probe the L5 bootstrap path rules (run inside the Linux runner, tree at /src)."""
import sys

sys.path.insert(0, "/src/src")
from trader.config.bootstrap import ConfigError, parse_bootstrap  # noqa: E402

BASE = {"data_dir": "/data/state", "backups_dir": "/data/backups", "logs_dir": "/data/logs",
        "run_dir": "/data/run"}


def text(paths):
    lines = ["[paths]"] + [f'{k} = "{v}"' for k, v in paths.items()]
    lines += ["[dashboard]", "port = 8443", "[ipc]", 'kind = "unix_socket"', "[release]",
              'current = "0.2.0"']
    return "\n".join(lines) + "\n"


for field, value in [
    ("data_dir", "/home/trader"), ("data_dir", "/home/trader/x"), ("data_dir", "/home/trader2"),
    ("data_dir", "/home/Trader/x"), ("data_dir", "/home//trader/x"), ("data_dir", "/home/./trader"),
    ("data_dir", "/home/trader/../x"), ("data_dir", "/home"),
    ("run_dir", "/tmp/trader-run"), ("run_dir", "/dev/shm/trader-run"),
    ("run_dir", "/var/tmp/trader-run"), ("backups_dir", "/tmp/backups"),
]:
    paths = {**BASE, field: value}
    try:
        parse_bootstrap(text(paths))
        verdict = "ACCEPTED"
    except ConfigError as exc:
        verdict = "refused: " + "; ".join(sorted({i.kind.name for i in exc.issues}))
    print(f"{field}={value!r}: {verdict}")
