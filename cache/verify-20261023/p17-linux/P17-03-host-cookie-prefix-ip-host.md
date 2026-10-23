# P17-03 The __Host- cookie prefix on an IP host (iOS Safari)

- Plan line(s): .cache/p17-design/PLAN.md :886, :1882
- Plan text: :886 "If iOS refuses the prefix on an IP host, the fallback is the same attributes without the prefix (UNVERIFIED)"
- Question: Does a __Host- cookie work when the portal is reached by IP address, and does iOS Safari accept it?
- Answer: The cookie standard sets no host-name condition for __Host-: the cookie needs Secure, Path=/, no Domain attribute and a secure origin; an IP origin is not excluded (the only IP rule in the text is that IPs never domain-match, which a host-only cookie does not need). RFC 6265bis is still draft-22 (2025-12-01, RFC Editor queue). WebKit's behaviour on an IP origin with a private-CA certificate is not documented.
- Sources (official; accessed 2026-10-23):
  - https://datatracker.ietf.org/doc/draft-ietf-httpbis-rfc6265bis/
    Quote: "a Secure attribute, a Path attribute with a value of /, and no Domain attribute"
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs his iPhone pairing test at FN35)
- What it changes in the plan: None. The standard supports keeping the prefix as the first choice; the fallback stays.
