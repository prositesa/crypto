# LX-07 cp314 manylinux aarch64 wheels for every pinned compiled package

- Plan line(s): .cache/linux-design/PLAN.md :728
- Plan text: :728 "librt, ast-serialize, grimp, hypothesis, rpds-py, websockets and numpy are the doubtful ones."
- Question: Does PyPI publish a CPython 3.14 (or abi3) glibc aarch64 wheel for each pinned version?
- Answer: Yes, and the sha256 of each matches the locks: librt 0.16.0, ast-serialize 0.12.1 (cp39-abi3), grimp 3.17, hypothesis 6.168.5, rpds-py 2026.9.1, websockets 17.2, numpy 2.5.3. REPO check: in all 9 lock files every compiled package with an x86_64 wheel also has an aarch64 wheel.
- Sources (official; accessed 2026-10-23):
  - https://pypi.org/pypi/librt/0.16.0/json
    Quote: "librt-0.16.0-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"
  - https://pypi.org/pypi/websockets/17.2/json
    Quote: "websockets-17.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl"
  - https://pypi.org/pypi/numpy/2.5.3/json
    Quote: "numpy-2.5.3-cp314-cp314-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl"
  - https://pypi.org/pypi/ast-serialize/0.12.1/json
    Quote: "ast_serialize-0.12.1-cp39-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"
  - https://pypi.org/pypi/grimp/3.17/json
    Quote: "grimp-3.17-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"
  - https://pypi.org/pypi/hypothesis/6.168.5/json
    Quote: "hypothesis-6.168.5-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"
  - https://pypi.org/pypi/rpds-py/2026.9.1/json
    Quote: "rpds_py-2026.9.1-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: None; the line is closed for the current pins (a new pin needs the same check, which scripts/lock.py's native aarch64 resolve already does).
