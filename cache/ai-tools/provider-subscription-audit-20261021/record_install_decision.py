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
    row='| Verified official AI tool installation (2026-10-21) | The user supplied Grok/Qwen/Mistral subscription/headless claims, asked to verify and add matching providers, then explicitly instructed: install the verified tools on the router, leave sign-in for him later, and use the same mechanism as the other brains | Install only official unmodified tools that actually support account sign-in without manually supplied OR automatically generated AI API keys, through the existing tested sync deploy mechanism; preserve existing tools/accounts and do not buy a plan or add paid credits. Grok matches and is already in the plan/installed; retain it. Qwen new OAuth was discontinued and its current subscription routes use plan API keys, so exclude it. Mistral subscription/browser sign-in returns an API key to store, so exclude it under the existing no-key rule. DeepSeek may be installed without sign-in using its pinned official ARM64 runtime; the separate FREE-only decision remains. Actual human sign-in, account entitlement/canary and full provider-phase integration checks are still required before any new brain is enabled; installation does not claim a completed adapter or LIVE authority. |'
    for i,line in enumerate(lines):
        if line.startswith(b'| DeepSeek free-account-only opt-in (2026-10-21)'):
            lines.insert(i+1,row.encode()+nl)
            path.write_bytes(b''.join(lines))
            print('Recorded verified-tool install authorization in existing decisions.')
            break
    else: raise SystemExit('Decision anchor absent; preserve file.')
else: print('Decision already recorded; unchanged.')
