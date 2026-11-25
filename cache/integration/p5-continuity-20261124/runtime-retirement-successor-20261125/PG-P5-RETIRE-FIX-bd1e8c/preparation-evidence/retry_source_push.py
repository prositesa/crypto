"""Retry only the recorded source commit push after verified GitHub server500."""
import importlib.util
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Source push cwd differs")
spec = importlib.util.spec_from_file_location("retirement_successor_push_guard", "C:/Users/NSDAA/CRYPTO/.cache/p5-closure-20261123/checked_git_evidence.py")
guard = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = guard
spec.loader.exec_module(guard)
if guard.git(ROOT, "rev-parse", "HEAD") != "bd1e8cab190af7b5433e66c1c6612303df1bfde6" or guard.git(ROOT, "status", "--porcelain"):
    raise RuntimeError("Preserve moved/dirty source")
for args in (("remote", "get-url", "origin"), ("remote", "get-url", "--push", "origin")):
    if guard.git(ROOT, *args) != "https://github.com/prositesa/crypto.git":
        raise RuntimeError("Unexpected authorized remote")
print(guard.git(ROOT, "push", "origin", "HEAD:codex/p5-runtime-retirement-test-20261125"))
