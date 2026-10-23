# D04 RouterOS 7.24.5: container dns= semantics

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 271, 1486
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **VERIFIED**

## Question

What does `dns=` on /container do on 7.24, and in which format?

## Answer

It is a comma list of DNS server IP addresses that replaces the default; the read-only `default-dns` is inherited from the router's /ip/dns. If neither /ip/dns nor `dns=` gives a server, the container does not start. How the image's /etc/resolv.conf is written is not documented.

## Sources (accessed 2026-10-23)

- https://manual.mikrotik.com/docs/7.24/cli-reference/container/
  - quote: "dns multi { dns-server-ip: address (flags=46) } default-dns multi { dns-server-ip: address (flags=46) }"
- https://manual.mikrotik.com/docs/7.24/containers/
  - quote: "If no DNS is configured here and the container's dns parameter is not specified, the container will not start!"

## Plan impact

None. BR5 `dns=1.1.1.1,8.8.8.8` (line 271) is the documented form; the trader-brain healthcheck may assert name resolution.
