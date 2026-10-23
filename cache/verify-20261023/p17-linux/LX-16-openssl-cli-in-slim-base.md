# LX-16 Whether the openssl CLI is in the slim base

- Plan line(s): .cache/linux-design/PLAN.md :736
- Plan text: :736 "Whether the openssl CLI is in the slim base."
- Question: Does python:3.14-slim-trixie contain /usr/bin/openssl?
- Answer: Yes. The official image installs ca-certificates as a runtime dependency, and Debian 13's ca-certificates (20250419) depends on the openssl package, which provides the CLI.
- Sources (official; accessed 2026-10-23):
  - https://sources.debian.org/data/main/c/ca-certificates/20250419/debian/control
    Quote: "Depends: openssl (>= 1.1.1), ${misc:Depends}"
  - https://raw.githubusercontent.com/docker-library/python/master/3.14/slim-trixie/Dockerfile
    Quote: "# runtime dependencies ... ca-certificates"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: None; a step that needs openssl may use it (removing it would also remove ca-certificates' dependency).
