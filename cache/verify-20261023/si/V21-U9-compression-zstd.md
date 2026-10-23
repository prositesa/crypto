# V21: compression.zstd in the image

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3382, 1179
- Unverified item: U9
- Access date: 2026-10-23

## Question
Is compression.zstd present in the image's CPython build?

## Answer
compression.zstd was added in Python 3.14 as an optional module; it is built only when zstd 1.4.5 or later is present at build time. Whether the image's build has it is a check inside the image.

## Sources (official, accessed 2026-10-23)
- https://docs.python.org/3.14/library/compression.zstd.html : "Added in version 3.14. ... This is an optional module."
- https://docs.python.org/3.14/using/configure.html : "zstd 1.4.5 compression.zstd"

## Verdict
NOT WEB-VERIFIABLE (needs SI21: `import compression.zstd` in the image)

## What it changes in the plan
None. The zlib fallback stays.
