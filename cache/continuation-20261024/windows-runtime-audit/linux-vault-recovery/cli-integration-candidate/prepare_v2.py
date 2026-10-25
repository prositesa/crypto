"""Only capture original master ownership and author two causal cache controls."""
import ast
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUT = BASE / "v2"
ready_bytes = (BASE / "source-ready.json").read_bytes()
assert hashlib.sha256(ready_bytes).hexdigest() == "93c9e76c6349a0a91cf073963aacba240cf2883cfec9521149a1690999f97a01"
ready = json.loads(ready_bytes)
names = ["src/trader/admin/vault/production.py", "tests/unit/vault/test_linux_cli.py"]
for name in names:
    raw = (BASE / "source" / name).read_bytes()
    row = next(r for r in ready["source"] if r["path"] == name)
    assert hashlib.sha256(raw).hexdigest() == row["after_sha256"]
    old = OUT / "originals" / name
    old.parent.mkdir(parents=True, exist_ok=True)
    if old.exists():
        assert old.read_bytes() == raw
    else:
        old.write_bytes(raw)
    target = OUT / "source" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    assert not target.exists(), "preserve any existing v2 candidate instead of overwriting"
    target.write_bytes(raw)

path = OUT / "source" / names[0]
text = path.read_text(encoding="utf-8")
assert text.count("    intake = None\n") == 1
text = text.replace("    intake = None\n", "    intake = None\n    original_current = original_next = None\n")
before = '''        if intake.current is not None:
            intake.current.register_with(masker)
        if intake.next is not None:
            intake.next.register_with(masker)
'''
after = '''        # KeyIntake is frozen but not authority against object.__setattr__ in a
        # derivation callback. Keep our original custody refs through cleanup.
        original_current, original_next = intake.current, intake.next
        if original_current is not None:
            original_current.register_with(masker)
        if original_next is not None:
            original_next.register_with(masker)
'''
assert text.count(before) == 1
text = text.replace(before, after)
before = '''        if intake is not None:
            if intake.current is not None:
                intake.current.wipe()
            if intake.next is not None:
                intake.next.wipe()
        del intake, keys, key_fd
'''
after = '''        if original_current is not None:
            original_current.wipe()
        if original_next is not None:
            original_next.wipe()
        del intake, original_current, original_next, keys, key_fd
'''
assert text.count(before) == 1
text = text.replace(before, after)
ast.parse(text)
path.write_bytes(text.encode())

new_test = '''

@pytest.mark.parametrize("derive_fails", [False, True], ids=["returned", "refused"])
def test_derivation_cannot_swap_which_original_masters_are_registered_and_wiped(
    directory: Path, monkeypatch: pytest.MonkeyPatch, derive_fails: bool
) -> None:
    del directory
    current = VaultKey(bytes(range(32)))
    next_key = VaultKey(bytes(reversed(range(32))))
    replacement = VaultKey(b"R" * 32)
    current_text, next_text = current.render_text(), next_key.render_text()
    replacement_text = replacement.render_text()
    intake = KeyIntake(current, next_key, ())
    native_masker = Masker()
    actual_derive = production.derive_intake
    monkeypatch.setattr(production, "read_key_intake", lambda _fd: intake)
    monkeypatch.setattr(production, "Masker", lambda: native_masker)

    def changed(value: KeyIntake) -> FileKeys:
        derived = actual_derive(value)
        object.__setattr__(value, "current", None)
        object.__setattr__(value, "next", replacement)
        if derive_fails:
            raise ValueError("synthetic callback refused after changing roles")
        return derived

    monkeypatch.setattr(production, "derive_intake", changed)
    try:
        if derive_fails:
            with pytest.raises(VaultUnavailableError, match="vault composition refused") as caught:
                production.production_vault(ManualClock(0), key_fd=3)
            assert caught.value.__context__ is None
        else:
            composed = production.production_vault(ManualClock(0), key_fd=3)
            assert composed.masker is native_masker
            assert composed.file_keys.current is not None
            assert composed.file_keys.next is not None
        assert current.is_wiped and next_key.is_wiped
        assert not replacement.is_wiped
        assert native_masker.mask(current_text) == "***"
        assert native_masker.mask(next_text) == "***"
        assert native_masker.mask(replacement_text) == replacement_text
    finally:
        current.wipe()
        next_key.wipe()
        replacement.wipe()
'''
path = OUT / "source" / names[1]
text = path.read_text(encoding="utf-8") + new_test
ast.parse(text)
path.write_bytes(text.encode())
print("v1 exact and untouched; v2 only2 authored; new causal controls static expected2/native0")
