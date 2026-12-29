# SPDX-License-Identifier: MIT
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def fresh_copy():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="rank_trace_qa_"))
    dst = tmp / "repo"
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", "*.pyc", "output"))
    return tmp, dst


def apply_patch(repo, patch_rel):
    proc = subprocess.run(
        [sys.executable, "solution/apply_patch.py", "--root", ".", patch_rel],
        cwd=str(repo), capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise SystemExit("patch failed %s: %s" % (patch_rel, proc.stderr))
    return proc


def run_tests(repo, module=None, failfast=False):
    cmd = [sys.executable, "-m", "unittest"]
    if failfast:
        cmd.append("-f")
    if module:
        cmd.append(module)
    else:
        cmd += ["discover", "-s", "tests"]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(cmd, cwd=str(repo), env=env,
                          capture_output=True, text=True, timeout=300)
    return proc


def normalize(text, repo):
    text = text.replace(str(repo), ".")
    text = re.sub(r"in [0-9]+\.[0-9]+s", "in <elapsed>s", text)
    return text


def failure_count(output):
    match = re.search(r"FAILED \(failures=(\d+)", output)
    if match:
        return int(match.group(1))
    match = re.search(r"FAILED \(errors=(\d+)", output)
    return int(match.group(1)) if match else 0


def test_count(output):
    match = re.search(r"Ran (\d+) tests?", output)
    return int(match.group(1)) if match else 0
