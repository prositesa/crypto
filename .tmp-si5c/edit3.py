from pathlib import Path

p = Path("src/trader_safebox/gate/verbs.py")
s = p.read_text(encoding="utf-8")
s = s.replace("    def __call__(  # noqa: PLR0911 - each refusal of the closed schema closes\n", "    def __call__(\n")
old = "    def _read(\n        self,\n        request_id: str,"
assert s.count(old) == 1
s = s.replace(old, "    def _read(  # noqa: PLR0911, PLR0913 - one answer per step of the order\n        self,\n        request_id: str,")
p.write_text(s, encoding="utf-8", newline="\n")
p = Path("src/trader_safebox/gate/peerauth.py")
s = p.read_text(encoding="utf-8")
old = 'PEER_AUTH: Final = "uid"\n'
assert old in s
s = s.replace(old, 'PEER_AUTH: Final[str] = "uid"\n')
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
