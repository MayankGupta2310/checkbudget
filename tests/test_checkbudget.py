import json
import os
import stat
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

CLI = Path(__file__).resolve().parents[1] / "checkbudget.py"


class CheckBudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / "checks.json"
        self.out = self.root / "results"

    def check(self, name, script, **kwargs):
        return dict(name=name, argv=[sys.executable, "-c", script], **kwargs)

    def invoke(self, checks, *opts):
        self.config.write_text(json.dumps({"checks": checks}))
        return self.cli(*opts)

    def cli(self, *opts):
        return subprocess.run([sys.executable, str(CLI), str(self.config),
                               "--output", str(self.out), *opts], cwd=self.root,
                              capture_output=True, text=True, timeout=15)

    def report(self):
        return json.loads((self.out / "report.json").read_text())

    def test_success_and_xml_escape(self):
        self.assertEqual(self.invoke([self.check("A & <B>", "pass")]).returncode, 0)
        self.assertEqual(self.report()["counts"]["passed"], 1)
        self.assertEqual(ET.parse(self.out / "junit.xml").find("testcase").get("name"),
                         "A & <B>")

    def test_fail_fast(self):
        res = self.invoke([self.check("fail", "raise SystemExit(7)"),
                           self.check("second", "open('ran','w').close()")])
        self.assertEqual(res.returncode, 1)
        self.assertEqual([r["status"] for r in self.report()["checks"]], ["failed", "skipped"])
        self.assertEqual(self.report()["checks"][0]["exit_code"], 7)
        self.assertFalse((self.root / "ran").exists())

    def test_keep_going(self):
        self.assertEqual(self.invoke([self.check("bad", "raise SystemExit(2)"),
                                      self.check("good", "pass")], "--keep-going").returncode, 1)
        self.assertEqual(self.report()["counts"]["passed"], 1)

    def test_timeout(self):
        self.assertEqual(self.invoke([self.check("slow", "import time; time.sleep(20)", timeout=.1)]).returncode, 1)
        self.assertEqual(self.report()["checks"][0]["status"], "timeout")
        self.assertEqual(ET.parse(self.out / "junit.xml").getroot().get("errors"), "1")

    def test_missing_command(self):
        self.assertEqual(self.invoke([dict(name="absent", argv=["zz-checkbudget-missing.exe"])]).returncode, 1)
        self.assertEqual(self.report()["checks"][0]["status"], "error")

    def test_no_shell_and_logs(self):
        check = self.check("literal argument", "import sys; print(sys.argv[1])")
        check["argv"].append("& echo injected > BAD")
        self.assertEqual(self.invoke([check], "--logs").returncode, 0)
        self.assertIn("& echo injected > BAD", (self.out / "001.log").read_text())
        self.assertFalse((self.root / "BAD").exists())

    def test_no_log_default(self):
        self.assertEqual(self.invoke([self.check("quiet", "print('sensitive')")]).returncode, 0)
        self.assertEqual({p.name for p in self.out.iterdir()}, {"report.json", "junit.xml"})
        self.assertNotIn("sensitive", (self.out / "report.json").read_text())

    def test_invalid_config(self):
        for bad in ([dict(name="x", argv="echo unsafe")],
                    [dict(name="x", argv=["echo"], timeout=True)],
                    [dict(name="x", argv=["echo"], timeout=-1)],
                    [dict(name="x", argv=["echo"])] * 2):
            with self.subTest(bad=bad):
                self.assertEqual(self.invoke(bad).returncode, 2)
                self.assertFalse(self.out.exists())

    def test_no_overwrite(self):
        self.out.mkdir()
        sentinel = self.out / "report.json"
        sentinel.write_text("original")
        self.assertEqual(self.invoke([self.check("ok", "pass")]).returncode, 2)
        self.assertEqual(sentinel.read_text(), "original")

    @unittest.skipUnless(os.name == "posix", "POSIX modes and symlinks")
    def test_private_output_modes(self):
        check = self.check("logs", "print('local only')")
        self.config.write_text(json.dumps({"checks": [check]}))
        proc = subprocess.run([sys.executable, str(CLI), str(self.config),
                               "--output", str(self.out), "--logs"],
                              cwd=self.root, capture_output=True, text=True,
                              timeout=15, umask=0)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(stat.S_IMODE(self.out.stat().st_mode), 0o700)
        for path in self.out.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600, str(path))

    def test_existing_file_output_collision(self):
        self.out.write_text("original")
        self.assertEqual(self.invoke([self.check("ok", "pass")]).returncode, 2)
        self.assertEqual(self.out.read_text(), "original")

    def test_generated_report_collision(self):
        # A check can create a colliding report through its own code.
        self.assertEqual(self.invoke([self.check(
            "collide", "open('results/report.json', 'w').write('original')"
        )]).returncode, 2)
        self.assertEqual((self.out / "report.json").read_text(), "original")

    @unittest.skipUnless(os.name == "posix", "POSIX symlinks")
    def test_output_symlink_collision(self):
        target = self.root / "existing"
        target.mkdir()
        self.out.symlink_to(target, target_is_directory=True)
        self.assertEqual(self.invoke([self.check("ok", "pass")]).returncode, 2)
        self.assertEqual(list(target.iterdir()), [])

    @unittest.skipUnless(os.name == "posix", "POSIX symlinks")
    def test_config_symlink_loop(self):
        self.config.symlink_to(self.config)
        result = self.cli()
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.out.exists())
        self.assertNotIn("Traceback", result.stderr)

    def test_toml_and_cwd(self):
        self.config = self.root / "checks.toml"
        self.config.write_text("[[checks]]\nname = 'toml'\nargv = " +
                               json.dumps([sys.executable, "-c", "open('relative','w').close()"]) +
                               "\ntimeout = 5\n")
        self.assertEqual(self.cli().returncode, 0)
        self.assertTrue((self.root / "relative").exists())

    def test_only_exact_selection_keeps_order_and_success(self):
        checks = [self.check("first", "open('first','w').close()"),
                  self.check("middle", "raise SystemExit(8)"),
                  self.check("last", "assert __import__('pathlib').Path('first').exists()")]
        res = self.invoke(checks, "--only", "last", "--only", "first")
        self.assertEqual(res.returncode, 0, res.stderr)
        report = self.report()
        self.assertEqual(report["selected_count"], 2)
        self.assertEqual(report["tool_version"], "0.2.0")
        self.assertEqual([r["status"] for r in report["checks"]], ["passed", "skipped", "passed"])
        self.assertEqual(report["checks"][1]["reason"], "not selected")
        self.assertIn("1 intentionally not selected", res.stdout)
        self.assertEqual(ET.parse(self.out / "junit.xml").findall("testcase")[1].find("skipped").get("message"), "not selected")

    def test_only_unknown_rejected_before_output(self):
        res = self.invoke([self.check("one", "open('ran','w').close()")],
                          "--only", "on")
        self.assertEqual(res.returncode, 2)
        self.assertFalse(self.out.exists())
        self.assertFalse((self.root / "ran").exists())

    def test_only_partial_failure_and_skip_reasons(self):
        checks = [self.check("bad", "raise SystemExit(5)"),
                  self.check("ignored", "pass"),
                  self.check("next", "open('ran','w').close()")]
        self.assertEqual(self.invoke(checks, "--only", "bad", "--only", "next").returncode, 1)
        self.assertFalse((self.root / "ran").exists())
        self.assertEqual([r.get("reason") for r in self.report()["checks"]], [None, "not selected", "fail-fast"])

    def test_only_keep_going(self):
        checks = [self.check("bad", "raise SystemExit(5)"),
                  self.check("ignored", "raise SystemExit(7)"),
                  self.check("next", "pass")]
        self.assertEqual(self.invoke(checks, "--only", "bad", "--only", "next", "--keep-going").returncode, 1)
        self.assertEqual([r["status"] for r in self.report()["checks"]], ["failed", "skipped", "passed"])

    def test_per_check_cwd(self):
        (self.root / "sub dir").mkdir()
        self.assertEqual(self.invoke([self.check("sub", "open('ran','w').close()", cwd="sub dir")]).returncode, 0)
        self.assertTrue((self.root / "sub dir" / "ran").exists())
        self.assertFalse((self.root / "ran").exists())

    def test_bad_cwd_rejected_before_output(self):
        for cwd in (True, "", "missing", str(self.root)):
            with self.subTest(cwd=cwd):
                self.assertEqual(self.invoke([self.check("bad", "pass", cwd=cwd)]).returncode, 2)
                self.assertFalse(self.out.exists())

    @unittest.skipUnless(os.name == "nt", "Windows rooted and drive-relative paths")
    def test_windows_cwd_anchor_rejected(self):
        for cwd in (r"\somewhere", r"C:somewhere"):
            with self.subTest(cwd=cwd):
                result = self.invoke([self.check("bad", "pass", cwd=cwd)])
                self.assertEqual(result.returncode, 2)
                self.assertIn("cwd must be a relative directory", result.stderr)
                self.assertFalse(self.out.exists())

    def test_console_names_do_not_forge_lines(self):
        name = "one\n[passed] fake"
        result = self.invoke([self.check(name, "pass")])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(result.stdout.splitlines()), 2)
        self.assertIn(r"one\n[passed] fake", result.stdout)
        self.assertEqual(self.report()["checks"][0]["name"], name)

    def test_unicode_name_with_ascii_console(self):
        name = "check ☃"
        self.config.write_text(json.dumps({"checks": [self.check(name, "pass")]}))
        result = subprocess.run([sys.executable, str(CLI), str(self.config),
                                 "--output", str(self.out)], cwd=self.root,
                                env={**os.environ, "PYTHONIOENCODING": "ascii"},
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(r"check \u2603", result.stdout)
        self.assertEqual(self.report()["checks"][0]["name"], name)

    def test_version(self):
        proc = subprocess.run([sys.executable, str(CLI), "--version"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(), "checkbudget 0.2.0")

    def test_sequential_order(self):
        self.assertEqual(self.invoke([
            self.check("first", "import time; time.sleep(.05); open('ready','w').close()"),
            self.check("second", "assert __import__('pathlib').Path('ready').exists()")
        ]).returncode, 0)


if __name__ == "__main__":
    unittest.main()
