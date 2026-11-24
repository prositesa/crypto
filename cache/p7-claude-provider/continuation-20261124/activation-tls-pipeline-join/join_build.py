"""Explicit CACHE shipping delta over the byte-verified frozen predecessor."""

import hashlib
import json
from pathlib import Path

OUT = Path(__file__).parent
SOURCE = OUT / "source"
DEPENDENCY = OUT / "dependency-source"
rows = []
replacements = {
    "scripts/deploy/build_image_context.py": [('    "safebox_state.py",\n', '    "safebox_state.py",\n    "safebox_tls.py",\n'), ('    "sbox_release.py",\n', '    "sbox_release.py",\n    "sbox_tls_control.py",\n')],
    "deploy/router/Dockerfile": [("safebox_state.py safebox_web.py sbox_release.py /usr/local/lib/trader-vps/", "safebox_state.py safebox_tls.py safebox_web.py sbox_release.py sbox_tls_control.py /usr/local/lib/trader-vps/")],
    "deploy/router/.dockerignore": [("!safebox_state.py\n", "!safebox_state.py\n!safebox_tls.py\n"), ("!sbox_release.py\n", "!sbox_release.py\n!sbox_tls_control.py\n")],
    "scripts/container_checks.py": [('    "deploy/router/safebox_state.py",\n', '    "deploy/router/safebox_state.py",\n    "deploy/router/safebox_tls.py",\n'), ('    "deploy/router/sbox_release.py",\n', '    "deploy/router/sbox_release.py",\n    "deploy/router/sbox_tls_control.py",\n'), ('    "/usr/local/lib/trader-vps/safebox_state.py": "deploy/router/safebox_state.py",\n', '    "/usr/local/lib/trader-vps/safebox_state.py": "deploy/router/safebox_state.py",\n    "/usr/local/lib/trader-vps/safebox_tls.py": "deploy/router/safebox_tls.py",\n'), ('    "/usr/local/lib/trader-vps/sbox_release.py": "deploy/router/sbox_release.py",\n', '    "/usr/local/lib/trader-vps/sbox_release.py": "deploy/router/sbox_release.py",\n    "/usr/local/lib/trader-vps/sbox_tls_control.py": "deploy/router/sbox_tls_control.py",\n')],
}
for name, changes in replacements.items():
    before = (DEPENDENCY / name).read_bytes()
    text = before.decode()
    for old, new in changes:
        assert text.count(old) == 1, (name, old)
        text = text.replace(old, new)
    path = SOURCE / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())
    rows.append({"path": name, "old_sha256": hashlib.sha256(before).hexdigest(), "sha256": hashlib.sha256(text.encode()).hexdigest()})
for name in ("tests/unit/deploy/test_entrypoint_static.py", "tests/unit/deploy/test_image_context.py"):
    text = (DEPENDENCY / name).read_text()
    for module in ("safebox_tls.py", "sbox_tls_control.py"):
        anchor = "safebox_state.py" if module == "safebox_tls.py" else "sbox_release.py"
        text = text.replace('        "' + anchor + '",\n', '        "' + anchor + '",\n        "' + module + '",\n')
    if name.endswith("test_image_context.py"):
        assert text.count("assert len(router) == 28") == 1
        text = text.replace("assert len(router) == 28", "assert len(router) == 30")
    path = SOURCE / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
for name in ("scripts/deploy/build_si9b_no_healthcheck.py", "tests/unit/deploy/test_si9b_no_healthcheck.py"):
    text = (DEPENDENCY / name).read_text()
    for row in rows:
        if row["path"] in {"scripts/container_checks.py", "scripts/deploy/build_image_context.py"}:
            assert row["old_sha256"] in text
            text = text.replace(row["old_sha256"], row["sha256"])
    path = SOURCE / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
(OUT / "build-join.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")

name = "tests/unit/deploy/test_sbox_release.py"
text = (DEPENDENCY / name).read_text()
old = '    with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_TIMING_UNQUALIFIED"):\n        owner.prepare(kernel())'
new = '    transaction = owner.prepare(kernel())\n    assert transaction.setup_only\n    assert transaction.metadata is None\n    assert transaction.state == {}\n    with pytest.raises(owner.SboxReleaseError, match="SBOX_ACTIVATION_TIMING_UNQUALIFIED"):\n        owner.Timing.production()'
assert text.count(old) == 1
path = SOURCE / name
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
