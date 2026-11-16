# Brief for Root: the deploy/router bootstrap template alias (prepared by Claude 85437152 at the user's request, 2026-11-17)

Measurement only. Claude changed no file. Root owns the fix (its HELD image inputs).

## Measured facts (git metadata; the old bytes were never displayed)

- `deploy/router/bootstrap.example.toml` has blob `007735c8c2f6a76bc7e5788597dbf8b32228b47f` on origin/main. It entered main in
  `0520c803b2` (2026-11-08, "fix: keep image bootstrap template in governed source snapshots") and never changed since.
- No other tracked path on main carries that blob. Across all origin refs: 1369 refs carry it, 0 carry another version of the
  path, 994 refs predate the file.
- The alias Root reported comes from the image: `deploy/router/Dockerfile:121` is
  `COPY --chmod=0644 bootstrap.example.toml /etc/trader/bootstrap.toml`, so the protected runtime basename
  `/etc/trader/bootstrap.toml` in the image is byte-identical to the public template.
- The project-root `bootstrap.example.toml` (blob `ec490ce8de13...`) is a different file and is not involved.
- Secret check at the user's request, by a script that printed only classes, never values: 475 bytes, 21 lines, 2 comment
  lines, 10 `key = value` entries, all ORDINARY; no field name matching key/secret/token/password/api/private/credential/auth/
  cookie/session/seed/mnemonic/signing; 0 known secret formats (sk-, ghp_, github_pat_, xox*, AKIA, AIza, PEM, JWT); 0 long
  random-looking tokens on any line. The repository prositesa/crypto is PRIVATE. Conclusion: no secret exposure; the issue is
  the custody/qualification rule (public template == protected runtime object). Note: because Claude's script read the bytes,
  Claude is not the independent re-author Root asked for.

## Every place that names the file (origin/main)

- `deploy/router/Dockerfile:121` (the COPY above)
- `deploy/router/.dockerignore:10` (`!bootstrap.example.toml`)
- `scripts/container_checks.py:75` and `:97` (`"/etc/trader/bootstrap.toml": "deploy/router/bootstrap.example.toml"`)
- `scripts/deploy/build_image_context.py:47` (image context census)
- `tests/unit/deploy/test_wrappers_static.py:43` (reads its values with tomllib)
- `tests/unit/deploy/test_image_context.py:188`, `tests/unit/deploy/test_entrypoint_static.py:110`
- `tests/unit/scaffold/test_layout.py:137`, `:178`; `.gitignore:103`
- Related, for the root template only: `tests/unit/config/test_bootstrap.py:909-951` (keys grouped by table, loaded with
  `load_bootstrap`), `config/README.md:13`, `docs/ARCHITECTURE.md:205`.

## Two ways out (Root decides)

- A. Keep a public example, but stop installing it as the runtime file: the image installs its own runtime config produced
  from the typed defaults of `src/trader/config/bootstrap` (an independently written template whose bytes differ from any
  protected object), and the example stays documentation only. Update the Dockerfile COPY, container_checks mapping,
  build_image_context census and their pins together (AGENTS lesson 48).
- B. Generate `/etc/trader/bootstrap.toml` at first container start from the typed defaults, and drop the COPY; the public
  example then has no protected twin.

Either way the affected checks are the pre-gate's set for the changed files, at least: tests/unit/deploy/test_wrappers_static.py,
test_image_context.py, test_entrypoint_static.py, tests/unit/scaffold/test_layout.py, tests/unit/config/test_bootstrap.py,
tests/architecture, tests/hardening when named, plus the image census/container checks of the next image build.
