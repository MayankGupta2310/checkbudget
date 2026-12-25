# Contributing

Open an issue describing a reproducible problem or proposed improvement. For a fix, include a regression test and run `python -m unittest discover -s tests -v`. Keep runtime dependencies at zero, use argument arrays rather than shell command strings, and preserve the documented report and exit-code contracts. Avoid adding real credentials or logs containing private information to test fixtures.
