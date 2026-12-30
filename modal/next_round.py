"""
The next SFT round (docs/next-round-draft.md) as one detached, capped Modal job. Costs money.

  modal run --detach modal/next_round.py --start march --approve-dollars 9   # from the March chat model
  modal run --detach modal/next_round.py --start cpt16k --approve-dollars 9  # from the 16K base model
  modal run modal/next_round.py --start march --fetch                        # later: scores and gate, no GPU

Pick --start from modal/diagnose.py's result (table in docs/next-round-draft.md).
Stages, each with its own timeout and all bound by one absolute deadline 3 hours after launch:
  1. data (CPU only, 40 min cap): build the mix, remove every row that contains a test question
  2. train (one H100, 60 min cap): snapshots every 100 updates to the volume, resumes after a restart
  3. evals (L4s, 3 calls in parallel, 45 min cap each): the new model and r6 on the same questions
  4. gate: paired comparison with r6 (scripts/next_round_gate.py), written to gate.json
Nothing is uploaded to Hugging Face and nothing is deployed. Results stay on volume samosachaat-next.
"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import modal

REPO = Path(__file__).resolve().parents[1] if modal.is_local() else Path("/repo")
sys.path.insert(0, str(REPO))

HF_REPO = "ManmohanSharma/nanochat-d24"
HF_REVISION = "33279b77a6b3582ef206287d1e91101118d66b58"
REUSE_R6_FROM = "march-f2193cb3ec6e"  # r6's scores from this earlier run on the same questions are reused
TOTAL_SECONDS = 180 * 60          # must equal scripts/r7_run.SECONDS: launches share r7/r8's time slots
DATA_SECONDS, TRAIN_SECONDS, EVAL_SECONDS = 40 * 60, 60 * 60, 45 * 60
OUTPUT_TAG = "d24-sft-next"
# Worst case at list prices if every stage runs to its cap (see docs/next-round-draft.md)
CAP_DOLLARS = round(DATA_SECONDS * (8 * 0.0000131 + 32 * 0.00000222)
                    + TRAIN_SECONDS * (0.001192 + 4 * 0.0000131 + 32 * 0.00000222)
                    + 3 * EVAL_SECONDS * (0.000206 + 4 * 0.0000131 + 16 * 0.00000222)
                    + TOTAL_SECONDS * 0.125 * 0.0000131 + 0.5, 2)  # + image builds and the conductor

STARTS = {  # how each starting point is trained
    "march": dict(source="sft", hf_dir="chatsft_checkpoints/d24", step=484, seq_len=4096,
                  flags=["--init-lr-frac=0.2"]),
    "cpt16k": dict(source="base", hf_dir="base_checkpoints/d24-cpt-16k", step=1200, seq_len=16384,
                   # its own learning rates were the tiny ones of context extension, so set SFT's explicitly
                   flags=["--init-lr-frac=0.8", "--embedding-lr=0.3", "--unembedding-lr=0.004", "--matrix-lr=0.02"]),
    "base": dict(source="base", hf_dir="base_checkpoints/d24", step=5568, seq_len=4096,
                 flags=["--init-lr-frac=0.8"]),
}

app = modal.App("samosachaat-next-round")
volume = modal.Volume.from_name("samosachaat-next", create_if_missing=True)
claims = modal.Dict.from_name("samosachaat-r7-claims", create_if_missing=True)
hf_secret = modal.Secret.from_name("huggingface")
image = modal.Image.debian_slim(python_version="3.12").apt_install("build-essential", "git").pip_install("uv==0.9.18")
if modal.is_local():
    image = (image.workdir("/repo")
             .add_local_file(REPO / "pyproject.toml", "/repo/pyproject.toml", copy=True)
             .add_local_file(REPO / "uv.lock", "/repo/uv.lock", copy=True)
             .run_commands("uv sync --frozen --extra gpu --no-dev --python 3.12 --no-install-project")
             # The function bodies run on the image's own Python, which needs this for downloads.
             # Everything that imports torch runs as a subprocess of the uv environment (PY below).
             .pip_install("huggingface_hub==0.34.4"))
    # modal/ holds the stand-alone loader (_load.py and friends) that scripts/context_recall_eval.py imports
    for folder in ("scripts", "nanochat", "tasks", "evals/serving_baseline", "modal"):
        image = image.add_local_dir(REPO / folder, f"/repo/{folder}", ignore=["**/__pycache__/**"])
PY = "/repo/.venv/bin/python"
BASE = Path("/tmp/nanochat")


def stop_at(deadline):
    """End the container at the absolute deadline, also after a restart that got a fresh timeout."""
    threading.Timer(max(1.0, deadline - time.time()), lambda: os._exit(3)).start()


def setup(run):
    os.chdir(REPO)
    os.environ["NANOCHAT_BASE_DIR"] = str(BASE)
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    root = Path("/vol") / run
    root.mkdir(parents=True, exist_ok=True)
    (BASE / "tokenizer").mkdir(parents=True, exist_ok=True)
    for name in ("tokenizer.pkl", "token_bytes.pt"):
        fetch(f"tokenizer/{name}", BASE / "tokenizer" / name)
    return root


def fetch(hf_path, target: Path):
    from huggingface_hub import hf_hub_download
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(hf_hub_download(HF_REPO, hf_path, revision=HF_REVISION, token=os.environ.get("HF_TOKEN")))


def status(root, **fields):
    path = root / "status.json"
    data = json.loads(path.read_text()) if path.exists() else {}
    data.update(fields, updated=time.time())
    path.write_text(json.dumps(data, indent=1))
    volume.commit()


def execute(cmd, log: Path, env=None):
    print("+", " ".join(cmd), flush=True)
    with log.open("ab") as out:
        subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT, env={**os.environ, **(env or {})}, check=True)


@app.function(image=image, cpu=8, memory=32768, timeout=DATA_SECONDS, retries=0, max_containers=1,
              volumes={"/vol": volume}, secrets=[hf_secret])
def data(run: str, start: str, deadline: float):
    stop_at(deadline)
    root = setup(run)
    if (root / "data" / "data_report.json").exists():
        return json.loads((root / "data" / "data_report.json").read_text())
    status(root, stage="data")
    work = Path("/tmp/work")
    execute([PY, "-m", "scripts.next_round_data", "--work", str(work), "--seq-len", str(STARTS[start]["seq_len"]),
             "--workers", "8"], root / "data.log")
    (root / "data").mkdir(exist_ok=True)
    for name in ("next_train.jsonl", "next_val.jsonl", "agent_eval.jsonl", "data_report.json"):
        (root / "data" / name).write_bytes((work / name).read_bytes())
    volume.commit()
    return json.loads((work / "data_report.json").read_text())


@app.function(image=image, gpu="H100", cpu=4, memory=32768, timeout=TRAIN_SECONDS, retries=0, max_containers=1,
              volumes={"/vol": volume}, secrets=[hf_secret])
def train(run: str, start: str, deadline: float, num_iterations: int):
    from scripts.r7_checkpoint import latest, parts
    stop_at(deadline)
    root = setup(run)
    volume.reload()
    ckpt = root / "checkpoints"
    ckpt.mkdir(exist_ok=True)
    done = latest(ckpt)
    if done and done["finished"]:
        return done["step"]
    status(root, stage="train")
    cfg = STARTS[start]
    init = BASE / "base_checkpoints" / "next-init"
    for name in (f"model_{cfg['step']:06d}.pt", f"meta_{cfg['step']:06d}.json"):
        fetch(f"{cfg['hf_dir']}/{name}", init / name)
    out = BASE / "chatsft_checkpoints" / OUTPUT_TAG
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        out.symlink_to(ckpt, target_is_directory=True)
    seq = cfg["seq_len"]
    cmd = [PY, "-m", "scripts.chat_sft", "--run=dummy", "--model-tag=next-init", f"--model-step={cfg['step']}",
           f"--output-tag={OUTPUT_TAG}", "--tool-markers=special", "--load-optimizer=0", "--device-type=cuda",
           f"--max-seq-len={seq}", f"--device-batch-size={16384 // seq}", "--total-batch-size=131072",
           "--warmdown-ratio=0.5", "--eval-every=50", "--eval-tokens=2097152", "--chatcore-every=-1",
           "--save-every=100", f"--num-iterations={num_iterations}",
           "--smoltalk-rows=0", "--spelling-epochs=0", "--identity-epochs=0", "--mmlu-epochs=0", "--gsm8k-epochs=0",
           "--builtin-val=0", f"--extra-train-jsonl={root}/data/next_train.jsonl",
           f"--extra-val-jsonl={root}/data/next_val.jsonl", *cfg["flags"]]
    if done:
        cmd.append(f"--resume-step={done['step']}")

    def prune():  # keep the two newest snapshots: each is about 9 GB. A marker is written only after its files
        while True:
            time.sleep(60)
            for marker in sorted(ckpt.glob("ready_*.json"))[:-2]:
                step = int(marker.stem.removeprefix("ready_"))
                marker.unlink(missing_ok=True)
                for name in parts(step):
                    (ckpt / name).unlink(missing_ok=True)
            volume.commit()
    threading.Thread(target=prune, daemon=True).start()
    execute(cmd, root / "train.log")
    final = latest(ckpt)
    if not final or not final["finished"]:
        raise RuntimeError("training ended without a finished checkpoint")
    status(root, stage="trained", step=final["step"], validation=final.get("validation"))
    return final["step"]


@app.function(image=image, gpu="L4", cpu=4, memory=16384, timeout=EVAL_SECONDS, retries=0, max_containers=3,
              volumes={"/vol": volume}, secrets=[hf_secret])
def evaluate(run: str, model: str, step: int, jobs: list, deadline: float):
    from scripts.next_round_reuse import finished
    stop_at(deadline)
    root = setup(run)
    volume.reload()
    evals = root / "evals"
    evals.mkdir(exist_ok=True)
    if model == "r6":
        tag = "d24-sft-r6"
        for name in ("model_000754.pt", "meta_000754.json"):
            fetch(f"chatsft_checkpoints/{tag}/{name}", BASE / "chatsft_checkpoints" / tag / name)
    else:
        tag = OUTPUT_TAG
        link = BASE / "chatsft_checkpoints" / tag
        link.parent.mkdir(parents=True, exist_ok=True)
        if not link.exists():
            link.symlink_to(root / "checkpoints", target_is_directory=True)
    env = dict(TAG=tag, STEP=str(step), SOURCE="sft", WITH_TOOLS="1")
    done = {}
    for job in jobs:
        out = evals / f"{model}_{job}.json"
        if finished(out, job):
            done[job] = "already scored"
            continue
        try:
            if job == "mc":
                execute([PY, "-m", "scripts.diagnose_mc", "--source", "sft", "--tag", tag, "--step", str(step), "--out", str(out)], evals / f"{model}_mc.log")
            elif job == "gsm8k":
                execute([PY, "-m", "scripts.eval_gsm8k_items", "--tag", tag, "--step", str(step), "--out", str(out)], evals / f"{model}_gsm8k.log")
            elif job == "probes":
                execute([PY, "-m", "scripts.eval_suite_v2"], evals / f"{model}_probes.log", dict(env, R7_METRICS=str(out)))
            elif job == "extra":
                execute([PY, "-m", "scripts.eval_suite_v2"], evals / f"{model}_extra.log", dict(env, R7_METRICS=str(out), EVAL_SUITE_SET="next"))
            elif job == "agent":
                execute([PY, "-m", "scripts.eval_agent", "--tag", tag, "--step", str(step), "--tasks", str(root / "data" / "agent_eval.jsonl")],
                        evals / f"{model}_agent.log", dict(env, R7_METRICS=str(out)))
            elif job == "recall":
                execute([PY, "-m", "scripts.context_recall_eval", "--tag", tag, "--step", str(step), "--lengths", "2000", "4000", "8000", "14000",
                         "--out", str(out)], evals / f"{model}_recall.log")
            done[job] = "scored"
        except Exception as exc:  # one failed test must not stop the others
            done[job] = f"failed: {exc!s:.300}"
        volume.commit()
    return done


def read(path: Path):
    return json.loads(path.read_text()) if path.exists() else None


def gate(root):
    from scripts.next_round_gate import decide
    e = root / "evals"
    recall = read(e / "new_recall.json")
    skills = {"probes": (read(e / "new_probes.json") or {}).get("passed"),
              "agent": (read(e / "new_agent.json") or {}).get("agent_joint"),
              "extra_probes": read(e / "new_extra.json"),
              "recall_2000": next((r["correct"] for r in (recall or {}).get("results", []) if r["length"] == 2000), None)}
    result = decide(read(e / "new_mc.json"), read(e / "r6_mc.json"), read(e / "new_gsm8k.json"), read(e / "r6_gsm8k.json"), skills)
    (root / "gate.json").write_text(json.dumps(result, indent=1))
    return result


@app.function(image=image, cpu=0.125, memory=1024, timeout=TOTAL_SECONDS, retries=0, max_containers=1,
              volumes={"/vol": volume})
def conduct(run: str, start: str, deadline: float, reuse_r6_from: str = ""):
    """Runs the stages in order inside Modal, so a sleeping laptop cannot strand a later stage."""
    stop_at(deadline)
    os.chdir(REPO)
    root = Path("/vol") / run
    root.mkdir(parents=True, exist_ok=True)
    try:
        report = data.remote(run, start, min(deadline, time.time() + DATA_SECONDS))
        step = train.remote(run, start, min(deadline, time.time() + TRAIN_SECONDS), report["num_iterations"])
        if reuse_r6_from and reuse_r6_from != run:
            from scripts.next_round_reuse import reuse_r6
            volume.reload()
            status(root, reused_r6=reuse_r6(Path("/vol") / reuse_r6_from / "evals", root / "evals"), reused_r6_from=reuse_r6_from)
        eval_deadline = min(deadline, time.time() + EVAL_SECONDS)
        calls = [evaluate.spawn(run, "new", step, ["mc", "probes", "extra", "agent", "recall"], eval_deadline),
                 evaluate.spawn(run, "new", step, ["gsm8k"], eval_deadline),
                 evaluate.spawn(run, "r6", 754, ["mc", "gsm8k"], eval_deadline)]
        outcomes = []
        for call in calls:
            try:
                outcomes.append(call.get(timeout=max(60, eval_deadline - time.time() + 120)))
            except Exception as exc:
                outcomes.append(f"failed: {exc!s:.300}")
        volume.reload()
        result = gate(root)
        status(root, stage="finished", step=step, evals=outcomes, decision=result["decision"])
        return result
    except Exception as exc:
        status(root, stage="failed", error=f"{exc!s:.500}")
        raise


@app.local_entrypoint()
def main(start: str = "", approve_dollars: float = 0, fetch: bool = False, run: str = "", reuse_r6_from: str = REUSE_R6_FROM):
    if start not in STARTS:
        raise SystemExit(f"--start must be one of {', '.join(STARTS)}")

    def git(*args):
        return subprocess.check_output(["git", "-C", str(REPO), *args], text=True).strip()

    revision = git("rev-parse", "HEAD")
    run = run or f"{start}-{revision[:12]}"
    if fetch:
        folder = REPO / "evals" / "next_round" / "results" / run
        folder.mkdir(parents=True, exist_ok=True)
        for entry in volume.listdir(f"/{run}", recursive=True):
            name = entry.path.split(f"{run}/", 1)[-1]
            if entry.type == modal.volume.FileEntryType.FILE and not name.endswith((".pt", "next_train.jsonl")):
                target = folder / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b"".join(volume.read_file(entry.path)))
        print((folder / "gate.json").read_text() if (folder / "gate.json").exists() else "No gate yet: see status.json")
        print(f"Saved to {folder}")
        return
    if approve_dollars < CAP_DOLLARS:
        raise SystemExit(f"This spends money: at most ${CAP_DOLLARS} at list prices. Pass --approve-dollars {CAP_DOLLARS:g} or more")
    if git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("Commit changes before launch, so the result can be traced to a commit")
    from scripts.r7_run import SECONDS, claim_attempt
    assert SECONDS == TOTAL_SECONDS
    deadline = claim_attempt(claims, "next-" + run, 1, int(time.time()))  # refuses if r7, r8 or this run holds the window
    call = conduct.spawn(run, start, deadline, reuse_r6_from)
    print(f"Started run {run} ({call.object_id}). Ends by itself by {time.strftime('%H:%M UTC', time.gmtime(deadline))}.")
    print(f"Progress: modal volume get samosachaat-next /{run}/status.json -")
    print(f"Results:  modal run modal/next_round.py --start {start} --fetch")
    # Waiting keeps the app alive without --detach; with --detach it also survives the laptop sleeping
    print(json.dumps(call.get(timeout=TOTAL_SECONDS + 300), indent=1))
