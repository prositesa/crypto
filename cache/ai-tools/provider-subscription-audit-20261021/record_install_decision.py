"""Record the user's install authorization without altering runtime source/gates."""
from __future__ import annotations
import pathlib

ROOT=pathlib.Path(__file__).resolve().parent
REPO=ROOT.parents[2]
path=REPO/'docs/spec/readme-answers.md'
data=path.read_bytes()
nl=b'\r\n' if b'\r\n' in data else b'\n'
marker=b'| Verified official AI tool installation (2026-10-21)'
if marker not in data:
    lines=data.splitlines(keepends=True)
    row='| Verified official AI tool installation (2026-10-21) | The user supplied Grok/Qwen/Mistral subscription/headless claims, asked to verify and add matching providers, then explicitly instructed: install verified tools on the router, leave sign-in for him later, and use the same mechanism as the other brains; then asked to verify Qwen versus Kimi and all providers | Install only official unmodified tools that support account sign-in without manually supplied OR automatically generated AI API keys, through the existing tested sync deploy mechanism; preserve existing tools/accounts and do not buy a plan or add paid credits. Existing Claude/Codex/agy/Grok/Copilot/Kimi technical account/headless routes are documented; retain them, reporting subscription-use restrictions separately under the existing terms-responsibility decision. Kimi managed OAuth is distinct from API-key mode. Qwen current subscription routes use plan API keys after new OAuth ended, so exclude them. Mistral browser sign-in returns an API key to store, so exclude it. DeepSeek may be installed without sign-in using its pinned official ARM64 runtime; the separate FREE-only decision remains. Human sign-in, account entitlement/canary, terms disposition and full provider-phase checks are still required before a new brain is enabled; installation does not claim a completed adapter or LIVE authority. |'
    for i,line in enumerate(lines):
        if line.startswith(b'| DeepSeek free-account-only opt-in (2026-10-21)'):
            lines.insert(i+1,row.encode()+nl)
            path.write_bytes(b''.join(lines))
            print('Recorded verified-tool install authorization in existing decisions.')
            break
    else: raise SystemExit('Decision anchor absent; preserve file.')
else: print('Decision already recorded; unchanged.')
