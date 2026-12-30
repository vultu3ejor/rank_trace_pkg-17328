# SPDX-License-Identifier: MIT
"""Shared helpers for the offline QA gates."""

import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
TEST_TARGETS = ("tests.test_outputs", "tests.test_service",
                "tests.test_anti_cheat", "tests.test_live_integration")


def fresh_copy():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="harbor17328-"))
    work = tmp / "repo"
    shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", "*.pyc"))
    return tmp, work


def apply_patch(work, patch_rel):
    proc = subprocess.run(["git", "apply", patch_rel], cwd=work,
                          capture_output=True, text=True, env=ENV)
    if proc.returncode != 0:
        proc = subprocess.run(["patch", "-p1", "-i", patch_rel],
                              cwd=work, capture_output=True,
                              text=True, env=ENV)
    return proc


def run_tests(work, targets=TEST_TARGETS):
    env = dict(ENV, HARBOR_APP_DIR=str(work / "environment" / "app"))
    # Live tests must skip in offline gates even if the caller
    # shell happens to carry live variables.
    for name in ("PGHOST", "REQUIRE_LIVE_INFRA", "REDIS_HOST"):
        env.pop(name, None)
    return subprocess.run(
        [sys.executable, "-B", "-m", "unittest", *targets],
        cwd=work, capture_output=True, text=True, env=env,
        timeout=300)


def normalize_log(text):
    """Strip run durations so logs are byte stable across reruns."""
    text = re.sub(r"in [0-9]+\.[0-9]+s", "in <elapsed>s", text)
    text = re.sub(r"duration_s=[0-9.]+", "duration_s=<elapsed>", text)
    return text
