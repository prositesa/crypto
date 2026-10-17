"""Write two one-pin lock files for the hash negative test (throwaway, .cache).

genuine.lock: the exact pin and hash from requirements.lock. tampered.lock: the same with one hex digit changed.
"""
import pathlib
import re

root = pathlib.Path("C:/Users/NSDAA/CRYPTO")
text = (root / "requirements.lock").read_text(encoding="utf-8").splitlines()
name = "annotated-doc"
pin = hexhash = ""
for i, line in enumerate(text):
    if line.startswith(name + "=="):
        pin = line.split()[0]
        hexhash = re.search(r"sha256:([0-9a-f]{64})", text[i + 1]).group(1)
        break
assert pin and hexhash
bad = ("0" if hexhash[0] != "0" else "1") + hexhash[1:]
assert bad != hexhash
bs = chr(92)
head = "--only-binary=:all:\n--require-hashes\n"
out = root / ".cache/closing"
(out / "genuine.lock").write_text(f"{head}{pin} {bs}\n    --hash=sha256:{hexhash}\n", encoding="utf-8")
(out / "tampered.lock").write_text(f"{head}{pin} {bs}\n    --hash=sha256:{bad}\n", encoding="utf-8")
print(pin, hexhash[:12], "->", bad[:12])
