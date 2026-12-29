"""Detached single-H100 r8 training and scoring. Costs money: see docs/answer-formats.md before launch.

  modal run --detach modal/r8.py --r7 <full r7 commit> --approve-minutes 120

Closing the laptop does not stop it, and it ends by itself at the deadline.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import modal

REPO = Path(__file__).resolve().parents[1] if modal.is_local() else Path("/repo")
sys.path.insert(0, str(REPO))
from scripts.r7_run import claim_attempt
from scripts.r8_run import SECONDS, pipeline

app = modal.App("samosachaat-r8")
volume = modal.Volume.from_name("samosachaat-r8", create_if_missing=True)
r7_volume = modal.Volume.from_name("samosachaat-r7")
# The same claims as r7, so the two jobs can never be paid for at the same time by accident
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
              volumes={"/runs": volume, "/r7": r7_volume.read_only()})
def train(revision: str, r7: str, deadline: int, attempt: int):
    os.chdir(REPO)
    if claims.get(f"r8-{revision}/{attempt}") != deadline or not 90 < deadline - time.time() <= SECONDS:
        raise TimeoutError("Expired approval")
    volume.reload()
    root = Path("/runs") / revision
    status = root / "status.json"
    if status.exists() and json.loads(status.read_text())["state"] == "completed":
        return json.loads((root / "comparison.json").read_text())
    return pipeline(root, Path("/tmp/nanochat"), Path("/r7") / r7, volume.commit, revision, deadline, python="/repo/.venv/bin/python")


@app.local_entrypoint()
def main(r7: str, approve_minutes: int = 0, attempt: int = 1):
    if approve_minutes != SECONDS // 60 or attempt < 1:
        raise SystemExit(f"This spends money. Pass --approve-minutes {SECONDS // 60} to approve one attempt")
    if len(r7) != 40:
        raise SystemExit("--r7 needs the full 40-character commit of the r7 run")

    def git(*args):
        return subprocess.check_output(["git", "-C", str(REPO), *args], text=True).strip()

    if git("status", "--porcelain"):
        raise SystemExit("Commit changes before launch")
    names = {entry.path.strip("/").split("/")[-1] for entry in r7_volume.listdir(f"/{r7}")}
    if not {"inputs.json", "checkpoints"} <= names:
        raise SystemExit("That r7 run is not on the samosachaat-r7 volume")
    revision = git("rev-parse", "HEAD")
    deadline = claim_attempt(claims, "r8-" + revision, attempt, int(time.time()))
    print(f"Run {revision}/{attempt}, UTC deadline {deadline}")
    print(json.dumps(train.remote(revision, r7, deadline, attempt), indent=2))
