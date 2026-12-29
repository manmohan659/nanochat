"""
Where was general knowledge lost? Scores old and new checkpoints on the same ARC-Easy,
ARC-Challenge and MMLU questions (400 each) with scripts/diagnose_mc.py, on one L4 GPU.

  modal run --detach modal/diagnose.py          # start; keeps running if the laptop sleeps
  modal run modal/diagnose.py --check-only      # only the CPU import check, no GPU
  modal run modal/diagnose.py --fetch           # later: download results and print the table, no GPU

Every start runs the CPU import check first, so a missing package can no longer cost GPU time.

Hard limits: one container, no retries, a 50 minute function timeout, and an absolute deadline
that a restart after preemption cannot extend. At list prices that is at most about $0.90.
Each checkpoint's result is saved to the volume `samosachaat-diagnose` as soon as it is scored,
so a stop loses only the checkpoint in progress. Rerunning skips checkpoints already scored.
Nothing here touches the live app, the r7 job or Hugging Face uploads.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import modal

REPO = Path(__file__).resolve().parents[1] if modal.is_local() else Path("/repo")
TIMEOUT = 50 * 60
GPU = "L4"
VENV_PYTHON = "/repo/.venv/bin/python"  # uv installs here; Modal's own Python cannot see it (see scripts/diagnose_job.py)

app = modal.App("samosachaat-diagnose")
results = modal.Volume.from_name("samosachaat-diagnose", create_if_missing=True)
r7_volume = modal.Volume.from_name("samosachaat-r7", create_if_missing=True)
image = modal.Image.debian_slim(python_version="3.12").apt_install("build-essential", "git").pip_install("uv==0.9.18")
if modal.is_local():
    image = (image.workdir("/repo")
             .add_local_file(REPO / "pyproject.toml", "/repo/pyproject.toml", copy=True)
             .add_local_file(REPO / "uv.lock", "/repo/uv.lock", copy=True)
             .run_commands("uv sync --frozen --extra gpu --no-dev --python 3.12 --no-install-project"))
    for folder in ("scripts", "nanochat", "tasks"):
        image = image.add_local_dir(REPO / folder, f"/repo/{folder}", ignore=["**/__pycache__/**"])


@app.function(image=image, cpu=2, memory=4096, timeout=10 * 60, retries=0, max_containers=1)
def check():
    """No GPU: prove the scoring environment imports before any GPU time is paid for."""
    subprocess.run([VENV_PYTHON, "-m", "scripts.diagnose_job", "--check"], cwd=REPO, check=True)


@app.function(image=image, gpu=GPU, cpu=4, memory=16384, timeout=TIMEOUT, retries=0, max_containers=1,
              volumes={"/results": results, "/r7": r7_volume.read_only()},
              secrets=[modal.Secret.from_name("huggingface")])
def diagnose(deadline: float, count: int, only: list):
    # A restart after preemption gets a fresh timeout, so also stop at the absolute deadline
    remaining = deadline - time.time()
    if remaining <= 60:
        raise TimeoutError("Deadline already passed")
    env = dict(os.environ, NANOCHAT_BASE_DIR="/tmp/nanochat", PYTHONUNBUFFERED="1")
    proc = subprocess.Popen([VENV_PYTHON, "-m", "scripts.diagnose_job", "--deadline", str(deadline),
                             "--count", str(count), "--only", ",".join(only), "--results", "/results", "--r7-root", "/r7"],
                            cwd=REPO, env=env)
    try:
        while proc.poll() is None:
            if time.time() > deadline - 30:
                proc.kill()
                break
            time.sleep(10)
            results.commit()  # save each finished checkpoint as it lands
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        results.commit()
    status = Path("/results/status.json")
    return json.loads(status.read_text()) if status.exists() else {"error": f"worker exit code {proc.returncode}"}


def table(reports):
    lines = ["| Checkpoint | Task | chat | letter (5-shot) | cloze (per byte) | letters picked, letter method |", "|---|---|---|---|---|---|"]
    for r in reports:
        for task, methods in r["tasks"].items():
            cell = lambda m: f"{methods[m]['passed']}/{methods[m]['total']}" if m in methods else "not run"
            lines.append(f"| {r['name']} | {task} | {cell('chat')} | {cell('letter')} | {cell('cloze')} | {methods['letter']['picked']} |")
    return "\n".join(lines)


@app.local_entrypoint()
def main(fetch: bool = False, check_only: bool = False, count: int = 400, only: str = ""):
    folder = REPO / "evals" / "diagnose" / "results"
    if check_only or not fetch:
        check.remote()  # costs a cent or two of CPU; stops here before any GPU if an import is missing
        print("Environment check passed.", flush=True)
    if check_only:
        return
    if not fetch:
        names = [n for n in only.split(",") if n]
        call = diagnose.spawn(time.time() + TIMEOUT - 60, count, names)
        print(f"Started {call.object_id}. Results are saved to the Modal volume samosachaat-diagnose as each checkpoint finishes.", flush=True)
        print(call.get(timeout=TIMEOUT + 300))
    folder.mkdir(parents=True, exist_ok=True)
    reports = []
    for entry in results.listdir("/"):
        data = b"".join(results.read_file(entry.path))
        (folder / Path(entry.path).name).write_bytes(data)
        if entry.path.endswith(".json") and not entry.path.endswith("status.json"):
            reports.append(json.loads(data))
    sys.path.insert(0, str(REPO))
    from scripts.diagnose_job import CHECKPOINTS
    order = [c[0] for c in CHECKPOINTS]
    reports.sort(key=lambda r: order.index(r["name"]) if r.get("name") in order else 99)
    text = table(reports)
    (folder / "table.md").write_text(text + "\n")
    print(text)
    print(f"\nSaved to {folder}")
