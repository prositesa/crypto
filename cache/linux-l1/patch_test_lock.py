"""Throwaway patch helper for tests/unit/scaffold/test_lock.py (L1). Not part of the tree."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "tests" / "unit" / "scaffold" / "test_lock.py"
t = P.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global t
    assert t.count(old) == 1, (old[:80], t.count(old))
    t = t.replace(old, new)


rep('''    for command in (plain, cut):  # the cutoff never weakens the wheels-only resolution
        assert {"--only-binary=:all:", "--dry-run", "--isolated"} <= set(command)


def test_generate_refuses_a_bad_cutoff_before_it_touches_the_network_or_the_files() -> None:
    before = {path: path.read_bytes() for path in [*all_lock_files(), MANIFEST]}
    with pytest.raises(LockError, match="cutoff"):
        generate(Path("no-such-dir") / "python.exe", "P14D")  # would fail differently if it ran pip
    assert before == {path: path.read_bytes() for path in before}


def test_the_cutoff_belongs_to_generate_only() -> None:
    with pytest.raises(SystemExit) as caught:
        lock_main(["verify", "--uploaded-prior-to", "2026-09-25T00:00:00Z"])
    assert caught.value.code == 2
''', (Path(__file__).with_name("test_lock_middle.txt")).read_text(encoding="utf-8"))

P.write_text(t, encoding="utf-8", newline="\n")
print("patched")
