"""Adapt only the existing96675 failed-namespace protocol to actual e996 facts."""

import ast
import hashlib
import json
from pathlib import Path

D = Path(__file__).resolve().parent
R = D.parents[1]
old_path = R / ".cache/p5-h3-parent-refusal-a390-20261126/admin_source_only_mode_contract_r2.py"
old_bytes = old_path.read_bytes()
assert hashlib.sha256(old_bytes).hexdigest() == "96675fd2ef4e68ba1434f2b628e337b1e62db384070b23976a36c4db1e7eca3a"
text = old_bytes.decode()
changes = {
    "DIAG-P5-H3-GATE-A39083-NATIVE--role-5ecc9859ac6c2ed00caed8ef2b109640": "DIAG-P5-H3-KEYED-E99601-NATIVE--role-39bad6e1fc1e28d9959fb2e39eddbcd3",
    "DIAG-P5-H3-GATE-A39083-NATIVE": "DIAG-P5-H3-KEYED-E99601-NATIVE",
    "27792726": "27792857", "18407": "19408", "41374840": "42383809",
    "cb77df3775e5e1976392aaa4955d131ec641c69caf9b527fd21f44c7cd91cfbc": "c7126ef3d5d40962def56ecfcf305e58198ec70aac475458c335d8e16bd970e0",
    "08610f46ade4c87143d711b10d940683a729459512b4972eb052e8f58624bbe5": "dea21d7f7a6f7738b1a999a3c90dbeb08ab799005d780251795560817c1bf265",
    "cf968018abfd1d17bf36303246b9b55ecb362577f33778d2faaae52b9353f744": "fca3465e7e5316b2ae2f23fbedcb7e859487d87c3218e8980c776636f066a3bb",
    "admin-source-only-mode-contract-r2": "source-census-r1",
    "A390": "E996", "a390": "e996",
}
for old, new in changes.items():
    assert old in text, old
    text = text.replace(old, new)
text = text.replace("frozenset({1000, 1001, 1010})", "frozenset({1000, 1001, 1010, 1012})")
old = '''        "role-payload.json",
        "snapshot.tar.gz",
        "source",
        "staging.json",
        "uncertainty.json",
'''
new = '''        "role-payload.json",
        "snapshot.tar.gz",
        "source",
        "staging.json",
        "uncertainty.json",
        "tmp",
        "prefixes.json",
        "retirement.json",
        "trade-portal-data-before.json",
        *("prefix-" + str(index) + ".json" for index in range(8)),
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
text = text.replace('expected_files = top - {"source", "payload"}', 'expected_files = top - {"source", "payload", "tmp"}', 1)
text = text.replace('expected_directories = {"source", "payload"}', 'expected_directories = {"source", "payload", "tmp"}', 1)
text = text.replace('name.startswith(("source/", "payload/"))', 'name.startswith(("source/", "payload/", "tmp/"))', 1)
old = '''    if view == "full":
        require(set(entries) == expected_files | expected_directories, "FULL_BOUND_TREE")
'''
new = '''    if view == "full":
        # Only this failed run's actual Root-owned tmp tree is outside courier hashes.
        for name, row in entries.items():
            if name.startswith("tmp/"):
                (expected_directories if stat.S_ISDIR(row["stat"][2]) else expected_files).add(name)
        require(set(entries) == expected_files | expected_directories, "FULL_BOUND_TREE")
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
text = text.replace('                    "role-payload.json",\n', '                    "role-payload.json",\n                    "trade-portal-data-before.json",\n', 1)

