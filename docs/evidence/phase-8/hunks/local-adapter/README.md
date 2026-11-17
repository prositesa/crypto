# B14 local adapter scope patch — held for Root/P6

The adapter is source preparation against the documented Ollama `v0.40.3`
API, commit `eab97e9f92b9a25c2d52d2cc6c1b1c99bd9fae21`. It is not wired
into Core, a provider spec, the supervisor or IMAGE. Tests are DOC/SYNTHETIC
and remain unrun on Linux. The original frozen `51bf6488` is unaffected.

The additive patch applies to `tests/architecture/rules/scope_brain.py` at
`5c86add12a3bc9b802e8cff1b64d367f80358005`, SHA256
`4ea3f8d8bbb130640a45bb0f4aa05b6e612fb1134624d161863aa020a7d36138`.
It opens only the named local package and grants its actual `imports httpx2`
and `literal 'POST'` findings. The generic scanner is unchanged. The restricted
row is pinned explicitly; the method is never disguised to evade the scanner.

Root/P6 acknowledged preparation of this exact package/network/method patch.
Actual shared-scope adoption, native inference and service activation remain
separate. No grant has been applied to the real scope file by this branch.

The transport fixes `127.0.0.1:11434`, `/api/generate` and `/api/tags`, disables
environment proxy/auth and redirects, and rejects cookies, remote fields and
tool/thinking contamination. One instance refuses overlapping work. Response
and client cleanup use bounded same-task awaits; failed cleanup is explicit debt
and prevents reuse. This does not prove native socket retirement on failure.

All limits are supplied values. Their upper bounds are defensive engineering
limits, not O3 measurements or selected production settings. Qwen/Llama native
speed/RSS/thread/context/BR6 qualification, model-store custody, the original
Core status/receipt/semantic validation path and full acceptance remain open.

Exact preflight, source/library pins, actual raw scanner findings and static
results are in canonical `continuation-20261117/local-adapter/` evidence.
