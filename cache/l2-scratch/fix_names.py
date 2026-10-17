from pathlib import Path

p = Path("tests/unit/store/test_database_names.py")
t = p.read_text(encoding="ascii")
seen = "\N{ARABIC LETTER SEEN}\N{ARABIC LETTER WAW}\N{ARABIC LETTER QAF}"
assert seen in t
t = t.replace(
    "# -- file name rules (settings and resolver share ``database_name_problem``) ----------------\n",
    "# The Arabic word for market: three letters, two bytes each in UTF-8.\n"
    f'ARABIC_WORD = "{seen}"\n\n'
    "# -- file name rules (settings and resolver share ``database_name_problem``) ----------------\n",
)
t = t.replace(f'database_name_problem("{seen}.db")', 'database_name_problem(f"{ARABIC_WORD}.db")')
t = t.replace(
    f'database_path_problem(Path("/data/{seen}/core.db"))',
    'database_path_problem(Path(f"/data/{ARABIC_WORD}/core.db"))',
)
t = t.replace(f'name = "{seen}.db"', 'name = f"{ARABIC_WORD}.db"')
assert seen not in t.split("ARABIC_WORD = ", 1)[1].split("\n", 1)[1]
for title in ("NAME_MAX: exact boundary in bytes", "PATH_MAX: exact boundary in bytes", "the directory part"):
    lines = t.split("\n")
    for i, line in enumerate(lines):
        if line.startswith(f"# -- {title} "):
            head = f"# -- {title} "
            lines[i] = head + "-" * (100 - len(head))
    t = "\n".join(lines)
p.write_bytes(t.encode("ascii"))

p = Path("tests/unit/store/test_database_aliases.py")
t = p.read_text(encoding="ascii")
old = 'NOT_PLAIN_NAMES = ["..", "core\x00.db", "core\x01.db", "core\x1b.db", "core\N{RIGHT-TO-LEFT OVERRIDE}.db", "a" * 244]'
assert old in t
t = t.replace(old, 'NOT_PLAIN_NAMES = [\n    "..",\n    "core\x00.db",\n    "core\x01.db",\n    "core\x1b.db",\n    "core\N{RIGHT-TO-LEFT OVERRIDE}.db",\n    "a" * 244,\n]')
lines = t.split("\n")
for i, line in enumerate(lines):
    if line.startswith("# -- ") and len(line) > 100:
        lines[i] = line[:100]
t = "\n".join(lines)
p.write_bytes(t.encode("ascii"))

p = Path("tests/unit/store/test_volume.py")
t = p.read_text(encoding="utf-8")
lines = t.split("\n")
for i, line in enumerate(lines):
    if line.startswith("# -- ") and len(line) > 100:
        lines[i] = line[:100]
t = "\n".join(lines)
t = t.replace('''MEASURED_HOSTNAME = (
    "458 446 8:48 /data/docker/containers/0c37/hostname /etc/hostname rw,relatime - ext4 /dev/sdd rw"
)''', '''MEASURED_HOSTNAME = (
    "458 446 8:48 /data/docker/containers/0c37/hostname /etc/hostname rw,relatime - ext4 "
    "/dev/sdd rw"
)''')
t = t.replace('''            mount_line("/dev/shm", "tmpfs", device="0:97", source="shm", mount_id=32),''',
              '''            mount_line("/run/lock", "tmpfs", device="0:97", source="tmpfs", mount_id=32),''')
t = t.replace('''        return "/dev/shm/core.db"''', '''        return "/run/lock/core.db"''')
t = t.replace('''    link.symlink_to("/dev/shm")''', '''    link.symlink_to(Path("/dev") / "shm")''')
p.write_bytes(t.encode("utf-8"))
print("ok")
