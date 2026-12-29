"""
Run the serving baseline for the deployed checkpoint on Modal, on the same GPU type
and packages as production. Results are written to evals/serving_baseline/ locally.

  modal run modal/baseline.py --trial        # a few items per benchmark, to see speed and cost
  modal run modal/baseline.py                # the full baseline
  modal run modal/baseline.py --pretrain     # also scan the 18 GB of pretraining shards for overlap

Rerunning the same command resumes an interrupted run. The live app is not touched.
"""
import json
import os
import subprocess
import sys

import modal

HERE = os.path.dirname(os.path.abspath(__file__))
IN_CONTAINER = not modal.is_local()
REPO = "/repo" if IN_CONTAINER else os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "modal"))
import serve  # noqa: E402  production image, volume, GPU type and model names

TRAINING_DATA_REPO = "ManmohanSharma/nanochat-d24-training-data"

app = modal.App("samosachaat-baseline")
image = serve.inference_image  # exactly the production packages
if not IN_CONTAINER:
    for folder in ("modal", "nanochat", "scripts", "tasks", "evals/serving_baseline", "services/chat-api/src/routes"):
        image = image.add_local_dir(os.path.join(REPO, folder), f"/repo/{folder}", ignore=["**/__pycache__/**"])
results_volume = modal.Volume.from_name("samosachaat-evals", create_if_missing=True)


def prepare():
    """Add the one package production lacks, then switch to the repository copy."""
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "datasets==5.2.0"], check=True)
    sys.path.insert(0, REPO)
    os.chdir(REPO)


@app.function(image=image, cpu=8, memory=16384, timeout=6 * 3600, volumes={"/results": results_volume},
              secrets=[modal.Secret.from_name(serve.HF_SECRET_NAME)], ephemeral_disk=524288)
def overlap(name: str, pretrain: bool) -> dict:
    prepare()
    from huggingface_hub import snapshot_download
    from scripts import check_overlap
    token = os.environ.get("HF_TOKEN")
    folder = snapshot_download(serve.MODEL_REPO, allow_patterns=["datasets/**/*.jsonl", "datasets/*.jsonl"], token=token)
    jsonl = check_overlap.glob.glob(f"{folder}/datasets/**/*.jsonl", recursive=True)
    parquet = []
    if pretrain:
        folder = snapshot_download(TRAINING_DATA_REPO, repo_type="dataset", allow_patterns=["*.parquet", "**/*.parquet"], token=token)
        parquet = check_overlap.glob.glob(f"{folder}/**/*.parquet", recursive=True)
    report = check_overlap.run(f"/results/{name}.overlap.json", sorted(jsonl), sorted(parquet), workers=8)
    results_volume.commit()
    return report


# No secrets here: this container executes code written by the model (HumanEval).
@app.function(image=image, gpu=serve.GPU_TYPE, timeout=24 * 3600,
              volumes={"/weights": serve.volume.read_only(), "/results": results_volume})
def baseline(name: str, git: dict, limit: int, max_minutes: float) -> tuple[dict, str]:
    prepare()
    from scripts import serving_baseline
    out = f"/results/{name}.json"
    summary = serving_baseline.run(
        weights_root="/weights", out=out, sizes=serving_baseline.parse_sizes("", limit), git=git,
        max_minutes=max_minutes, overlap_path=f"/results/{name}.overlap.json", on_progress=results_volume.commit)
    results_volume.commit()
    with open(out + "l", encoding="utf-8") as f:
        return summary, f.read()


@app.local_entrypoint()
def main(trial: bool = False, pretrain: bool = False, max_minutes: float = 600):
    def git(*args):
        return subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True, check=True).stdout.strip()
    state = {"commit": git("rev-parse", "HEAD"), "uncommitted_changes": bool(git("status", "--porcelain", "--untracked-files=no"))}
    if state["uncommitted_changes"]:
        raise SystemExit("Commit your changes first, so the result can be traced to a commit.")
    name = f"{serve.MODEL_TAG}-{state['commit'][:8]}" + ("-trial" if trial else "")
    report = overlap.remote(name, pretrain)
    summary, replies = baseline.remote(name, state, 5 if trial else 0, max_minutes)
    folder = os.path.join(REPO, "evals", "serving_baseline", "results")
    os.makedirs(folder, exist_ok=True)
    for suffix, text in ((".json", json.dumps(summary, indent=2) + "\n"), (".jsonl", replies),
                         (".overlap.json", json.dumps(report, indent=2) + "\n")):
        with open(os.path.join(folder, name + suffix), "w", encoding="utf-8") as f:
            f.write(text)
    sys.path.insert(0, REPO)
    from scripts.serving_baseline import print_table
    print_table(summary)
    print(f"\nSaved {folder}/{name}.json")