insert = '''def source_only_preconditions():
    # Fresh canonical parents and all EIGHT global Role prefixes must be absent.
    for name in ("/usr/local/lib/trader-vps", "/opt/wheels", "/opt/bootstrap", "/opt/sbox-bootstrap", "/run/sbox-local", "/run/trader-image-control", "/run/trader-sbox-channel", "/run/trader-sbox"):
        active()
        fd = _role_parent(Path(name).parent)
        try:
            try:
                os.stat(Path(name).name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                require(False, "ROLE_PREFIX_STILL_PRESENT")
        finally:
            os.close(fd)
    # Original DATA reader is embedded, so Source deletion cannot delete its code.
    names = set(os.listdir(scope.directory))
    if "trade-portal-data-before.json" in names:
        original_data.prove_restored(scope.directory)
    else:
        require(view == "remaining", "ORIGINAL_DATA_RECORD_REQUIRED")
    info = os.fstat(data)
    require((info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid) == (66304, 27661461, stat.S_IFDIR | 0o750, 1000, 1000), "DATA_RESTORED_IDENTITY")
    require(not os.listxattr(data), "DATA_XATTR_CHANGED")


'''
text = text.replace("def capture():\n", insert + "def capture():\n", 1)
text = text.replace("    owner_dead()\n    require(\n", "    owner_dead()\n    source_only_preconditions()\n    require(\n", 1)
text = text.replace('        "pack_sha256": PACK,\n        "kernel_flock":', '        "pack_sha256": PACK,\n        "data_identity": [66304, 27661461, stat.S_IFDIR | 0o750, 1000, 1000],\n        "all_role_prefixes_absent": True,\n        "kernel_flock":', 1)
text = text.replace('        "pack_sha256",\n        "program_sha256",', '        "pack_sha256",\n        "data_identity",\n        "all_role_prefixes_absent",\n        "program_sha256",', 1)
text = text.replace('for name in ["_role_file_bytes", "_role_close", "_role_active", "_role_uid_preabsence"]:', 'for name in ["_role_file_bytes", "_role_close", "_role_active", "_role_uid_preabsence", "_role_parent"]:', 1)
old = '''    modes = {}
    for node in ast.walk(ast.parse(gate._ROOT_ROLE_START)):  #PLACEHOLDER
'''
# Insert the original read-only DATA API as its own exact namespace; no DataWindow or repair API.
needle = "    modes = {}\n    for node in ast.walk(ast.parse(gate._ROOT_ROLE_START))"
assert needle in text
data_setup = '''    data_path = FROZEN / "scripts/linux_trade_portal_data.py"
    data_raw = data_path.read_text(encoding="utf-8")
    if hashlib.sha256(data_raw.encode()).hexdigest() != "bff2f9abf117887947d2156df6bf65debf0f7faa836a04b05de3623b407cf548":
        raise ValueError("ORIGINAL_DATA_READER_CHANGED")
    selected = [segment(data_raw, name) for name in ("require", "canonical", "_pairs", "_constant", "_record", "prove_restored")]
    data_source = "import os,stat,json\\nfrom pathlib import Path\\nBEFORE_NAME='trade-portal-data-before.json'\\nBEFORE_MODE=0o444\\nMAX_METADATA=128*1024\\n" + "\\n\\n".join(selected)
    helpers.append("import types\\noriginal_data=types.ModuleType('_e996_original_data_read')\\nexec(compile(" + repr(data_source) + ",'<original-data-read>','exec'),original_data.__dict__)")
    modes = {}
    for node in ast.walk(ast.parse(gate._ROOT_ROLE_START))'''
text = text.replace(needle, data_setup, 1)
ast.parse(text)
p = D / "source_admin.py"
assert not p.exists()
p.write_text(text, encoding="utf-8", newline="\n")
(D / "source-adaptation-inputs.json").write_text(json.dumps({"old_protocol_sha256": hashlib.sha256(old_bytes).hexdigest(), "new_host_unformatted_sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "archive_binding_sha256": hashlib.sha256((D / "archived-binding.json").read_bytes()).hexdigest(), "archive_role_payload_sha256": hashlib.sha256((D / "archived-role-payload.json").read_bytes()).hexdigest(), "actual_prefix_disposal": "Root prefix-census-r1 census42bb0f6c anddelete0; not borrowed, Source must independently recheck all8ABSENT", "runtime_by_author": False}, indent=2) + "\n")
print(json.dumps({"path": str(p), "AST": True, "runtime": False}))
