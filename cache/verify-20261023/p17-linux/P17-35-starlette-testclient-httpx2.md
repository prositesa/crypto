# P17-35 Starlette TestClient with httpx2 instead of httpx

- Plan line(s): .cache/p17-design/PLAN.md :1891
- Plan text: :1891 "Starlette TestClient with httpx2 instead of httpx"
- Question: Does Starlette's TestClient work with httpx2?
- Answer: Yes. Starlette 1.2.0 (2026-05-28) added httpx2 support to the test client; the current docs say the TestClient is built on httpx2 and plain httpx is deprecated. The project pins starlette 1.7.0 and httpx2 2.13.1 (REPO pyproject.toml).
- Sources (official; accessed 2026-10-23):
  - https://www.starlette.dev/release-notes/
    Quote: "Support httpx2 in the test client #3291."
  - https://www.starlette.dev/testclient/
    Quote: "The TestClient is built on httpx2."
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: None; FN2's check passes on the documented support.
