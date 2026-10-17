import sys
sys.path.insert(0, ".")
from tests.unit.vault.support import run, FakeCredentialBackend
for typed in ("e", " ", "7", "          "):
    r = run(["secret", "set", "demo_secret"], hidden=[typed, typed])
    print(repr(typed), "->", repr(r.stderr))

from trader.admin.vault.windows import WindowsVault
from trader.admin.vault.keypairs import KeyManager
from trader_domain.clock import ManualClock

class Rec(FakeCredentialBackend):
    def __init__(self):
        super().__init__(); self.reads = []
    def read(self, target):
        self.reads.append(target); return super().read(target)

rec = Rec()
vault = WindowsVault("trader-probe-fix", backend=rec)
km = KeyManager(vault, ManualClock(0))
km.generate("binance_read")
rec.reads.clear()
km.set_api_key_id("binance_read", "A" * 64)
print("set-id private reads:", [r for r in rec.reads if r.endswith("_private")])
rec.reads.clear()
km.list_keys(); km.record("binance_read"); km.public_key_pem("binance_read")
print("list/record/public private reads:", [r for r in rec.reads if r.endswith("_private")])
