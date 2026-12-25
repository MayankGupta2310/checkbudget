# Security

CheckBudget runs trusted executable commands with the invoking user's permissions. Never run a configuration from an untrusted source without reviewing every argv entry. Optional output logs contain raw command output; keep them private if they contain sensitive data. The output directory and generated files are owner-only on POSIX; Windows ACLs inherit from the surrounding directory. Windows child-process termination and detached POSIX children are not guaranteed.

For suspected vulnerabilities, use GitHub's private vulnerability reporting feature if enabled by the repository owner. If it is unavailable, request a private maintainer contact without posting exploit details, credentials, or private logs. No published support SLA is promised.
