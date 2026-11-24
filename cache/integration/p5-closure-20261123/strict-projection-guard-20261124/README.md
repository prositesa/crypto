# Strict Python projection guard

Root claim `STRICT-PYTHON-PROJECTION-META-GUARD-20261124`; owner is
`/root/strict_projection_guard`. These are workflow files only. No product
module is imported or executed, and no shared pre-gate file is edited here.

This checks the repeated measured defect in exact source
`19865dcb0cab745557d66605db1129079c2c27fe`: recursive `model_dump` converts
dataclass keys into dictionaries before strict Python reconstruction. The
actual source scan finds nine construction sites (Source 2, profile fixture 1,
position fixtures 4, posthorizon helper 2); parameterized product failures are
not counted as AST sites. The original diagnostic remains RED 149/13 under
archive `917ce0916a7539bbbbc24ff9bb5e87ba7260bd248a8d2b85951d018929c7c0ea`.

The finite model table comes from the actual strict constructors:

| Exact imported class | Native dataclass fields |
| --- | --- |
| trader_domain.venue_models.AlgoRequest | key, dispatch_key |
| trader_domain.venue_models.OrderRequest | key, dispatch_key |
| trader_domain.venue_models.VenuePosition | key |
| trader_domain.venue_profile.VenueProfile | key |

## Hook API

`strict_projection_guard.check_source(text, path, changed_lines=None)` returns
`list[Finding]`, with `path`, `line` (the Python reconstruction), `model` (full
name), `missing_fields` and `causal_lines`. The caller supplies already-read
source and its existing Git added-line set; this function performs no Git,
subprocess, filesystem, credential or network operations. `None` checks every
matching construction; an empty iterable retains unchanged baseline debt.

Reject only returned findings. Source `SyntaxError` propagates to the existing
pre-gate parse refusal. Do not reinterpret a parse error as zero findings. The
causal line set includes dump/carrier/sink spans and resolved import or
annotation definitions, so changing an alias into one of the exact models also
counts. An unrelated added line does not reclassify baseline debt.

The shared pre-gate owner should import the module once and call this API over
its existing source/diff inventory. `check_projection_cli.py --root ROOT --base
FULL_SHA` is an optional separate diagnostic CLI. It uses one bounded Git diff
for tracked `src`/`tests` Python additions; do not launch it from the pre-gate
and duplicate that tool's Git scan. New untracked files are outside this CLI's
Git diff; the official clean/frozen-tree requirement still applies.

## Finite behavior

Handled forms are normal imported/module aliases, direct dumps, simple local
assignment/alias mappings, dictionary unpack/union, `dict` copies, literal or
keyword `update`, known-model Python `model_validate`/`**` constructors and
`type(parameter).model_validate` with a single resolved local annotation.
These exact models are strict by configuration even when the call omits
`strict=True`; explicit `strict=False` is outside this rule.

`dict(model)` preserves shallow values and is accepted. Explicit native-key
restoration is accepted. JSON `model_validate_json` and TypeAdapter transport
encoding are outside this Python-construction rule. A foreign same-named class
or an unrelated model is not a target. Branch joins retain a dumped key when
either branch still carries it; loops may run zero times.

An explicit unknown replacement (for example a validated helper return) leaves
this guard's claim. It does not require key origin proof. Definitely untyped
literal or `model_dump` replacements remain detected; original untouched dumped
fields remain detected. This boundary is approved by Root. Existing strict
type checks and real constructor tests still validate unknown replacements.

This is not a complete typechecker or an abstract interpreter. It does not
resolve arbitrary helper/factory returns, relative/wildcard/dynamic imports, method
aliases, arbitrary object attribute flow, reflective mutation, comprehensions'
local bindings, `match`, `TryStar`, or interprocedural map mutation. It does not
prove branch reachability or alias correlations after joins. A GREEN result
only means no supported, changed hazardous span was found. It supplies no
runtime authentication, money/risk waiver, Linux test receipt or phase credit.

## Reproduction and delivery

Run workflow-only controls with:

```text
C:/Python314/python.exe -I -B selftest.py
C:/Python314/python.exe -I -B scan_actual_source.py --root ROOT
```

`selftest-result.json` records finite textual AST controls. `actual-source-result.json`
records exact immutable Git source hashes, each real detected site, and acceptance
of the narrow shallow-map textual correction. The latter changes in-memory text
only and does not modify or test product code.

`delivery.json` lists exact final artifact hashes and measured times. Canonical
destination is `C:/Users/NSDAA/CRYPTO/.cache/integration/p5-closure-20261123/strict-projection-guard-20261124/`;
Root publishes/copies and byte-verifies it through the existing coordinator,
then records the review and P6-owned shared hook. This directory does not claim
that canonical publication, review, shared-hook integration or official-tool
acceptance has already happened.
