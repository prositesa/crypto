"""Cache-only byte-verified dependency projection plus explicit build join delta."""

import hashlib
import json
from pathlib import Path

OUT = Path(__file__).parent
HELPER = OUT.parent / "activation-build-web-source"
SOURCE = OUT / "source"
DEPENDENCY = OUT / "dependency-source"
EXPECTED = "18288959e31740cddbf40f19646223c9272f4b41c54b88d2bf36e89ed55dd1ad"
raw = (HELPER / "FINAL_PACKAGE.json").read_bytes()
assert hashlib.sha256(raw).hexdigest() == EXPECTED
packet = json.loads(raw)
assert hashlib.sha256((HELPER / packet["patch"]).read_bytes()).hexdigest() == packet["patch_sha256"]
rows = []
for row in packet["paths"]:
    relative = row["path"]
    data = (HELPER / "candidate" / relative).read_bytes()
    assert hashlib.sha256(data).hexdigest() == row["target_sha256"], relative
    destination = DEPENDENCY / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)
    rows.append({"path": relative, "sha256": row["target_sha256"]})

joins = {
    "scripts/deploy/build_image_context.py": [
        ('    "sbox_health.py",\n', '    "sbox_health.py",\n    "sbox_release.py",\n')
    ],
    "deploy/router/Dockerfile": [
        ("safebox_state.py safebox_web.py /usr/local/lib/trader-vps/", "safebox_state.py safebox_web.py sbox_release.py /usr/local/lib/trader-vps/")
    ],
    "deploy/router/.dockerignore": [
        ("!safebox_web.py\n", "!safebox_web.py\n!sbox_release.py\n")
    ],
    "scripts/container_checks.py": [
        ('    "deploy/router/safebox_web.py",\n', '    "deploy/router/safebox_web.py",\n    "deploy/router/sbox_release.py",\n'),
        ('    "/usr/local/lib/trader-vps/safebox_web.py": "deploy/router/safebox_web.py",\n', '    "/usr/local/lib/trader-vps/safebox_web.py": "deploy/router/safebox_web.py",\n    "/usr/local/lib/trader-vps/sbox_release.py": "deploy/router/sbox_release.py",\n'),
    ],
}
join_rows = []
for relative, replacements in joins.items():
    before = (DEPENDENCY / relative).read_bytes()
    text = before.decode()
    for old, new in replacements:
        assert text.count(old) == 1, (relative, old)
        text = text.replace(old, new)
    after = text.encode()
    destination = SOURCE / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(after)
    join_rows.append({"path": relative, "frozen_dependency_sha256": hashlib.sha256(before).hexdigest(), "joined_sha256": hashlib.sha256(after).hexdigest()})

for relative in ("tests/unit/deploy/test_entrypoint_static.py", "tests/unit/deploy/test_image_context.py"):
    before = (DEPENDENCY / relative).read_bytes()
    text = before.decode()
    old = '        "safebox_web.py",\n'
    expected = 2 if relative.endswith("test_entrypoint_static.py") else 1
    assert text.count(old) == expected
    text = text.replace(old, old + '        "sbox_release.py",\n')
    if relative.endswith("test_image_context.py"):
        assert text.count("assert len(router) == 27") == 1
        text = text.replace("assert len(router) == 27", "assert len(router) == 28")
    destination = SOURCE / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(text.encode())
    join_rows.append({"path": relative, "frozen_dependency_sha256": hashlib.sha256(before).hexdigest(), "joined_sha256": hashlib.sha256(text.encode()).hexdigest()})

# Existing actual build readers consume exact digests. Update only those DATA pins.
pin_paths = ("scripts/deploy/build_si9b_no_healthcheck.py", "tests/unit/deploy/test_si9b_no_healthcheck.py")
for relative in pin_paths:
    before = (DEPENDENCY / relative).read_bytes()
    text = before.decode()
    for row in join_rows:
        if row["path"] in {"scripts/container_checks.py", "scripts/deploy/build_image_context.py"}:
            assert row["frozen_dependency_sha256"] in text
            text = text.replace(row["frozen_dependency_sha256"], row["joined_sha256"])
    destination = SOURCE / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(text.encode())

(OUT / "dependency-proof.json").write_text(json.dumps({"frozen_packet_sha256": EXPECTED, "patch_sha256": packet["patch_sha256"], "gate_adapter_sha256": packet["gate_adapter_sha256"], "paths": rows, "integration_delta": join_rows, "status": "STATIC_BYTES_ONLY_NO_RUNTIME"}, indent=2) + "\n", encoding="utf-8")
