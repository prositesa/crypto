"""Only add pre-Windows canonical freeze comparison before any test invocation."""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
path = HERE / "read_source_prerequisite_proofs.py"
before = path.read_bytes()
assert hashlib.sha256(before).hexdigest() == "343373919c527b3956bf29ef92553196b0bb270ef106c6f02515f89de80d76e5"
history = HERE / "source-prerequisite-helper-history"
history.mkdir(exist_ok=True)
with (history / "read-source-prerequisite-proofs-before-canonical-freeze.py").open("xb") as stream:
    stream.write(before)
text = before.decode()
old = '    assert lr["hashes_before"] == lr["hashes_after"] and lr["files_unchanged"] is True'
assert text.count(old) == 1
text = text.replace(old, old + '\n    assert lr["hashes_before"] == read(HERE / "source-prerequisite-canonical-freeze.json")')
assert path.read_bytes() == before
path.write_text(text, encoding="utf-8", newline="\n")
print(hashlib.sha256(path.read_bytes()).hexdigest())
