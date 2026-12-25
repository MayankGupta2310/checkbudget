# Changelog

## 0.2.0

### Added

- Installable `checkbudget` console command and `python -m checkbudget`; existing `python checkbudget.py` remains supported.
- `--version`, repeatable exact-name `--only` selection, relative per-check `cwd`, and report fields `tool_version` and `selected_count`.
- Explicit skipped reasons for unselected checks versus selected checks omitted by fail-fast, with selection preserving configuration order.
- Python 3.11–3.14 Linux/Windows CI matrix, packaging metadata regression tests, and installed-wheel smoke verification.

### Hardened

- Validate the entire configuration before execution, including unselected checks; reject unknown check names without creating an output directory.
- Escape unsafe or unrepresentable console characters while preserving check names in reports. Reject Windows rooted or drive-relative `cwd` values. Relative paths are not a containment policy.
- Pin official CI actions to verified commit SHAs, retain read-only repository permissions, and disable checkout credential persistence.

### Scope and limitations

CheckBudget orchestrates separate trusted local commands sequentially; it is not a test-framework replacement, security sandbox, or hard memory limiter. Existing timeout and Windows process-tree termination caveats remain. The installed CLI still has no runtime dependencies. Hosted CI and publication are not claimed until independently verified.
