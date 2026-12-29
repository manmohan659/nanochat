"""Detached single-H100 training + evaluation. See docs/r7-training.md before launch."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import modal

REPO = Path(__file__).resolve().parents[1] if modal.is_local() else Path("/repo")
sys.path.insert(0, str(REPO))
from scripts.r7_run import SECONDS, claim_attempt, pipeline

app = modal.App("samosachaat-r7")
volume = modal.Volume.from_name("samosachaat-r7", create_if_missing=True)
claims = modal.Dict.from_name("samosachaat-r7-claims", create_if_missing=True)
image = modal.Image.debian_slim(python_version="3.12").apt_install("build-essential", "git").pip_install("uv==0.9.18")
if modal.is_local():
    image = (image.workdir("/repo")
             .add_local_file(REPO / "pyproject.toml", "/repo/pyproject.toml", copy=True)
             .add_local_file(REPO / "uv.lock", "/repo/uv.lock", copy=True)
             .run_commands("uv sync --frozen --extra gpu --no-dev --python 3.12 --no-install-project"))
    for folder in ("modal", "scripts", "nanochat", "tasks", "runs"):
        image = image.add_local_dir(REPO / folder, f"/repo/{folder}", ignore=["**/__pycache__/**"])


@app.function(image=image, gpu="H100", cpu=(4, 4), memory=(32768, 32768), timeout=SECONDS,
              startup_timeout=600, max_containers=1, retries=0, scaledown_window=2,
              volumes={"/runs": volume})
def train(revision: str, deadline: int, attempt: int):
    os.chdir(REPO)
    if claims.get(f"{revision}/{attempt}") != deadline or not 90 < deadline - time.time() <= SECONDS:
        raise TimeoutError("Expired approval")
    volume.reload()
    root = Path("/runs") / revision
    status = root / "status.json"
    if status.exists():
        previous = json.loads(status.read_text())
        if previous["state"] == "completed":
            return json.loads((root / "comparison.json").read_text())
        if previous["attempt"] > attempt:
            raise RuntimeError("Superseded attempt")
    return pipeline(root, Path("/tmp/nanochat"), volume.commit, revision, deadline, attempt,
                    python="/repo/.venv/bin/python")


@app.local_entrypoint()
def main(approve_minutes: int = 0, attempt: int = 1):
    if approve_minutes != SECONDS // 60 or attempt < 1:
        raise SystemExit("Requires explicit approval of one 180 minute attempt")

    def git(*args):
        return subprocess.check_output(["git", "-C", str(REPO), *args], text=True).strip()

    if git("status", "--porcelain"):
        raise SystemExit("Commit changes before launch")
    revision = git("rev-parse", "HEAD")
    deadline = claim_attempt(claims, revision, attempt, int(time.time()))
    print(f"Run {revision}/{attempt}, UTC deadline {deadline}")
    print(json.dumps(train.remote(revision, deadline, attempt), indent=2))
