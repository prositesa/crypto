# LX-06 The semantics of the container dns= property

- Plan line(s): .cache/linux-design/PLAN.md :707, :733
- Plan text: :707 "The semantics of dns= are UNVERIFIED."
- Question: What does dns= do, and what format does it take?
- Answer: dns is a list of DNS server addresses for the container, used instead of the default, which comes from /ip/dns (read-only default-dns). The manual warns that a container with neither /ip/dns servers nor dns= will not start.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/cli-reference/container/
    Quote: "dns multi { dns-server-ip: address (flags=46)"
  - https://manual.mikrotik.com/docs/7.24/containers/
    Quote: "If no DNS is configured here and the container's dns parameter is not specified, the container will not start!"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: None: R6's dns=1.1.1.1,8.8.8.8 fits. R0 also prints /ip/dns, since an empty /ip/dns with no dns= stops the container from starting.
