"""Cache-only exact file/MANIFEST pin refresh; no product imports or tests."""

import hashlib
import json
import re
import subprocess
import tomllib
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
SOURCE = OUT / "source"
BASE = "4177daafeb8bc5ec4c1b5c1b890641a857508b29"
relative = "tests/safebox/gate/test_peers.py"
before = subprocess.run(["git", "show", BASE + ":" + relative], cwd=ROOT, check=True, capture_output=True).stdout
old_pin = "690db588526a20aeefd87435c19eb948a7ef197c8013a0cd1e020cbb9bd103f2"
new_pin = hashlib.sha256((SOURCE / "src/trader_safebox/data/peers.toml").read_bytes()).hexdigest()
assert before.count(old_pin.encode()) == 1
after = before.replace(old_pin.encode(), new_pin.encode())
after += b'''\n\ndef test_release_health_export_and_explicit_key_init_stay_on_the_admitted_root_peer() -> None:\n    added = {"release.health", "release.export", "approval.initialize"}\n    assert added <= socket_policy("root.sock").peers[0].verbs\n    for name in ("sbox.sock", "sbgk.sock", "attest.sock", "web.sock"):\n        assert all(not added.intersection(peer.verbs) for peer in socket_policy(name).peers.values())\n'''
destination = SOURCE / relative
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_bytes(after)

manifest_path = SOURCE / "src/trader_safebox/data/MANIFEST.toml"
text = manifest_path.read_text(encoding="utf-8")
rows = {row["path"]: row for row in tomllib.loads(text)["file"]}
changes = []
for path in sorted(SOURCE.rglob("*")):
    if not path.is_file():
        continue
    relative = path.relative_to(SOURCE).as_posix()
    if relative == "src/trader_safebox/data/MANIFEST.toml" or not relative.startswith(("src/trader_safebox/", "tests/safebox/", "tests/invariants/")):
        continue
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if relative in rows:
        old = rows[relative]["sha256"]
        pattern = '(path = "' + re.escape(relative) + '"\nkind = "[^"\\n]+"\nsha256 = ")[0-9a-f]{64}("'
        pattern += ')'
        text, count = re.subn(pattern, lambda match: match[1] + digest + match[2], text)
        assert count == 1, relative
    else:
        old = None
        text += f'\n[[file]]\npath = "{relative}"\nkind = "FILE"\nsha256 = "{digest}"\n'
    changes.append({"path": relative, "previous_sha256": old, "sha256": digest, "kind_unchanged_or_new_FILE": True})
manifest_path.write_text(text, encoding="utf-8", newline="\n")
(OUT / "manifest-delta.json").write_text(json.dumps({"rows": changes, "peer_matrix_old_sha256": old_pin, "peer_matrix_sha256": new_pin, "frozen_kinds_changed": False}, indent=2) + "\n", encoding="utf-8")
