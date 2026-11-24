from pathlib import Path
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/activation-build-web-source/candidate')
def edit(name,before,after,count=1):
    f=p/name;s=f.read_text(encoding='utf-8');assert s.count(before)==count,(name,before,s.count(before));f.write_text(s.replace(before,after),encoding='utf-8',newline='\n')
static='tests/unit/deploy/test_entrypoint_static.py'
edit(static,'        "safebox_state.py",','        "safebox_state.py",\n        "safebox_web.py",',2)
edit(static,'        "sbox-bootstrap/source.json",','        "sbox-bootstrap/source.json",\n        "sbox-bootstrap/release.tar",\n        "sbox-bootstrap/MANIFEST.toml",\n        "sbox-bootstrap/release.json",')
test='tests/unit/deploy/test_image_context.py'
edit(test,'from scripts.deploy.build_sbox_bootstrap import WHEEL_NAME','from scripts.deploy.build_sbox_bootstrap import WHEEL_NAME, release_distribution')
edit(test,'        lines.append(distribution + "==" + version + " --hash=sha256:" + rm.digest(content))','        lines.extend((distribution + "==" + version + " \\", "    --hash=sha256:" + rm.digest(content)))')
helper='''def bootstrap_manifest(source: Mapping[str, bytes]) -> bytes:
    """Synthetic manifest DATA, including its lock rows; never update real source."""
    lines = ["format = 1"]
    names = {
        name for name in source
        if name.startswith("src/trader_safebox/")
        and name != "src/trader_safebox/data/MANIFEST.toml"
    } | {build.SAFEBOX_LOCK}
    for name in sorted(names):
        lines.extend(("", "[[file]]", "path = " + json.dumps(name), 'kind = "FILE"',
                      "sha256 = " + json.dumps(rm.digest(source[name]))))
    for row in rm.parse_lock(source[build.SAFEBOX_LOCK]):
        lines.extend(("", "[[lock]]", "name = " + json.dumps(row.name),
                      "version = " + json.dumps(row.version),
                      "sha256 = " + json.dumps(sorted(row.hashes))))
    return ("\\n".join(lines) + "\\n").encode("ascii")


'''
edit(test,'@pytest.fixture\ndef synthetic(',helper+'@pytest.fixture\ndef synthetic(')
edit(test,'    source[build.SAFEBOX_LOCK] = lock','    source[build.SAFEBOX_LOCK] = lock\n    source["src/trader_safebox/attestd/data/deciders.toml"] = b"# synthetic table DATA\\n"\n    source["src/trader_safebox/data/MANIFEST.toml"] = bootstrap_manifest(source)')
edit(test,'"sbox-bootstrap/source.json",','"sbox-bootstrap/source.json",\n            "sbox-bootstrap/release.tar",\n            "sbox-bootstrap/MANIFEST.toml",\n            "sbox-bootstrap/release.json",',2)
edit(test,'        "safebox_state.py",','        "safebox_state.py",\n        "safebox_web.py",')
edit(test,'test_account_modules_enter_exact_closed25_context_with_original_pins_and_wheels','test_account_modules_enter_closed_context_with_original_pins_and_wheels')
edit(test,'    assert len(router) == 26','    assert len(router) == 27')
edit(test,'    assert len(output) == 35','    assert len(output) == 39')
print('Updated existing direct fixture and explicit count consumers')