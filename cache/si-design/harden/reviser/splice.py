"""Splice rewritten sections into PLAN.md by exact heading lines."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = HERE.parent.parent / "PLAN.md"
BANNER = "=" * 72


def read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


def find_line(lines: list[str], text: str, start: int = 0) -> int:
    hits = [i for i in range(start, len(lines)) if lines[i].rstrip("\n") == text]
    if len(hits) != 1:
        sys.exit(f"marker {text!r}: {len(hits)} hits")
    return hits[0]


def splice(lines: list[str], start_marker: str, end_marker: str | None, new_text: str) -> list[str]:
    s = find_line(lines, start_marker)
    e = find_line(lines, end_marker, s + 1) if end_marker else len(lines)
    if not new_text.endswith("\n"):
        new_text += "\n"
    return lines[:s] + new_text.splitlines(keepends=True) + lines[e:]


def section(header: str, body: str) -> str:
    return f"{header}\n{BANNER}\n\n{body.rstrip()}\n\n{BANNER}\n"


def main() -> None:
    lines = PLAN.read_text(encoding="utf-8").splitlines(keepends=True)
    h7 = "## 7. HARDENING ROUND (independent adversaries, after SI28; with or after the P17 section-7 round; before GO LIVE)"
    h8 = "## 8. RUNTIME AND RESOURCE COST ON THE ROUTER"
    h9 = "## 9. OPEN QUESTIONS FOR THE USER"
    h10 = "## 10. UNVERIFIED ITEMS AND THE STEP THAT SETTLES EACH"
    h11 = "## 11. DESIGN HARDENING LOG (2026-10-16)"
    jobs = [
        ("## 1. ملخص للمستخدم", "## 2. WHAT I CHECKED MYSELF (with evidence)", read("s1.md").rstrip() + "\n\n" + BANNER + "\n"),
        ("### 4.1 Where everything runs (router CCR2116, RouterOS containers, nvme1 only)", "### 4.3 Packages and files", read("s41_42.md")),
        ("### 4.4 The signing gate and the sockets", "### 4.5 The ceiling guard: GR-1 (the authoritative text; P4 AMENDMENT 8 pins the parts the engine mirrors)", read("s44.md")),
        ("### 4.5 The ceiling guard: GR-1 (the authoritative text; P4 AMENDMENT 8 pins the parts the engine mirrors)", "### 4.6 Endpoint allow-list", read("s45.md")),
        ("### 4.6 Endpoint allow-list", "### 4.7 Brain authority, attested", read("s46.md")),
        ("### 4.7 Brain authority, attested", "### 4.9 Change classes, the classifier and the tripwires", read("s47_48.md")),
        ("### 4.9 Change classes, the classifier and the tripwires", "### 4.10 The pipeline, end to end", read("s49.md")),
        ("### 4.10 The pipeline, end to end", "### 4.11 Test selection, sharding and the time on the router", read("s410.md")),
        ("### 4.11 Test selection, sharding and the time on the router", "### 4.12 Shadow (same data, no orders)", read("s411.md")),
        ("### 4.12 Shadow (same data, no orders)", "### 4.14 Prompt-injection defences", read("s412_413.md")),
        ("### 4.16 Priority, rate limits, quota and resources", "### 4.17 Portal pages and e-mails", read("s416.md")),
        ("### 4.17 Portal pages and e-mails", "### 4.19 Interfaces consumed and handed on", read("s417_418.md")),
        ("### PART A. THE SAFE BOX (on the critical path of Phases 4-5)", "### 6.A EXACT TEXT: P4 AMENDMENT 8 (append to .cache/p4-design/PLAN.md, replacing the placeholder at :1624-1625)", read("s6parta.md") + read("s6partb.md")),
        ("### 6.A EXACT TEXT: P4 AMENDMENT 8 (append to .cache/p4-design/PLAN.md, replacing the placeholder at :1624-1625)", "### 6.B EXACT TEXT: P5 AMENDMENT 5 (append to .cache/p5-design/PLAN.md, replacing the placeholder at :2057-2058)", read("s6a.md")),
        ("### 6.B EXACT TEXT: P5 AMENDMENT 5 (append to .cache/p5-design/PLAN.md, replacing the placeholder at :2057-2058)", "### 6.C OTHER HAND-OFFS (short texts for the lead to append to the owning plans)", read("s6b.md")),
        ("### 6.C OTHER HAND-OFFS (short texts for the lead to append to the owning plans)", h7, read("s6c.md").rstrip() + "\n\n" + BANNER + "\n"),
        (h7, h8, section(h7, read("s7.md"))),
        (h8, h9, section(h8, read("s8.md"))),
        (h9, h10, section(h9, read("s9.md"))),
        (h10, None, f"{h10}\n{BANNER}\n\n{read('s10.md').rstrip()}\n\n{BANNER}\n{h11}\n{BANNER}\n\n{read('s11.md').rstrip()}\n"),
    ]
    for start, end, text in jobs:
        lines = splice(lines, start, end, text)
    PLAN.write_text("".join(lines), encoding="utf-8")
    print("ok", len(lines))


if __name__ == "__main__":
    main()
