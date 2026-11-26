from pathlib import Path
import hashlib

OUT=Path(__file__).resolve().parent
OLD=OUT.parent
expected={'canonical_parent_repair.py':'1abf19278d9986576caa7e5a5328ca872c718f006b5ec44be9d4a8810980a9b7','native_parent_repair.py':'43b658fd6d19c582496e47a28f7cbfc48272844830b717a710b68e500139c010'}
for name,digest in expected.items():
    raw=(OLD/name).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==digest,name
    before=OUT/'before'/name
    before.parent.mkdir(parents=True,exist_ok=True)
    assert not before.exists()
    before.write_bytes(raw)
    assert not (OUT/name).exists()
    (OUT/name).write_bytes(raw)
(OUT/'image-parent-modes.json').write_bytes((OLD/'image-parent-modes.json').read_bytes())

p=OUT/'native_parent_repair.py'
s=p.read_text(encoding='utf-8')
s=s.replace('IMAGE_MODE = 0o755','''IMAGE_MODE = 0o755
EXPECTED_BAD_PARENTS = {
    "/usr": {"dev": 21, "ino": 1705640, "from_mode": "0777", "to_mode": "0755"},
    "/usr/local": {"dev": 21, "ino": 1705641, "from_mode": "0777", "to_mode": "0755"},
}''',1)
s=s.replace('''        for path in PARENTS[1:]:''','''        for path in PARENTS:''',1)
s=s.replace('''            allowed = {IMAGE_MODE, BAD_MODE} if path == "/usr" else {IMAGE_MODE}''','''            allowed = {IMAGE_MODE, BAD_MODE} if path in EXPECTED_BAD_PARENTS else {IMAGE_MODE}''',1)
old='''        needed(
            (os.fstat(usr).st_dev, os.fstat(usr).st_ino) == (21, 1705640), "MEASURED_USR_REPLACED"
        )'''
new='''        for path, expected in EXPECTED_BAD_PARENTS.items():
            info = os.fstat(entries[path][0])
            needed((info.st_dev, info.st_ino) == (expected["dev"], expected["ino"]), "MEASURED_PARENT_REPLACED:" + path)
        observed_bad = {
            path: expected for path, expected in EXPECTED_BAD_PARENTS.items()
            if stat.S_IMODE(entries[path][3]["st_mode"]) == BAD_MODE
        }'''
assert old in s;s=s.replace(old,new,1)
s=s.replace('''            "parents": {path: entries[path][3] for path in PARENTS},''','''            "parents": {path: entries[path][3] for path in PARENTS},
            "approved_measured_bad_set": EXPECTED_BAD_PARENTS,
            "expected_bad_set": observed_bad,''',1)
s=s.replace('''            needed(stat.S_IMODE(os.fstat(usr).st_mode) == BAD_MODE, "ONLY_MEASURED_BAD_USR")''','''            needed(bool(observed_bad), "NO_CURRENT_MEASURED_BAD_PARENT")
            for path in observed_bad:
                needed(stat.S_IMODE(os.fstat(entries[path][0]).st_mode) == BAD_MODE, "ONLY_MEASURED_BAD_PARENT:" + path)''',1)
start=s.index('            before = entries["/usr"][3]')
end=s.index('            witness(timer)',start)
old=s[start:end]
new='''            for path, expected in observed_bad.items():
                _role_active(timer)
                recheck()
                fd, parent_fd, basename, before = entries[path]
                info = os.fstat(fd)
                needed((info.st_dev, info.st_ino, info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (expected["dev"], expected["ino"], 0, 0, BAD_MODE), "FRESH_MEASURED_BAD_PARENT:" + path)
                before_atime = info.st_atime_ns
                os.fchmod(fd, IMAGE_MODE)
                result["effects"].append(
                    {
                        "path": path,
                        "dev": expected["dev"],
                        "ino": expected["ino"],
                        "from_mode": "0777",
                        "to_mode": "0755",
                        "fchmod_completed": True,
                        "fsync_completed": False,
                    }
                )
                print("CANONICAL-PARENT-EFFECT " + canonical(result["effects"][-1]).decode("ascii"), flush=True)
                _role_active(timer)
                os.fsync(fd)
                result["effects"][-1]["fsync_completed"] = True
                after = metadata(os.fstat(fd))
                needed(stat.S_IMODE(after["st_mode"]) == IMAGE_MODE, "RESTORED_MODE:" + path)
                needed(all(after[key] == value for key, value in before.items() if key not in {"st_mode", "st_ctime_ns"}), "NONMODE_ATTRIBUTE_CHANGED:" + path)
                needed(os.fstat(fd).st_atime_ns == before_atime, "PARENT_ATIME_CHANGED:" + path)
                entries[path] = (fd, parent_fd, basename, after)
                recheck()
'''
s=s[:start]+new+s[end:]
p.write_text(s,encoding='utf-8',newline='\n')

p=OUT/'canonical_parent_repair.py';s=p.read_text(encoding='utf-8')
s=s.replace('HEX_SIZE = 64','''EXPECTED_BAD_PARENTS = {
    "/usr": {"dev": 21, "ino": 1705640, "from_mode": "0777", "to_mode": "0755"},
    "/usr/local": {"dev": 21, "ino": 1705641, "from_mode": "0777", "to_mode": "0755"},
}
HEX_SIZE = 64''',1)
s=s.replace('''        or state.get("image_proof_sha256") != IMAGE_PROOF_SHA256''','''        or state.get("image_proof_sha256") != IMAGE_PROOF_SHA256
        or state.get("approved_measured_bad_set") != EXPECTED_BAD_PARENTS''',1)
at=s.index('    digest = hashlib.sha256(canonical(state)).hexdigest()',s.index('def observation('))
s=s[:at]+'''    parents = state.get("parents")
    if type(parents) is not dict:
        raise ValueError("ACTUAL_PARENT_MAP_REQUIRED")
    observed_bad = {
        name: expected for name, expected in EXPECTED_BAD_PARENTS.items()
        if name in parents and parents[name].get("st_mode") == 0o40777
    }
    if state.get("expected_bad_set") != observed_bad:
        raise ValueError("EXACT_OBSERVED_BAD_SUBSET_REQUIRED")
'''+s[at:]
s=s.replace('''        "action": "fchmod-only-measured-/usr-0777-to-image-0755",''','''        "action": "fchmod-only-TWO-measured-parents-/usr-and-/usr/local-0777-to-image-0755",
        "approved_measured_bad_set": EXPECTED_BAD_PARENTS,
        "expected_bad_set": value["parent_state"]["expected_bad_set"],''',1)
p.write_text(s,encoding='utf-8',newline='\n')
print('Contextual R2 written only in new leaf; original1abf/43b untouched.')
