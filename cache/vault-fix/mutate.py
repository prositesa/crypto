"""Run the new tests against the OLD behaviour of each fixed spot; every run must fail."""
import sys
import pytest

which = sys.argv[1]
files: list[str] = []

if which == "masker_old":
    from trader.admin.vault import scrub
    from trader.admin.vault.secret import Secret
    def add(self, value):
        raw = value.reveal() if isinstance(value, Secret) else value.encode("utf-8") if isinstance(value, str) else bytes(value)
        if not raw:
            return
        self._needles |= {f for f in scrub._renderings(raw) if f}
    scrub.Masker.add = add
    files = ["tests/unit/vault/test_masker_floor.py"]
elif which == "remember_old":
    from trader.admin.vault import commands
    def remember(ctx, typed):
        ctx.masker.add(typed)
    commands._remember = remember
    files = ["tests/unit/vault/test_masker_floor.py"]
elif which == "set_id_old":
    from trader.admin.vault import keypairs
    from trader.admin.vault.errors import KeyNotFoundError
    orig = keypairs.KeyManager.set_api_key_id
    def set_api_key_id(self, label, api_key_id):
        if not self._vault.exists(keypairs.private_entry(label)):
            raise KeyNotFoundError("no private key for the label")
        return orig(self, label, api_key_id)
    keypairs.KeyManager.set_api_key_id = set_api_key_id
    files = ["tests/unit/vault/test_private_half.py", "tests/unit/vault/test_keypairs.py"]
elif which == "generate_old":
    from trader.admin.vault import keypairs
    from trader.admin.vault.errors import KeyExistsError
    orig = keypairs.KeyManager.generate
    def generate(self, label):
        if self._vault.exists(keypairs.private_entry(label)) or self._vault.exists(keypairs.record_entry(label)):
            raise KeyExistsError("exists")
        return orig(self, label)
    keypairs.KeyManager.generate = generate
    files = ["tests/unit/vault/test_private_half.py", "tests/unit/vault/test_keypairs.py"]
elif which == "read_key_old":
    from trader.admin.ctl import real_wiring
    from trader.admin.ctl.wiring import KeyNotReadyError
    from trader.admin.vault.keypairs import private_entry
    orig = real_wiring.BinanceWiring.read_key
    def read_key(self, label):
        if not self._vault.exists(private_entry(label)):
            raise KeyNotReadyError("the key pair has no private key")
        return orig(self, label)
    real_wiring.BinanceWiring.read_key = read_key
    files = ["tests/unit/ctl/test_real_wiring.py"]
else:
    raise SystemExit("unknown")

raise SystemExit(pytest.main([*files, "-p", "no:cacheprovider", "-q", "--no-header", "-W", "ignore"]))
