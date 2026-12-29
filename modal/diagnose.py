"""
Where was general knowledge lost? Scores old and new checkpoints on the same ARC-Easy,
ARC-Challenge and MMLU questions (400 each) with scripts/diagnose_mc.py, on one L4 GPU.

  modal run --detach modal/diagnose.py          # start; keeps running if the laptop sleeps
  modal run modal/diagnose.py --fetch           # later: download results and print the table, no GPU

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
HF_REPO = "ManmohanSharma/nanochat-d24"
HF_REVISION = "33279b77a6b3582ef206287d1e91101118d66b58"  # the revision the r7 run pinned
R7_RUN = "65f2c3e6e31540631f93ff74571c66a665332d6d"       # folder of Codex's r7 run on samosachaat-r7
TIMEOUT = 50 * 60
GPU = "L4"

# (name, source, tag, step, where the files come from). In this order: the first two answer the main question.
CHECKPOINTS = [
    ("march-chat", "sft", "d24", 484, "hf"),           # March chat model, trained with MMLU x3 and GSM8K x4
    ("r6", "sft", "d24-sft-r6", 754, "hf"),            # live model
    ("base", "base", "d24", 5568, "hf"),               # pretraining only
    ("cpt-16k", "base", "d24-cpt-16k", 1200, "hf"),    # continued pretraining, extended to 16K
    ("r5", "sft", "d24-sft-r5", 831, "hf"),
    ("r4", "sft", "d24-sft-r4", 759, "hf"),
    ("r7", "sft", "d24-sft-r7", 147, "r7"),            # Codex's run, read from its volume
]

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


def fetch_files(base: Path, source: str, tag: str, step: int, origin: str) -> bool:
    from huggingface_hub import hf_hub_download
    folder = base / ("base_checkpoints" if source == "base" else "chatsft_checkpoints") / tag
    folder.mkdir(parents=True, exist_ok=True)
    names = [f"model_{step:06d}.pt", f"meta_{step:06d}.json"]
    for name in names:
        if (folder / name).exists():
            continue
        if origin == "r7":
            src = Path("/r7") / R7_RUN / "checkpoints" / name
            if not src.exists():
                print(f"Skipping {tag}: {src} not found", flush=True)
                return False
            (folder / name).symlink_to(src)
        else:
            sub = "base_checkpoints" if source == "base" else "chatsft_checkpoints"
            path = hf_hub_download(HF_REPO, f"{sub}/{tag}/{name}", revision=HF_REVISION, token=os.environ.get("HF_TOKEN"))
            (folder / name).symlink_to(path)
    return True


@app.function(image=image, gpu=GPU, cpu=4, memory=16384, timeout=TIMEOUT, retries=0, max_containers=1,
              volumes={"/results": results, "/r7": r7_volume.read_only()},
              secrets=[modal.Secret.from_name("huggingface")])
def diagnose(deadline: float, count: int, only: list):
    import threading
    from huggingface_hub import hf_hub_download
    # A restart after preemption gets a fresh timeout, so also stop at the absolute deadline
    threading.Timer(max(1.0, deadline - time.time()), lambda: os._exit(3)).start()
    base = Path("/tmp/nanochat")
    os.environ["NANOCHAT_BASE_DIR"] = str(base)
    os.chdir(REPO)
    sys.path.insert(0, str(REPO))
    (base / "tokenizer").mkdir(parents=True, exist_ok=True)
    for name in ("tokenizer.pkl", "token_bytes.pt"):
        target = base / "tokenizer" / name
        if not target.exists():
            target.symlink_to(hf_hub_download(HF_REPO, f"tokenizer/{name}", revision=HF_REVISION, token=os.environ.get("HF_TOKEN")))
    from scripts.diagnose_mc import run
    done = {}
    for name, source, tag, step, origin in CHECKPOINTS:
        if only and name not in only:
            continue
        out = Path("/results") / f"{name}.json"
        if out.exists():
            done[name] = "already scored"
            continue
        if time.time() > deadline - 6 * 60:
            done[name] = "skipped: not enough time left"
            continue
        try:
            if not fetch_files(base, source, tag, step, origin):
                done[name] = "skipped: files not found"
                continue
            report = run(source, tag, step, str(out), count=count)
            report["name"] = name
            out.write_text(json.dumps(report))
            done[name] = "scored"
        except Exception as exc:  # one bad checkpoint must not stop the others
            done[name] = f"failed: {exc!s:.300}"
            print(f"{name} failed: {exc!r}", flush=True)
        results.commit()
        # Free the disk: Hugging Face cache files are 4 GB each
        for path in (base / "base_checkpoints").glob("*/*.pt"):
            Path(os.path.realpath(path)).unlink(missing_ok=True)
        for path in (base / "chatsft_checkpoints").glob("*/*.pt"):
            if "/r7/" not in os.path.realpath(path):
                Path(os.path.realpath(path)).unlink(missing_ok=True)
    (Path("/results") / "status.json").write_text(json.dumps({"finished": time.time(), "checkpoints": done}, indent=1))
    results.commit()
    return done


def table(reports):
    lines = ["| Checkpoint | Task | chat | letter (5-shot) | cloze (per byte) | letters picked, letter method |", "|---|---|---|---|---|---|"]
    for r in reports:
        for task, methods in r["tasks"].items():
            cell = lambda m: f"{methods[m]['passed']}/{methods[m]['total']}" if m in methods else "not run"
            lines.append(f"| {r['name']} | {task} | {cell('chat')} | {cell('letter')} | {cell('cloze')} | {methods['letter']['picked']} |")
    return "\n".join(lines)


@app.local_entrypoint()
def main(fetch: bool = False, count: int = 400, only: str = ""):
    folder = REPO / "evals" / "diagnose" / "results"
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
    order = [c[0] for c in CHECKPOINTS]
    reports.sort(key=lambda r: order.index(r["name"]) if r.get("name") in order else 99)
    text = table(reports)
    (folder / "table.md").write_text(text + "\n")
    print(text)
    print(f"\nSaved to {folder}")
