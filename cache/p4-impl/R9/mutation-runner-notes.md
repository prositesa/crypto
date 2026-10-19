# R9 mutation runner

`mutation_catalogue.py` builds concrete exact-anchor edits against a fixed source/test
snapshot. The current source builds 142 unique mutated source bundles. A9 zero-sign is
an alias of its M02 comparison variant, not an additional credited kill. Original M19
is explicitly superseded by amendment 8's ISOLATED-only rule and replaced by M101.

Prepare after every production and test owner has frozen their files:

```powershell
.venv/Scripts/python.exe -I .cache/p4-impl/R9/run_mutations.py prepare
```

It prints a new `mutations/run-NNNN` directory. Never reuse or overwrite a historical
snapshot. Use that exact directory in the next command; this example uses run-0002:

```powershell
.venv/Scripts/python.exe -I .cache/p4-impl/R9/run_mutations.py run --run-dir .cache/p4-impl/R9/mutations/run-0002
```

`--ids R9-M03-entry R9-M01-underlying` selects a subset. A second invocation skips
already completed IDs; a failed baseline remains failed evidence and needs a fresh
snapshot after its cause is fixed. Do not replace test files in a pinned snapshot.
`--python` can choose another installed interpreter; its exact version is recorded.
Native mutation evidence does not stand in for the authoritative Docker gate.

Each distinct focused test set must first pass unchanged. The runner imports all
target modules from the disposable cache snapshot under isolated Python, records the
module paths, then invokes pytest. M01 book caps target the new book-cap fixtures;
stress/margin/CVaR target budget fixtures; execution caps target execution fixtures.
Other edits target deterministic rule/family/verifier checks. Only M01 Kelly includes
the specifically relevant P4 property. No profile, skip, assertion, or oracle is weakened.
A focused survivor needs broader tests/review, never an inferred kill.

Kills require exit 1, at least one assertion failure, zero JUnit errors, identical
test and skipped-test inventories to baseline. A runtime exception, missing test,
collection error, timeout, or changed inventory never counts. Every mutant has its
own source and bundle SHA-256 and log/XML/import proof. Source bytes are restored in
`finally`, with exact equality checked. The final report records canonical source
hashes before/after and whether they still match the frozen snapshot. A lock prevents
concurrent executions in one disposable snapshot. The runner never writes canonical
sources, creates a checkout/branch, reads memory, or runs Git/Docker.

The initial historical run-0001 was prepared before all cap fixtures were stable.
Its runner smoke collected the then-transient invalid LIMIT_NET_EXPOSURE test symbol:
exit 4 / one collection error was correctly classified infrastructure_error, with
no mutation or kill. A separate unchanged A9 family smoke passed (one test, zero
errors), and all seven imported modules were proved inside the disposable snapshot.
Do not run the old incomplete catalogue as final evidence.

Mutation acceptance stays incomplete until the actual per-mutant results and every
survivor/gap have been reviewed. The runner deliberately never declares acceptance
complete from catalogue size or source hashes alone.
