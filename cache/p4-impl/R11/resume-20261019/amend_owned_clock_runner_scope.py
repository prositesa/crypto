"""Preserve first helper drafts and clarify internal ownership scope; no runtime."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
history = HERE / "owned-clock-helper-history"
history.mkdir(exist_ok=False)
changes = {
    "check_owned_clock_windows.py": (
        "604af20f92780fab4c55f2de7148a1c5b9dd6ead680e9795cb4eecd0470fd507",
        [('One isolated Windows run of noninstall probe and locked capture tests.', 'One isolated Windows run of internal owned-clock and affected repository tests.')],
    ),
    "read_owned_clock_proofs.py": (
        "7def36e02fd707a80cc679c334f1cf222bfa2989d684dbb5bbab95f8f4c78c44",
        [('no source owner, ENTRY or full R11 acceptance', 'no complete runtime source closure, ENTRY or full R11 acceptance'), ('"source_owner_or_entry_authority": False', '"complete_runtime_source_or_entry_authority": False')],
    ),
}
result = {}
for name, (expected, replacements) in changes.items():
    path = HERE / name
    before = path.read_bytes()
    assert hashlib.sha256(before).hexdigest() == expected
    with (history / ("first-" + name)).open("xb") as stream:
        stream.write(before)
    text = before.decode()
    for old, new in replacements:
        assert text.count(old) == 1
        text = text.replace(old, new)
    assert path.read_bytes() == before
    path.write_text(text, encoding="utf-8", newline="\n")
    result[name] = {"first": expected, "final": hashlib.sha256(path.read_bytes()).hexdigest()}
with (HERE / "owned-clock-runner-scope-amendment.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump({"scope": "Docstring and output scope/key clarification only, no execution behavior change", "hashes": result, "tests_run": 0}, stream, indent=2); stream.write("\n")
print(json.dumps(result))
