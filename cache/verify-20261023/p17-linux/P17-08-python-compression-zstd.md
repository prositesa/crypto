# P17-08 compression.zstd in the Python 3.14 base image

- Plan line(s): .cache/p17-design/PLAN.md :1553, :1893
- Plan text: :1553 "lzma-compressed (or compression.zstd if present, UNVERIFIED)"
- Question: Is compression.zstd available in the official python:3.14-slim-trixie image the project pins?
- Answer: Yes for the official image: its Dockerfile installs libzstd-dev among the build dependencies and keeps the runtime libraries the built modules link to. Python's documentation calls compression.zstd an optional module (added in 3.14) that a distributor may leave out. The template read today is for 3.14.9; the project pins 3.14.8 by digest.
- Sources (official; accessed 2026-10-23):
  - https://raw.githubusercontent.com/docker-library/python/master/3.14/slim-trixie/Dockerfile
    Quote: "libzstd-dev \"
  - https://docs.python.org/3.14/library/compression.zstd.html
    Quote: "This is an optional module. If it is missing from your copy of CPython, look for documentation from your distributor"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: FN32 :1553: the zstd branch is the expected one; lzma stays only as the fallback. Add a one-line build check (import compression.zstd) so a base-image change cannot silently switch the .tbk1 compression.
