"""Throwaway patch helper: the resolve_arch wiring test (L1). Not part of the tree."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "tests" / "unit" / "scaffold" / "test_lock.py"
t = P.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global t
    assert t.count(old) == 1, (old[:80], t.count(old))
    t = t.replace(old, new)


rep("import pytest\nfrom scripts.lock import (\n", "import pytest\nfrom scripts import lock as lock_module\nfrom scripts.lock import (\n")
rep("    LockError,\n    Wheel,\n", "    LockError,\n    Pin,\n    Wheel,\n")
rep('''def test_a_held_resolution_must_equal_the_current_lock_minus_the_windows_names() -> None:''',
'''def _held_layout(tmp_path: Path) -> Layout:
    """A tree whose current locks hold purepkg 2.0 (and the Windows-only pywin32 in the dev lock)."""
    layout = Layout(tmp_path)
    layout.group_lock_dir.mkdir(parents=True)
    layout.pyproject.write_text(_pyproject_text(base=("purepkg==2.0",), dash=()), encoding="utf-8")
    layout.runtime_lock.write_text(_lock_text(_pin("purepkg", "2.0")), encoding="utf-8")
    (layout.group_lock_dir / "dash.lock").write_text(_lock_text(_pin("purepkg", "2.0")), "utf-8")
    dev = _lock_text(_pin("purepkg", "2.0"), _pin("pywin32", "312", HASH_B))
    layout.dev_lock.write_text(dev, encoding="utf-8")
    return layout


def _fake_linux(monkeypatch: pytest.MonkeyPatch, version: str) -> list[dict[str, str]]:
    """resolve_arch on a faked x86_64 Debian 13 whose pip resolves purepkg ``version``."""
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(platform, "libc_ver", lambda: ("glibc", "2.41"))
    monkeypatch.setattr(platform, "python_version", lambda: TARGET_PYTHON)
    monkeypatch.setattr(lock_module, "_pip_version", lambda _python: TARGET_PIP)
    seen: list[dict[str, str]] = []

    def fake_resolve(
        _python: Path,
        _requirements: list[str],
        constraints: dict[str, str] | None = None,
        _cutoff: str | None = None,
    ) -> dict[str, Pin]:
        seen.append(dict(constraints or {}))
        wheel = f"purepkg-{version}-py3-none-any.whl"
        return {"purepkg": Pin("purepkg", version, wheel, "c" * 64, None, True)}

    monkeypatch.setattr(lock_module, "resolve", fake_resolve)
    return seen


def test_resolve_holds_every_version_and_keeps_windows_names_out_of_the_constraints(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    layout = _held_layout(tmp_path)
    seen = _fake_linux(monkeypatch, "2.0")
    document = resolve_arch("x86_64", layout=layout, hold_from=layout.dev_lock, image="sha256:x")
    assert set(document["locks"]) == {"requirements.lock", "requirements-dev.lock",
                                      "deps/locks/dash.lock"}  # fmt: skip
    assert document["locks"]["requirements.lock"]["pins"]["purepkg"]["version"] == "2.0"
    assert (document["arch"], document["pip"], document["image"]) == ("x86_64", TARGET_PIP, "sha256:x")
    assert seen
    assert all(constraints == {"purepkg": "2.0"} for constraints in seen)


def test_a_held_resolution_that_moves_a_version_stops_the_re_lock(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    layout = _held_layout(tmp_path)
    _fake_linux(monkeypatch, "2.1")
    with pytest.raises(LockError, match="STOP"):
        resolve_arch("x86_64", layout=layout, hold_from=layout.dev_lock)


def test_a_held_resolution_must_equal_the_current_lock_minus_the_windows_names() -> None:''')

P.write_text(t, encoding="utf-8", newline="\n")
print("patched")
