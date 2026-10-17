"""Run the REAL command line entry (``entry.main``) of the ``market`` group with no network.

What it proves (dynamic, on the real composition root and the real transports):
  * which environment variables are read (os.environ / os.getenv are traced) and by whom;
  * whether the Windows registry is opened (audit events winreg.*);
  * whether the Vault is built (WindowsVault replaced by a bomb) or the Credential Manager is
    called (win32cred functions replaced by bombs);
  * which host names the transports try to resolve (socket.getaddrinfo is replaced: it records the
    name and then fails, so NO packet leaves the machine);
  * which files are opened, which processes are started, whether ctypes is used.

usage: python -I -X utf8 audit_market.py <command words after 'market'...>
"""

import os
import sys
import traceback

SRC = r"C:\Users\NSDAA\CRYPTO\src"
ROOT = r"C:\Users\NSDAA\CRYPTO"
sys.path.insert(0, SRC)
sys.path.insert(0, ROOT)

EVENTS: list[str] = []
ENV_READS: list[tuple[str, str]] = []
HOSTS: list[str] = []
OPENS: list[str] = []
INTERESTING = (
    "winreg.", "ctypes.", "subprocess.", "os.system", "os.exec", "os.spawn", "os.startfile",
    "socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname", "socket.__new__",
    "pty.", "webbrowser", "urllib.Request", "http.client", "ftplib", "smtplib", "telnetlib",
    "os.putenv", "os.unsetenv", "shutil.", "os.remove", "os.rename", "os.mkdir", "os.rmdir",
    "sqlite3.", "mmap.", "pickle.", "marshal.", "compile", "exec", "code.",
)


def caller() -> str:
    for frame in reversed(traceback.extract_stack(limit=12)[:-2]):
        name = frame.filename.replace("\\", "/")
        if "/lib/os.py" in name.lower() or name.endswith("/os.py"):
            continue
        if "audit_market" in name:
            continue
        return f"{name.split('/')[-3]}/{name.split('/')[-2]}/{name.split('/')[-1]}:{frame.lineno}"
    return "?"


def hook(event: str, args: tuple[object, ...]) -> None:
    if event == "open":
        path = str(args[0])
        OPENS.append(path)
    if event.startswith(INTERESTING):
        EVENTS.append(f"{event} {str(args)[:140]}")
    if event == "import":
        module = str(args[0])
        if module.split(".")[0] in {"win32cred", "win32crypt", "keyring", "cryptography", "winreg"} or module.startswith(
            "trader.admin.vault"
        ):
            EVENTS.append(f"import {module}")


sys.addaudithook(hook)


class TracedEnviron(os._Environ):  # type: ignore[type-arg]
    def __getitem__(self, key):  # type: ignore[no-untyped-def]
        ENV_READS.append((str(key), caller()))
        return super().__getitem__(key)

    def get(self, key, default=None):  # type: ignore[no-untyped-def]
        ENV_READS.append((str(key), caller()))
        return super().get(key, default)

    def __contains__(self, key):  # type: ignore[no-untyped-def]
        ENV_READS.append((str(key), caller() + " (contains)"))
        return super().__contains__(key)

    def __iter__(self):  # type: ignore[no-untyped-def]
        ENV_READS.append(("<iterate all>", caller()))
        return super().__iter__()

    def items(self):  # type: ignore[no-untyped-def]
        ENV_READS.append(("<items all>", caller()))
        return super().items()

    def keys(self):  # type: ignore[no-untyped-def]
        ENV_READS.append(("<keys all>", caller()))
        return super().keys()

    def copy(self):  # type: ignore[no-untyped-def]
        ENV_READS.append(("<copy all>", caller()))
        return super().copy()


_old = os.environ
traced = TracedEnviron(_old._data, _old.encodekey, _old.decodekey, _old.encodevalue, _old.decodevalue)
os.environ = traced  # type: ignore[assignment]

# Sentinels: if anything reads them and puts them on the wire or on the screen, the run shows it.
os.putenv("BINANCE_API_SECRET", "SENTINEL-SECRET-0123456789")
os.environ.data if False else None
traced_data = traced._data
for name, value in (
    ("BINANCE_API_SECRET", "SENTINEL-SECRET-0123456789"),
    ("BINANCE_API_KEY", "SENTINEL-APIKEY-0123456789"),
    ("HTTPS_PROXY", "http://127.0.0.1:9"),
    ("HTTP_PROXY", "http://127.0.0.1:9"),
    ("ALL_PROXY", "http://127.0.0.1:9"),
    ("SSL_CERT_FILE", r"C:\nonexistent\ca.pem"),
    ("SSLKEYLOGFILE", r"C:\nonexistent\keylog.txt"),
):
    traced_data[traced.encodekey(name)] = traced.encodevalue(value)

import socket  # noqa: E402


def fake_getaddrinfo(host, port, *args, **kwargs):  # type: ignore[no-untyped-def]
    HOSTS.append(f"{host}:{port}")
    raise socket.gaierror(11001, "audit: no network in this run")


socket.getaddrinfo = fake_getaddrinfo  # type: ignore[assignment]

# Bombs on every door to the Vault and the Credential Manager.
BOMBS: list[str] = []


def bomb(name: str):  # type: ignore[no-untyped-def]
    def _bomb(*args, **kwargs):  # type: ignore[no-untyped-def]
        BOMBS.append(name)
        raise AssertionError(f"BOMB {name}")

    return _bomb


try:
    import win32cred  # noqa: E402

    for attr in ("CredRead", "CredWrite", "CredDelete", "CredEnumerate"):
        setattr(win32cred, attr, bomb(f"win32cred.{attr}"))
    WIN32CRED = "patched"
except ImportError:
    WIN32CRED = "absent"

from trader.admin.ctl import entry  # noqa: E402
from trader.admin.vault import windows  # noqa: E402

entry.WindowsVault = bomb("entry.WindowsVault")  # type: ignore[assignment]
windows.WindowsVault.__init__ = bomb("WindowsVault.__init__")  # type: ignore[method-assign]
entry.StdConsole = bomb("StdConsole")  # type: ignore[assignment]
entry.BinanceWiring = bomb("BinanceWiring")  # type: ignore[assignment]


def main() -> None:
    words = sys.argv[1:]
    code = entry.main(["market", *words])
    print(f"\n=== exit code {code}")
    print(f"win32cred: {WIN32CRED}; bombs triggered: {BOMBS}")
    print("=== hosts the transports tried to resolve:")
    for host in dict.fromkeys(HOSTS):
        print("   ", host)
    print("=== environment reads (key, first caller):")
    seen: dict[str, str] = {}
    for key, where in ENV_READS:
        seen.setdefault(key, where)
    for key, where in seen.items():
        print(f"    {key:<28} {where}")
    print("=== interesting audit events:")
    for event in dict.fromkeys(EVENTS):
        print("   ", event)
    print("=== files opened for reading outside the stdlib/venv:")
    for path in dict.fromkeys(OPENS):
        lowered = path.lower()
        if any(part in lowered for part in ("site-packages", "python314", "__pycache__", ".pyc")):
            continue
        if lowered.endswith(".py") and "crypto" in lowered:
            continue
        print("   ", path[:160])


if __name__ == "__main__":
    main()
