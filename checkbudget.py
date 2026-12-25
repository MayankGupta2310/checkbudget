"""Run trusted local checks one at a time, with bounded parent memory."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import tomllib
import xml.etree.ElementTree as ET


def load_checks(path: Path) -> list[dict]:
    with path.open("rb") as stream:
        if path.suffix == ".toml":
            config = tomllib.load(stream)
        elif path.suffix == ".json":
            config = json.load(stream)
        else:
            raise ValueError("configuration must be .toml or .json")
    if not isinstance(config, dict) or set(config) != {"checks"}:
        raise ValueError("expected only a top-level checks array")
    checks = config["checks"]
    if not isinstance(checks, list) or not checks:
        raise ValueError("checks must be a nonempty array")
    names = set()
    for check in checks:
        if not isinstance(check, dict) or set(check) - {"name", "argv", "timeout"}:
            raise ValueError("each check must contain name, argv and optional timeout")
        name, argv = check.get("name"), check.get("argv")
        timeout = check.get("timeout", 300)
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("check names must be unique nonempty strings")
        # XML 1.0 disallows most control characters and Unicode surrogates.
        if any(not (ord(c) in (9, 10, 13) or 32 <= ord(c) <= 0xD7FF
                    or 0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF)
               for c in name):
            raise ValueError("check names must be valid XML text")
        if (not isinstance(argv, list) or not argv or
                any(not isinstance(a, str) or "\0" in a for a in argv) or not argv[0]):
            raise ValueError(f"{name}: argv must be a nonempty array of strings")
        if (type(timeout) not in (int, float) or not math.isfinite(timeout)
                or not 0 < timeout <= 86400):
            raise ValueError(f"{name}: timeout must be between 0 and 86400 seconds")
        if os.name == "nt" and Path(argv[0]).suffix.lower() in (".cmd", ".bat"):
            raise ValueError(f"{name}: Windows batch files may invoke a shell; use an executable")
        names.add(name)
        check["timeout"] = timeout
    return checks


def stop(proc: subprocess.Popen) -> None:
    if os.name == "posix":
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    else:
        proc.kill()
    proc.wait()


def private_open(path: Path, mode: str):
    """Create a new output file, private on POSIX, without following existing links."""
    return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), mode)


def run_check(check: dict, cwd: Path, log: Path | None) -> dict:
    started = time.monotonic()
    result = {"name": check["name"], "status": "error", "exit_code": None,
              "duration_seconds": 0.0, "log": log.name if log else None}
    output = private_open(log, "wb") if log else subprocess.DEVNULL
    try:
        try:
            proc = subprocess.Popen(check["argv"], cwd=cwd, stdin=subprocess.DEVNULL,
                                    stdout=output, stderr=subprocess.STDOUT,
                                    shell=False, start_new_session=os.name == "posix")
        except OSError:
            result["reason"] = "could not launch executable"
            return result
        try:
            code = proc.wait(timeout=check["timeout"])
            result.update(status="passed" if code == 0 else "failed", exit_code=code)
        except subprocess.TimeoutExpired:
            stop(proc)
            result.update(status="timeout", exit_code=proc.returncode,
                          reason="time limit exceeded")
        except KeyboardInterrupt:
            stop(proc)
            raise
        return result
    finally:
        result["duration_seconds"] = round(time.monotonic() - started, 6)
        if log:
            output.close()


def write_reports(directory: Path, results: list[dict]) -> None:
    counts = {s: sum(r["status"] == s for r in results)
              for s in ("passed", "failed", "error", "timeout", "skipped")}
    total = round(sum(r["duration_seconds"] for r in results), 6)
    with private_open(directory / "report.json", "wb") as stream:
        stream.write((json.dumps({"schema_version": 1, "counts": counts,
                                  "duration_seconds": total, "checks": results},
                                 indent=2) + "\n").encode("utf-8"))
    suite = ET.Element("testsuite", name="checkbudget", tests=str(len(results)),
                       failures=str(counts["failed"]),
                       errors=str(counts["error"] + counts["timeout"]),
                       skipped=str(counts["skipped"]), time=str(total))
    for result in results:
        case = ET.SubElement(suite, "testcase", classname="checkbudget",
                             name=result["name"], time=str(result["duration_seconds"]))
        status = result["status"]
        if status == "failed":
            ET.SubElement(case, "failure", message=f"Exit code {result['exit_code']}")
        elif status in ("timeout", "error"):
            ET.SubElement(case, "error", message=result["reason"], type=status)
        elif status == "skipped":
            ET.SubElement(case, "skipped", message="Fail-fast")
    with private_open(directory / "junit.xml", "wb") as stream:
        ET.ElementTree(suite).write(stream, encoding="utf-8", xml_declaration=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--output", type=Path, default=Path("checkbudget-results"))
    parser.add_argument("--logs", action="store_true", help="save raw output per check")
    parser.add_argument("--keep-going", action="store_true")
    args = parser.parse_args(argv)
    try:
        try:
            config = args.config.resolve()
        except RuntimeError as exc:
            raise ValueError("could not resolve configuration path") from exc
        checks = load_checks(config)
        # Never overwrite or follow a preexisting report directory.
        args.output.mkdir(mode=0o700)
        results = []
        for index, check in enumerate(checks, 1):
            if not args.keep_going and results and results[-1]["status"] != "passed":
                result = {"name": check["name"], "status": "skipped", "exit_code": None,
                          "duration_seconds": 0.0, "log": None}
            else:
                log = args.output / f"{index:03d}.log" if args.logs else None
                result = run_check(check, config.parent, log)
            results.append(result)
            print(f"[{result['status']}] {check['name']} ({result['duration_seconds']:.3f}s)",
                  flush=True)
        write_reports(args.output, results)
    except KeyboardInterrupt:
        print("Interrupted. Results may be incomplete.", file=sys.stderr)
        return 130
    except (ValueError, OSError, OverflowError) as exc:
        print(f"checkbudget: {exc}", file=sys.stderr)
        return 2
    return int(any(r["status"] != "passed" for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
