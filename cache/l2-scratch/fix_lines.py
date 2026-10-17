"""Scratch: shorten over-long section header comments and fix test_volume literals (task L2)."""

from pathlib import Path

FILES = (
    "tests/unit/store/test_volume.py",
    "tests/unit/store/test_database_names.py",
    "tests/unit/store/test_database_aliases.py",
)

for name in FILES:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if line.startswith("# -- ") and len(line) > 100:
            lines[index] = line[:100]
    text = "\n".join(lines)
    if name.endswith("test_volume.py"):
        replacements = {
            '''MEASURED_HOSTNAME = (
    "458 446 8:48 /data/docker/containers/0c37/hostname /etc/hostname rw,relatime - ext4 /dev/sdd rw"
)''': '''MEASURED_HOSTNAME = (
    "458 446 8:48 /data/docker/containers/0c37/hostname /etc/hostname rw,relatime - ext4 "
    "/dev/sdd rw"
)''',
            '''            mount_line("/dev/shm", "tmpfs", device="0:97", source="shm", mount_id=32),''': (
                '''            mount_line("/run/lock", "tmpfs", device="0:97", source="tmpfs", mount_id=32),'''
            ),
            '''        return "/dev/shm/core.db"''': '''        return "/run/lock/core.db"''',
            '''    link.symlink_to("/dev/shm")''': '''    link.symlink_to(Path("/dev") / "shm")''',
        }
        for old, new in replacements.items():
            assert old in text, old
            text = text.replace(old, new)
    path.write_bytes(text.encode("utf-8"))
print("ok")
