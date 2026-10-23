# P17-09 RouterOS /tool/e-mail tls=yes means STARTTLS required

- Plan line(s): .cache/p17-design/PLAN.md :1570 (tls part)
- Plan text: :1570 "/tool/e-mail/send with tls=yes (STARTTLS required)"
- Question: In RouterOS 7.24, what do tls=yes and tls=starttls do?
- Answer: tls=yes sends STARTTLS and drops the session if the server offers no TLS; tls=starttls sends STARTTLS but continues without TLS if refused; tls=no sends no STARTTLS. The manual's Gmail example uses smtp.gmail.com, port 587, tls=yes. The 7.24 CLI reference names the server argument "server" (the manual table says "address").
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/system-information-and-utilities/e-mail/
    Quote: "yes - sends STARTTLS and drops the session if TLS is not available on the server"
  - https://manual.mikrotik.com/docs/7.24/cli-reference/tool/e-mail/
    Quote: "tls enum (no | yes | starttls)"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: None; alert.rsc's tls=yes on port 587 is right. Use the argument name that RS0's /console/inspect shows (server).
