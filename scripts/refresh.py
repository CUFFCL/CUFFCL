"""Refresh the statistics images on the `output` branch.

main holds the README, the badges and these scripts and only changes when a
person edits them. The changing files (stats.json and the three statistics
SVGs) live on the `output` branch, which always consists of exactly one
commit: each refresh replaces it instead of adding history.

Steps:
  1. load the current `output` branch into .output/ (the last good statistics)
  2. collect new statistics (keeps old values for any section that fails)
  3. render the SVGs into .output/
  4. if anything changed, replace `output` with a single new commit

Usage:  python scripts/refresh.py            (collect, render, publish)
        python scripts/refresh.py --no-push  (collect and render only)
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".output"
BRANCH = "output"
NOTE = (
    "# Generated statistics\n\n"
    "Written by `scripts/refresh.py` on the main branch. This branch always has a single\n"
    "commit that is replaced on every refresh. Do not edit it by hand.\n"
)


def git(*args: str, env: dict | None = None, check: bool = True, binary: bool = False):
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, env=env, check=False)
    if check and result.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {result.stderr.decode(errors='replace').strip()[:200]}")
    return result.stdout if binary else result.stdout.decode().strip()


def load_previous() -> str | None:
    """Fill .output/ from the remote output branch; return its tree id."""
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    fetched = subprocess.run(["git", "fetch", "--quiet", "--depth=1", "origin", BRANCH],
                             cwd=ROOT, capture_output=True, check=False)
    if fetched.returncode != 0:
        print("[refresh] no output branch yet; starting empty")
        return None
    data = git("archive", "--format=zip", "FETCH_HEAD", binary=True)
    zipfile.ZipFile(io.BytesIO(data)).extractall(OUT)
    return git("rev-parse", "FETCH_HEAD^{tree}")


def run(script: str) -> None:
    env = {**os.environ, "PROFILE_OUTPUT_DIR": str(OUT), "PROFILE_STATS_FILE": str(OUT / "stats.json")}
    code = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT, env=env).returncode
    if code != 0:
        raise SystemExit(f"[refresh] {script} failed ({code}); output branch left unchanged")


def build_tree() -> str:
    (OUT / "README.md").write_text(NOTE, encoding="utf-8", newline="\n")
    index = ROOT / ".git" / "refresh-index"
    index.unlink(missing_ok=True)
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}
    git("--work-tree", str(OUT), "add", "--all", ".", env=env)
    tree = git("write-tree", env=env)
    index.unlink(missing_ok=True)
    return tree


def publish(tree: str) -> None:
    commit = git("commit-tree", tree, "-m", "Update statistics")
    git("push", "--quiet", "--force", "origin", f"{commit}:refs/heads/{BRANCH}")
    print(f"[refresh] output branch replaced with {commit[:7]}")


def main() -> int:
    push = "--no-push" not in sys.argv
    previous_tree = load_previous()
    run("collect.py")
    run("render.py")
    tree = build_tree()
    if tree == previous_tree:
        print("[refresh] statistics unchanged; nothing to publish")
        return 0
    if push:
        publish(tree)
    else:
        print("[refresh] changes rendered into .output/ (not pushed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
