import hashlib
import json
import os
import stat
from pathlib import Path

REPO = Path("C:/Users/NSDAA/CRYPTO")
ASSETS = (('tar', '.cache/router/si9b-upload-c4cfe124/trader-vps-si9b-arm64.tar', 168741376, '9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c'), ('rsc', '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind/stage1-actual-u0-prepared-9d92eeda/01-setup.rsc', 15257, 'c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb'))
KIT = ('.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind/stage1-actual-u0-prepared-9d92eeda/KIT-STAGE1.json', 'f4b8ae916c4d503ae03174aba8c679def5112b445cce655159afd69b794fad2f')


def fixed_path(relative):
    path = REPO
    for part in relative.split("/"):
        if part in ("", ".", ".."):
            raise ValueError("LOCAL_FIXED_ASSET_PATH_REQUIRED")
        path = path / part
        if path.is_symlink() or path.is_junction():
            raise ValueError("LOCAL_ORIGINAL_ASSET_PATH_REQUIRED")
    return Path("\\\\?\\" + str(path)) if os.name == "nt" else path


def digest(path, expected_size):
    value = path.stat()
    if not stat.S_ISREG(value.st_mode) or value.st_size != expected_size:
        raise ValueError("LOCAL_ASSET_METADATA_REQUIRED")
    original = (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns)
    hashed = hashlib.sha256()
    count, remaining = 0, expected_size + 1
    with path.open("rb") as stream:
        while remaining:
            chunk = stream.read(min(1024 * 1024, remaining))
            if not chunk:
                break
            hashed.update(chunk)
            count += len(chunk)
            remaining -= len(chunk)
    if count != expected_size:
        raise ValueError("LOCAL_ASSET_SIZE_CHANGED")
    current = path.stat()
    if original != (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns, current.st_ctime_ns):
        raise ValueError("LOCAL_ASSET_CHANGED")
    return hashed.hexdigest()


def main():
    try:
        for _kind, relative, size, expected in ASSETS:
            if digest(fixed_path(relative), size) != expected:
                raise ValueError("LOCAL_ASSET_HASH_REQUIRED")
        with fixed_path(KIT[0]).open("rb") as stream:
            raw = stream.read(7510)
        if len(raw) != 7509 or hashlib.sha256(raw).hexdigest() != KIT[1]:
            raise ValueError("LOCAL_STAGE1_KIT_HASH_REQUIRED")
        document = json.loads(raw)
        if document["stage"] != "STAGE1" or document["transported_rsc"] != ["01-setup.rsc"]:
            raise ValueError("LOCAL_STAGE1_ONLY01_REQUIRED")
    except BaseException as failure:
        print("SI9B_LOCAL_ASSET_CHECK_HOLD", type(failure).__name__)
        return 1
    print("SI9B_LOCAL_ASSET_IDENTITIES_ONLY_OK")
    return 0


raise SystemExit(main())
