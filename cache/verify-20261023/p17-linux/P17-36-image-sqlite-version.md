# P17-36 The SQLite version linked by Python in the image

- Plan line(s): .cache/p17-design/PLAN.md :1894
- Plan text: :1894 "The SQLite version linked by Python in the image (RD-Q-58 grade)"
- Question: Which SQLite does the python:3.14-slim-trixie image link, and how does it grade?
- Answer: The official image builds CPython against Debian's libsqlite3-dev; Debian 13 (trixie) ships sqlite3 3.46.1 (3.46.1-7+deb13u2). SQLite's WAL page puts the WAL-reset bug in 3.7.0 through 3.51.2, fixed in 3.51.3 with backports 3.44.6 and 3.50.7. Debian's trixie changelog shows FTS5 and other security backports but no WAL-reset fix. By src/trader/store/grade.py, 3.46.1 is an affected release: WARN (WAL_RESET_EXPOSURE) when the invariants hold.
- Sources (official; accessed 2026-10-23):
  - https://sources.debian.org/api/src/sqlite3/?suite=trixie
    Quote: ""version":"3.46.1-7+deb13u2""
  - https://sqlite.org/wal.html
    Quote: "It is fixed in version 3.51.3 (2026-03-13) and later."
  - https://sources.debian.org/data/main/s/sqlite3/3.46.1-7%2Bdeb13u2/debian/changelog
    Quote: "Backport upstream security fix for CVE-2026-11822"
- Date: 2026-10-23
- Verdict: VERIFIED (FN23 still records the runtime value of the pinned digest)
- What it changes in the plan: Expect "SQLite 3.46.1: WARN (WAL_RESET_EXPOSURE)" in the image; RD-Q-58 must be decided before V19, as the plan says.
