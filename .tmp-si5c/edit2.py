from pathlib import Path


def sub(path: str, old: str, new: str, count: int = 1) -> None:
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == count, (path, old[:60], s.count(old))
    p.write_text(s.replace(old, new), encoding="utf-8", newline="\n")


sub(
    "src/trader_safebox/gate/bench.py",
    '    def __enter__(self) -> "_Load":',
    "    def __enter__(self) -> Self:",
)
sub("src/trader_safebox/gate/bench.py", "from typing import Final\n", "from typing import Final, Self\n")
sub(
    "src/trader_safebox/gate/decoder.py",
    "    pause: Callable[[float], None] = time.sleep,",
    "    pause: Callable[[float], None] = time.sleep,  # noqa: TID251 - sleep(0) yields the GIL",
)
sub(
    "src/trader_safebox/gate/server.py",
    "class Listener:\n    \"\"\"One AF_UNIX listener of the matrix: admission at accept, one thread per connection.\"\"\"\n\n    def __init__(\n",
    "class Listener:\n    \"\"\"One AF_UNIX listener of the matrix: admission at accept, one thread per connection.\"\"\"\n\n    def __init__(  # noqa: PLR0913 - the matrix socket, its address and each seam explicit\n",
)
sub(
    "src/trader_safebox/gate/timeprobe.py",
    "def server_ms(venue: Venue, body: bytes) -> int | None:",
    "def server_ms(venue: Venue, body: bytes) -> int | None:  # noqa: PLR0911 - one form per venue",
)
sub(
    "src/trader_safebox/gate/verbs.py",
    "class ReplaceStop:",
    "class ReplaceStop:",
)
sub(
    "src/trader_safebox/gate/web.py",
    "        if not release or len(release) > 64 or not release.isascii() or not release.isprintable():",
    "        if (\n            not release\n            or len(release) > RELEASE_ID_MAX\n            or not release.isascii()\n            or not release.isprintable()\n        ):",
)
sub(
    "src/trader_safebox/gate/web.py",
    "COOKIE_MAX: Final = 256\n",
    "COOKIE_MAX: Final = 256\nRELEASE_ID_MAX: Final = 64\n",
)
p = Path("src/trader_safebox/gate/verbs.py")
s = p.read_text(encoding="utf-8")
i = s.index("class ReplaceStop:")
j = s.index("    def __call__(", i)
s = s[:j] + "    def __call__(  # noqa: PLR0911 - each refusal of the closed schema closes\n" + s[j + len("    def __call__(\n"):]
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
