from pathlib import Path

p = Path("C:/Users/NSDAA/CRYPTO/tests/unit/scaffold/test_hypothesis.py")
s = p.read_text(encoding="utf-8")


def sub(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, new)


sub('''def run_under_seed(files: list[Path], seed: int, *, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run ``files`` in a nested pytest with ``--hypothesis-seed=seed``.

    An explicit seed overrides the random choice (and the profile's ``derandomize``) and keeps the
    run away from the example database. The profile is forced to ``dev`` so that an outer
    ``thorough`` run does not nest 10000 examples, and UTF-8 is forced so that the captured output
    decodes whatever the default Windows code page is.
    """''', '''def run_under_seed(
    files: list[Path], seed: int, *, cwd: Path, basetemp: Path
) -> subprocess.CompletedProcess[str]:
    """Run ``files`` in a nested pytest with ``--hypothesis-seed=seed``.

    An explicit seed overrides the random choice (and the profile's ``derandomize``) and keeps the
    run away from the example database. The profile is forced to ``dev`` so that an outer
    ``thorough`` run does not nest 10000 examples, and UTF-8 is forced so that the captured output
    decodes whatever the locale is.

    ``basetemp`` keeps the nested run's temporary directories under the outer run's own (a
    ``tmp_path``): the Store refuses a database off a local disk, and pytest's default, ``/tmp``,
    is the container's overlay root in the Linux gate and often a tmpfs elsewhere.
    """''')
sub('''            sys.executable, "-m", "pytest", *(str(path) for path in files),
            "-p", "no:cacheprovider", "-q", f"--hypothesis-seed={seed}",''', '''            sys.executable, "-m", "pytest", *(str(path) for path in files),
            "-p", "no:cacheprovider", "-q", f"--hypothesis-seed={seed}", f"--basetemp={basetemp}",''')
sub('''def test_every_property_test_passes_under_a_fixed_seed(seed: int) -> None:
    files = property_test_files()
    assert files
    done = run_under_seed(files, seed, cwd=PROJECT_ROOT)''', '''def test_every_property_test_passes_under_a_fixed_seed(seed: int, tmp_path: Path) -> None:
    files = property_test_files()
    assert files
    done = run_under_seed(files, seed, cwd=PROJECT_ROOT, basetemp=tmp_path / "nested")''')
sub('''    done = run_under_seed([planted], SEEDS[0], cwd=tmp_path)''', '''    done = run_under_seed([planted], SEEDS[0], cwd=tmp_path, basetemp=tmp_path / "nested")''')
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
