# CheckBudget

A small Python command runner for developers who need heavy checks to run in sequence instead of competing for memory. It orchestrates separate trusted commands (tests, static checks or builds), starts one at a time, and writes local JSON and JUnit XML reports with optional on-disk logs. It does not replace your test framework, manage subprocess memory, or enforce a hard memory limit. No runtime dependencies, tool downloads or telemetry.

This problem exists in real projects: [parallel pytest memory overload](https://github.com/pytest-dev/pytest-xdist/issues/1219), [another parallel test memory report](https://github.com/pytest-dev/pytest-xdist/issues/1314), and [a Dart CI out-of-memory report](https://github.com/dart-lang/sdk/issues/56934). These are examples of the problem, not evidence of CheckBudget adoption or guaranteed speedups.

## Quick start

Requires Python 3.11+. Clone or download the source. No installation is necessary to run it:

```sh
python checkbudget.py examples/checks.toml --output results --logs --keep-going
```

Or install the local source in a virtual environment (POSIX example):

```sh
python -m venv .venv
.venv/bin/python -m pip install --no-deps .
.venv/bin/checkbudget --version
.venv/bin/checkbudget examples/checks.toml --output results-installed --logs --keep-going
```

On Windows, substitute `.venv\Scripts\python.exe` and `.venv\Scripts\checkbudget.exe`. Only the build tooling may need downloading when installing from source; the installed CLI has zero runtime dependencies. A locally built wheel can be installed offline with `python -m pip install --no-index --no-deps path/to/checkbudget-0.2.0-py3-none-any.whl`. See [release preparation](RELEASE.md) for building and verifying the wheel. See the project’s [GitHub Releases](https://github.com/MayankGupta2310/CheckBudget/releases) for available releases and artifacts. This project does not publish to PyPI; do not install a similarly named package from a package index.

## Configuration

A configuration is relative to its own directory. For a project, place the configuration in the project root and invoke the installed `checkbudget` command or a path to `checkbudget.py`:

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

- Optional `cwd` is an existing relative directory resolved from the configuration file, for example `cwd = "frontend"`. Omit it to use the configuration directory. Relative `..` paths may refer outside it: this is not path confinement. Absolute paths and Windows rooted/drive-relative paths are rejected on their respective platforms. On Windows, executable lookup may not respect a subprocess's `cwd`; use a PATH-resolved executable or its explicit full path.
- Timeout defaults to 300 seconds, configurable up to 86400.
- Default is fail-fast. Use `--keep-going` to execute all selected checks even after failure.
- To run only certain checks, specify their exact names with repeatable `--only` flags. Duplicate selections are deduplicated and checks still run in configuration order:

  ```sh
  checkbudget checks.toml --only 'unit tests' --only syntax --output selected-results --logs
  ```

  Unknown names and all invalid configuration entries (including unselected ones) are rejected before any check or output directory is created. Reports retain all configured checks, mark unselected checks as `skipped` with reason `not selected`, and distinguish selected checks skipped due to `fail-fast`. `selected_count` shows the scope of the run; a passing selective run is not evidence that the full suite passes.

- Default output directory: `checkbudget-results`. Choose a new directory each run; existing directories are never overwritten. Keep custom output directories untracked or outside the repository; the supplied `.gitignore` excludes the documented example result directories. Automatically generated files use owner-only permissions on POSIX systems. Windows permissions depend on the directory ACL.
- Exit 0: all selected checks pass; 1: selected check failure, error or timeout; 2: invalid configuration or output error; 130: interrupted.
- Output: `report.json` and `junit.xml`. JSON includes schema version, tool version, selected count, counts and individual statuses; report check names are preserved while console check names are escaped for safe display. With `--logs`, raw merged stdout/stderr is saved as numbered log files; otherwise it is discarded. Logs may contain secrets and can grow large. Do not publish them blindly.
- Timeouts kill the process group on POSIX and the direct process on Windows. Commands that detach children or start background services are not supported; Windows descendants are not guaranteed to be terminated. Treat config and executable paths as arbitrary-code execution permission. No shell strings are used, but a command may itself run programs or spawn processes. Do not run untrusted configs. Windows `.bat`/`.cmd` executables are rejected; prefer real executables or Python modules. Child commands inherit the launching environment and permissions. CheckBudget is not a sandbox or a hard memory limiter.

## Development

```sh
python -m unittest discover -s tests -v
```

CI is configured for Linux and Windows using Python 3.11–3.14, including source tests and a built-wheel installation smoke test. See the project’s [GitHub Actions](https://github.com/MayankGupta2310/CheckBudget/actions) for actual hosted test results. The workflow uses standard public-repository runners (no paid runner, upload or publish job) and will not run automatically in a private repository. Local testing details and release steps are in [RELEASE.md](RELEASE.md).

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), [CHANGELOG.md](CHANGELOG.md) and the [synthetic benchmark](BENCHMARK_README.md). MIT licensed.
