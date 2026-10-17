from trader.admin.vault.windows import WindowsVault
from trader.admin.vault.keypairs import KeyManager
from trader_domain.clock import SystemClock

class Rec:
    def __init__(self): self.store = {}; self.reads = []
    def write(self, target, text): self.store[target] = text
    def read(self, target): self.reads.append(target); return self.store.get(target)
    def delete(self, target): return self.store.pop(target, None) is not None
    def targets(self, prefix): return tuple(t for t in self.store if t.startswith(prefix))

rec = Rec()
vault = WindowsVault("trader-probe-review", backend=rec)
km = KeyManager(vault, SystemClock())
km.generate("binance_read")
rec.reads.clear()
km.set_api_key_id("binance_read", "A" * 64)
print("set_api_key_id read the PRIVATE entry:", any(t.endswith("key_binance_read_private") for t in rec.reads))
rec.reads.clear()
km.list_keys()
print("list_keys read the PRIVATE entry:", any(t.endswith("key_binance_read_private") for t in rec.reads))
rec.reads.clear()
from trader.admin.ctl.real_wiring import BinanceWiring, production_settings
from trader.admin.vault.scrub import Masker
w = BinanceWiring(keys=km, vault=vault, clock=SystemClock(), masker=Masker(), settings=production_settings())
w.read_key("binance_read")
print("exchange status read_key() read the PRIVATE entry:", any(t.endswith("key_binance_read_private") for t in rec.reads))
