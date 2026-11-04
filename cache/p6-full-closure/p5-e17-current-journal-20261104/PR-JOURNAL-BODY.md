Expose the bounded journal.tail projection through the existing Core Store writer. Rows contain only the permitted journal summary fields; malformed or unavailable storage still refuses the read. Existing unsupported-verb tests now assert the precise empty projection for this newly supported verb.

Validation on frozen source 31578d90:

- 726 affected tests passed on native Linux x86 and 726 on the router test container; source pack, job, source identity and cleanup were verified.
- Scoped Ruff, formatting and strict mypy passed.
- Actual merged fills dependency PR82 is integrated; remaining current-input differences are procedural coordination only.

Draft: the full Linux gate is still running and final independent integrated review remains required before merge. This completes only the journal read component; full E17, engine composition and Phase 5 acceptance remain open.
