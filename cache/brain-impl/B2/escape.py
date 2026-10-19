import sys
from pathlib import Path

BACKSLASH = chr(92)
KEEP = {chr(9), chr(10), chr(0xA7)}
for name in sys.argv[1:]:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    out = []
    for char in text:
        if char in KEEP or 0x20 <= ord(char) <= 0x7E:
            out.append(char)
        else:
            out.append(BACKSLASH + "u" + format(ord(char), "04x"))
    new = "".join(out)
    if new != text:
        path.write_text(new, encoding="utf-8", newline=chr(10))
        print("escaped", name)
