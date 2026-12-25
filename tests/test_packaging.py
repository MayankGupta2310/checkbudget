"""Guard source/package metadata without needing a build dependency."""
import ast
from pathlib import Path
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PackagingTests(unittest.TestCase):
    def test_version_and_console_entrypoint_match_module(self):
        config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        project = config["project"]
        source = ast.parse((ROOT / "checkbudget.py").read_text(encoding="utf-8"))
        versions = [ast.literal_eval(stmt.value) for stmt in source.body if isinstance(stmt, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == "__version__"
                            for target in stmt.targets)]
        self.assertEqual(versions, [project["version"]])
        self.assertEqual(project["scripts"], {"checkbudget": "checkbudget:main"})
        self.assertTrue(any(isinstance(stmt, ast.FunctionDef) and stmt.name == "main" for stmt in source.body))

    def test_package_declares_only_the_cli_module_and_no_runtime_dependencies(self):
        config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        project = config["project"]
        self.assertEqual(project["requires-python"], ">=3.11")
        self.assertEqual(project["dependencies"], [])
        self.assertEqual(project["license"], "MIT")
        self.assertIn("LICENSE", project["license-files"])
        self.assertEqual(config["tool"]["setuptools"]["py-modules"], ["checkbudget"])
        self.assertIs(config["tool"]["setuptools"]["include-package-data"], False)


if __name__ == "__main__":
    unittest.main()
