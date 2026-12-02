# config/

Skeleton for configuration files that ship with the source tree (Step 1b).

- `settings/` holds the documentation of the defaults that go with the schema in
  `src/trader/config/`. Today that is one file, `settings/defaults.export.toml`: the defaults
  of every registered key in the shape of `ctl config export`, generated from the registry
  (`python -m trader.config.export [PATH]` in a Linux environment with the project installed)
  and compared with it by a test, so it cannot drift. The application does NOT read it; it is
  not a settings file.
- Rules (DEPLOYMENT_DESKTOP.md section 6, GLOSSARY.md D-30 and 2.14):
  - mutable configuration lives in `core.db` as versioned, class-tagged rows; the only file
    is the read-only `bootstrap.toml` (see `bootstrap.example.toml` at the project root);
  - secrets are never keys, never files in this tree, never environment values; only
    the names of vault entries (`sec.*`) may appear;
  - no `settings.yaml` (DP-05); no `.env` files anywhere (git-ignored and tested).
- Local overrides named `config/settings/local.*` or `*.local.*` are git-ignored.
