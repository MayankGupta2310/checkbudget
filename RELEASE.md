# Release preparation (0.2.0 draft)

This is a local candidate checklist, not a published release or approval to push. GitHub release/tag creation or any package-index publication requires separate maintainer approval. No publication credentials, billing setup, or release trigger are required for the following checks.

## Build and verify

From a clean, reviewed checkout with Python 3.11+:

```sh
python -m unittest discover -s tests -v
python -m pip wheel --no-deps --wheel-dir dist .
```

For a complete source distribution as well, use the optional free build frontend in a build environment:

```sh
python -m pip install build
python -m build --sdist --wheel
```

Build dependencies are separate from the zero-runtime-dependency package. On an offline machine with compatible pip and the pinned setuptools build backend **already installed**, use:

```sh
python -m pip wheel --no-build-isolation --no-deps --no-index --wheel-dir dist .
python -c "from setuptools.build_meta import build_sdist; build_sdist('dist')"
```

Install the exact local wheel into a fresh virtual environment; do not resolve package names from an index. Example for POSIX:

```sh
python -m venv .venv
.venv/bin/python -m pip install --no-index --no-deps dist/checkbudget-0.2.0-py3-none-any.whl
.venv/bin/python -I tests/verify_installed.py
.venv/bin/checkbudget --version
```

On Windows replace `.venv/bin/python` with `.venv\Scripts\python.exe`, and `.venv/bin/checkbudget` with `.venv\Scripts\checkbudget.exe`. The smoke test verifies distribution metadata, console and module entrypoints, JSON, JUnit and logs from a temporary directory outside the checkout. It does not use a network service or require runtime packages.

## Before requesting release approval

1. Confirm all reviewed changes are included and the version in `pyproject.toml` matches `checkbudget.__version__`. Do not describe a version as published until the release is verified.
2. Run local source tests and wheel smoke checks. Inspect each artifact's contents. The wheel should contain the CLI and distribution metadata/license only. The source distribution should contain reviewed source, packaging files, docs, examples and tests; never ship `results/`, logs, environment files, local databases or secrets.
3. Record exact artifact SHA-256 values separately from the artifacts. Example: `python -c "import hashlib,pathlib; print(*((p.name,hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(pathlib.Path('dist').iterdir()) if p.suffix in {'.whl','.gz'}),sep='\n')"`. A checksum identifies the verified artifact; it is not a signature or proof of security.
4. After the maintainer authorizes a code push to the public repository, verify actual GitHub Actions results for all eight matrix jobs. Current draft configuration uses standard `ubuntu-24.04` and `windows-2025` runners with Python 3.11–3.14. GitHub's public-repository standard runner policy is documented [here](https://docs.github.com/en/billing/concepts/product-billing/github-actions). The workflow is guarded against automatic private-repository runs, and does not use larger or paid runners or upload/build-publish artifacts. Do not claim hosted compatibility until runs succeed. Official source references for pinned actions: [checkout v7.0.1](https://github.com/actions/checkout/releases/tag/v7.0.1) and [setup-python v7.1.0](https://github.com/actions/setup-python/releases/tag/v7.1.0).
5. Share release summary, test counts, limitations and artifact checksums for independent review. Address failures before publication. The draft changelog is [CHANGELOG.md](CHANGELOG.md).
6. Only after explicit approval, tag the exact approved commit `v0.2.0` and create a GitHub release with the verified source archive/wheel, checksums and reviewed notes. This plan does **not** reserve a PyPI name, publish to a package index, or request a token. Any future registry publication is a separate decision.

Local Linux packaging checks and the hosted matrix are distinct; the matrix remains pending until GitHub actually runs it. No build claim implies sandboxing, hard memory enforcement, performance guarantees or universal Windows subprocess termination.
