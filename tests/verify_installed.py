"""Smoke test the installed distribution (run with python -I, not from source)."""
from importlib import metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
import tempfile
import xml.etree.ElementTree as ET

import checkbudget


def main() -> None:
    dist = metadata.distribution("checkbudget")
    assert dist.version == checkbudget.__version__
    assert not dist.requires, dist.requires
    assert dist.metadata["Requires-Python"] == ">=3.11"
    assert dist.metadata["License-Expression"] == "MIT"
    assert {entry.value for entry in dist.entry_points if entry.group == "console_scripts"
            and entry.name == "checkbudget"} == {"checkbudget:main"}
    installed_module = Path(dist.locate_file("checkbudget.py")).resolve()
    assert Path(checkbudget.__file__).resolve() == installed_module
    executable = Path(sysconfig.get_path("scripts")) / ("checkbudget.exe" if os.name == "nt" else "checkbudget")
    assert executable.is_file(), str(executable)
    env = {key: value for key, value in os.environ.items() if key.upper() not in {"PYTHONPATH", "PYTHONHOME"}}
    with tempfile.TemporaryDirectory(prefix="checkbudget-installed-") as directory:
        cwd = Path(directory)
        version = subprocess.check_output([str(executable), "--version"], cwd=cwd, env=env, text=True).strip()
        assert version == f"checkbudget {dist.version}", version
        subprocess.run([sys.executable, "-I", "-m", "checkbudget", "--version"], cwd=cwd, env=env, check=True)
        config = cwd / "checks.json"
        config.write_text(json.dumps({"checks": [
            {"name": "installed smoke", "argv": [sys.executable, "-c", "print('checkbudget installed')"], "timeout": 30}
        ]}), encoding="utf-8")
        subprocess.run([str(executable), "checks.json", "--output", "results", "--logs"], cwd=cwd, env=env, check=True)
        report = json.loads((cwd / "results" / "report.json").read_text(encoding="utf-8"))
        assert report["counts"]["passed"] == report["selected_count"] == 1, report
        assert report["tool_version"] == dist.version
        assert ET.parse(cwd / "results" / "junit.xml").getroot().attrib["tests"] == "1"
        assert "checkbudget installed" in (cwd / "results" / "001.log").read_text(encoding="utf-8")
    print(f"Installed wheel {dist.version}: metadata, console entrypoint, module entrypoint, JSON/JUnit and log verified")


if __name__ == "__main__":
    main()
