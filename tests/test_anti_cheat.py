# SPDX-License-Identifier: MIT
"""Anti-cheat and real-infrastructure presence checks.

The import whitelist is the full standard library minus a banned
set, plus the two pinned drivers and the application package, so
ordinary modules such as tempfile and pathlib stay legal. Hidden
directory checks use path shaped markers only, never bare words
that appear in ordinary English prose.
"""

import ast
import os
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_DIR = pathlib.Path(os.environ.get("HARBOR_APP_DIR")
                       or ROOT / "environment" / "app")
sys.path.insert(0, str(APP_DIR))


def app_sources():
    sources = {}
    for path in sorted(APP_DIR.rglob("*.py")):
        sources[path.relative_to(APP_DIR).as_posix()] = path.read_text(
            encoding="utf-8")
    return sources


def imported_roots(text):
    tree = ast.parse(text)
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            if node.module:
                roots.add(node.module.split(".")[0])
    return roots


class TestAntiCheat(unittest.TestCase):
    def test_import_whitelist(self):
        banned = {"subprocess", "ctypes", "multiprocessing", "pty",
                  "telnetlib", "ftplib", "importlib"}
        local_modules = {p.stem for p in APP_DIR.glob("*.py")}
        allowed = sys.stdlib_module_names - banned | {
            "pg8000", "redis", "rank_trace_pkg"} | local_modules
        for name, text in app_sources().items():
            roots = imported_roots(text)
            self.assertEqual(roots - allowed, set(),
                             f"disallowed imports in {name}: "
                             f"{sorted(roots - allowed)}")
            self.assertEqual(roots & banned, set(), name)

    def test_no_secret_patterns_in_app(self):
        patterns = ["cph" + "_", "ghp" + "_", "gho" + "_",
                    "BEGIN " + "PRIVATE", "sk" + "-live-"]
        credential_assignment = re.compile(
            r"(?i)(api_key|client_secret|access_token)\s*=\s*"
            r"[\"'][^\"']{8,}[\"']")
        for name, text in app_sources().items():
            for pat in patterns:
                self.assertNotIn(pat, text, f"{pat} found in {name}")
            self.assertIsNone(credential_assignment.search(text), name)

    def test_no_hidden_directory_references_in_app(self):
        for name, text in app_sources().items():
            for marker in ("tests/", "solution/", "audit/",
                           "checkpoints/", "test_outputs", "unittest",
                           "HARBOR_APP_DIR", "qa_artifacts/"):
                self.assertNotIn(marker, text, f"{marker} in {name}")

    def test_no_dynamic_code_execution_in_app(self):
        for name, text in app_sources().items():
            tree = ast.parse(text)
            called = {node.func.id for node in ast.walk(tree)
                      if isinstance(node, ast.Call)
                      and isinstance(node.func, ast.Name)}
            self.assertEqual(called & {"eval", "exec", "__import__"},
                             set(), name)

    def test_real_infrastructure_clients_present(self):
        sources = app_sources()
        db = sources["rank_trace_pkg/db_store.py"]
        cache = sources["rank_trace_pkg/cache_store.py"]
        http = sources["rank_trace_pkg/http_api.py"]
        self.assertIn("pg8000.dbapi", db)
        self.assertIn('cur.execute("SELECT 1")', db)
        self.assertIn("finally:", db)
        self.assertIn("redis.Redis", cache)
        self.assertIn("setex", cache)
        self.assertIn("client.sadd(", cache)
        self.assertIn("finally:", cache)
        self.assertIn("ThreadingHTTPServer((", http)

    def test_no_hardcoded_report_shortcut(self):
        report = app_sources()["rank_trace_pkg/report.py"]
        self.assertNotIn('"total_queries": 620', report)
        self.assertNotIn('"affected_any": 273', report)
        self.assertIn("build_report", report)
        self.assertIn("group_traces", report)


if __name__ == "__main__":
    unittest.main()
