"""Verifier probe: expected values of the rev 2 T2 cells on the lane head detectors."""

from trader_domain.brain_cli import check_login_url, extract_login, strip_terminal
from trader_domain.brain_specs import SPECS
from trader_domain.brain_ids import ProviderId

claude = SPECS[ProviderId.CLAUDE_CLI]
agy = SPECS[ProviderId.AGY_CLI]
ch = frozenset(claude.login_url_hosts)
ah = frozenset(agy.login_url_hosts)
print("claude hosts", sorted(ch), "agy hosts", sorted(ah))
cells = [
    ("https://claude.ai/oauth", ch),
    ("https://claude.ai.evil.example/oauth", ch),
    ("https://accounts.google.com.evil.example/o", ah),
    ("https://www.claude.ai/oauth", ch),
    ("https://sub.accounts.google.com/o", ah),
    ("https://evilclaude.ai/oauth", ch),
    ("https://notaccounts.google.com/o", ah),
    ("https://claude.ai./oauth", ch),
    ("https://accounts.google.com./o", ah),
    ("https://claude.ai" + "@" + "evil.example/oauth", ch),
    ("http://claude.ai/oauth", ch),
    ("javascript:alert(1)", ch),
    ("https://claude.ai:8443/oauth", ch),
]
for url, hosts in cells:
    print(f"{url:45} -> {check_login_url(url, hosts)}")
osc = "\x1b]8;;https://evil.example/x\x1b\\https://claude.ai/oauth\x1b]8;;\x1b\\"
print("OSC-8 stripped:", repr(strip_terminal(osc)))
for word in ("Password:", "Enter passphrase", "كلمة المرور", "كلمة السر"):
    view = extract_login(word, claude)
    print(repr(word), "password_prompt", view.password_prompt)
runs = {
    "all": "aB3" * 17,
    "nodigit": "aBc" * 17,
    "nolower": "AB3" * 17,
    "noupper": "ab3" * 17,
}
for name, run in runs.items():
    print(name, "token_shaped", extract_login("code " + run, claude).token_shaped)
