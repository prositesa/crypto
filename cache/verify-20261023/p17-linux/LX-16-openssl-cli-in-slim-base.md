# LX-16 Whether the openssl CLI is in the slim base

- Plan line(s): .cache/linux-design/PLAN.md :736
- Plan text: :736 "Whether the openssl CLI is in the slim base."
- Question: Does python:3.14-slim-trixie contain /usr/bin/openssl?
- Answer: Yes. The official image installs ca-certificates as a runtime dependency, and Debian 13's ca-certificates (20250419) depends on the openssl package, which provides the CLI.
- Sources (official; accessed 2026-10-23):
  - https://sources.debian.org/data/main/c/ca-certificates/20250419/debian/control
    Quote: "Depends: openssl (>= 1.1.1), ${misc:Depends}"
  - https://raw.githubusercontent.com/docker-library/python/master/3.14/slim-trixie/Dockerfile
    Quote (line 16, in the apt-get install list of the RUN block under the runtime-dependencies comment of line 12; the list is ca-certificates, netbase, tzdata): "ca-certificates \"
  - https://raw.githubusercontent.com/docker-library/python/7cc547b3ff/3.14/slim-trixie/Dockerfile (the 3.14.8 revision, commit of 2026-10-01; the project pins 3.14.8)
    Same runtime list at lines 12-20; Quote (line 16): "ca-certificates \"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: None; a step that needs openssl may use it (removing it would also remove ca-certificates' dependency).
- Review 2026-10-23 (reviewer finding REAL, quote only): the earlier quote joined line 12 and line 16 of the Dockerfile with an ellipsis, so it was not one verbatim passage; it is replaced by the contiguous line 16. Debian trixie still carries ca-certificates 20250419 (https://sources.debian.org/api/src/ca-certificates/?suite=trixie, accessed 2026-10-23). Verdict and plan impact unchanged.
