"""P78-2 r2: expected values of the proposed T2 login cells, read from the L0 detectors.

Also shows that an endswith host check would accept the suffix-attached hosts and that the
fixture e-mail shape matches a userinfo URL. Read-only.
"""

import re

from trader_domain.brain_cli import check_login_url, extract_login
from trader_domain.brain_specs import AGY_SPEC, CLAUDE_SPEC

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
print("e-mail shape on a userinfo URL:", EMAIL.findall("Visit https://claude.ai@evil.example/oauth"))
print("claude hosts:", sorted(CLAUDE_SPEC.login_url_hosts))
print("agy hosts:", sorted(AGY_SPEC.login_url_hosts))
for url in (
    "https://www.claude.ai/x",
    "https://sub.accounts.google.com/x",
    "https://evilclaude.ai/x",
    "https://notaccounts.google.com/x",
    "https://claude.ai./x",
    "https://accounts.google.com.evil.example/x",
    "https://claude.ai.evil.example/x",
    "javascript:alert(1)",
):
    hosts = CLAUDE_SPEC.login_url_hosts if "claude" in url else AGY_SPEC.login_url_hosts
    host = url.split("//")[-1].split("/")[0]
    accepted_by_endswith = any(host.endswith(h) for h in hosts)
    print(f"{url:45} -> {check_login_url(url, hosts)!s:20} endswith-mutant accepts: {accepted_by_endswith}")
osc = "\x1b]8;;https://evil.example/x\x1b\\Open https://claude.ai/oauth\x1b]8;;\x1b\\"
print("OSC-8 hidden link target:", extract_login(osc, CLAUDE_SPEC).refusal)
print("Arabic kalimat al-sirr:", extract_login("أدخل كلمة السر", AGY_SPEC).password_prompt)
print("no-digit 50-char run token_shaped:", extract_login("Code: " + "aB" * 25, AGY_SPEC).token_shaped)
