import re
import subprocess

out = subprocess.run(
    [r"C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-m", "mypy", "--strict", "tests"],
    capture_output=True,
    text=True,
    cwd=r"C:/Users/NSDAA/CRYPTO",
).stdout
todo = {}
for line in out.splitlines():
    m = re.match(r"(\S+?):(\d+): error: Unused \"type: ignore\" comment", line)
    if m:
        todo.setdefault(m.group(1).replace("\\", "/"), []).append(int(m.group(2)))
for path, rows in todo.items():
    full = r"C:/Users/NSDAA/CRYPTO/" + path
    lines = open(full, encoding="utf-8", newline="").read().split("\n")
    for row in rows:
        lines[row - 1] = re.sub(r"\s*# type: ignore\[[^\]]*\]", "", lines[row - 1])
    open(full, "w", encoding="utf-8", newline="").write("\n".join(lines))
    print(path, rows)
