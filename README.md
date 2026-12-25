# CheckBudget

A small Python check runner for developers who prefer to run heavy checks in sequence instead of competing for memory. It starts one command at a time and writes JSON and JUnit XML reports, with optional on-disk logs. No runtime dependencies, downloads or telemetry.

## Quick start

Requires Python 3.11+. Clone or download this repository, then run:

```sh
python checkbudget.py examples/checks.toml --output results --logs --keep-going
```

A configuration is relative to its own directory. For a project, place the configuration in the project root and use a path to `checkbudget.py`:

```toml
[[checks]]
name = "unit tests"
argv = ["python", "-m", "unittest", "discover", "-s", "tests"]
timeout = 120

[[checks]]
name = "syntax"
argv = ["python", "-m", "compileall", "-q", "src"]
timeout = 30
```

JSON also works: `{"checks": [{"name": "version", "argv": ["python", "--version"], "timeout": 10}]}`.

- Timeout defaults to 300 seconds, configurable up to 86400.
- Default is fail-fast. Use `--keep-going` to execute all checks even after failure.
- Default output directory: `checkbudget-results`. Choose a new directory each run; existing directories are never overwritten. Automatically generated files use owner-only permissions on POSIX systems. Windows permissions depend on the directory ACL.
- Exit 0: all pass; 1: check failure, error or timeout; 2: invalid configuration or output error; 130: interrupted.
- Output: `report.json` and `junit.xml`. With `--logs`, raw merged stdout/stderr is saved as numbered log files; otherwise it is discarded. Logs may contain secrets and can grow large. Do not publish them blindly.
- Timeouts kill the process group on POSIX and the direct process on Windows. Commands that detach children or start background services are not supported; Windows descendants are not guaranteed to be terminated. Treat config and executable paths as arbitrary-code execution permission. No shell strings are used, but a command may itself run programs or spawn processes. Do not run untrusted configs. This is not a sandbox or a hard memory limiter.

## Development

```sh
python -m unittest discover -s tests -v
```

Tested locally on Linux/Python 3.12. CI is configured for Linux and Windows with Python 3.11–3.13; its hosted results are not yet available.

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). MIT licensed.
