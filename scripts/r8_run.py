"""One bounded r8 attempt on top of a finished r7 run. No network or GPU side effects at import time.

The r7 volume is only read. Everything r8 makes goes to its own folder, and the finished model is
committed there before any scoring starts, because scoring takes longest and may hit the time limit.
"""
import json
import os
import sys
import time

from scripts.r7_checkpoint import digest, latest, parts, verified, write_json
from scripts.r7_run import LENGTHS, REVISION, TASKS, execute

SECONDS = 120 * 60  # r7 needed 66 minutes for data, training and both models' scores up to GSM8K
INPUTS = ("r7_joint_train", "r7_joint_val", "agent_eval")


def link(path, target):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_symlink():
        path.symlink_to(target, target_is_directory=True)


def check_r7(r7_root):
    """r8 is only comparable with a finished r7 that trained on the same files."""
    inputs = json.loads((r7_root / "inputs.json").read_text())
    if inputs["hf"] != REVISION:
        raise ValueError("r7 used another Hugging Face revision")
    meta = latest(r7_root / "checkpoints")
    if not meta or not meta["finished"]:
        raise RuntimeError("r7 has no finished checkpoint")
    return inputs


def prune(ckpt, steps):
    """Keep the two newest verified snapshots."""
    for old in ckpt.glob("ready_*.json"):
        step = old.stem.removeprefix("ready_")
        if len(steps) >= 2 and step.isdecimal() and int(step) < steps[-2]:
            old.unlink()
            for name in parts(int(step)):
                (ckpt / name).unlink(missing_ok=True)


def read(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def summary(root, r7_root):
    """All scores that exist so far. A missing score stays missing, never zero."""
    work = root / "r8"
    out = {"intent": {}, "r8": {}, "r6_r7": (read(r7_root / "scores.json") or {}).get("results", {}), "notes": []}
    for tag in ("r6", "r7", "r8"):
        rows = read(work / f"intent_d24-sft-{tag}.json")
        if rows:
            out["intent"][tag] = {mode: dict({k: sum(r[k] for r in rows if r["mode"] == mode) for k in ("intent", "valid", "correct")},
                                             total=sum(r["mode"] == mode for r in rows)) for mode in ("normal", "thinking")}
    samples = (read(r7_root / "scores.json") or {}).get("samples", {})
    for name in ("probes", "agent", *TASKS):
        data = read(work / f"{name}_d24-sft-r8.json")
        if not data:
            continue
        if name in TASKS:
            out["r8"][name] = data[name]
            if name in samples and samples[name] != data["samples"][name]:
                out["notes"].append(f"{name} used other questions than r7: do not compare")
        else:
            out["r8"].update({name: data["passed"], name + "_total": data["total"]})
    for row in (read(work / "recall_d24-sft-r8.json") or {}).get("results", []):
        out["r8"][f"recall_{row['length']}"] = row["correct"]
    expected = {"probes", "agent", *TASKS, *(f"recall_{n}" for n in LENGTHS)}
    out["missing"] = sorted(expected - set(out["r8"])) + [f"intent {t}" for t in ("r6", "r7", "r8") if t not in out["intent"]]
    return out


def pipeline(root, base, r7_root, commit, revision, deadline, python=sys.executable, device="cuda"):
    inputs = check_r7(r7_root)
    ckpt, work = root / "checkpoints", root / "r8"
    ckpt.mkdir(parents=True, exist_ok=True)
    work.mkdir(exist_ok=True)
    link(base / "r8", work)
    link(base / "chatsft_checkpoints/d24-sft-r8", ckpt)
    link(base / "chatsft_checkpoints/d24-sft-r7", r7_root / "checkpoints")
    env = dict(os.environ, NANOCHAT_BASE_DIR=str(base), WORK=str(base / "r7"), PY=python, NPROC="1", SEQ_LEN="16384", EXTRA="",
               HF_REVISION=REVISION, HF_REPO="ManmohanSharma/nanochat-d24", SKIP_WEIGHTS="0", SOURCE="sft", MAX_PROBLEMS="400",
               PYTHONUNBUFFERED="1", TORCHINDUCTOR_COMPILE_THREADS="2")
    status = {"revision": revision, "r7": inputs["revision"], "hf": REVISION, "deadline": deadline, "stage": "start"}
    steps, last = [], 0

    def record(state):
        write_json(root / "status.json", dict(status, state=state, updated=time.time()))
        commit()

    def pulse():
        nonlocal last
        if status["stage"] == "train":
            for marker in sorted(ckpt.glob("ready_*.json")):
                if steps and marker.name <= f"ready_{steps[-1]:06d}.json":
                    continue
                meta = verified(marker)
                if meta:
                    steps.append(meta["step"])
                    status["snapshot"] = marker.name
                    record("running")
                    prune(ckpt, steps)
        if time.time() - last >= 60:
            record("running")
            last = time.time()

    def run(stage, script, step, **extra):
        status["stage"] = stage
        print(f"r8 {stage} ({int(deadline - time.time())} seconds remaining)", flush=True)
        record("running")
        execute(["bash", f"runs/{script}.sh", step], dict(env, **extra), root / f"{stage}.log", deadline - 90, pulse)

    try:
        run("data_r7", "sft_r7", "data")
        for name in INPUTS:
            if digest(base / "r7" / f"{name}.jsonl") != inputs[name]:
                raise ValueError(f"{name} differs from the file r7 trained on")
        run("data_r8", "sft_r8", "data")
        meta = latest(ckpt)
        if not meta or not meta["finished"]:
            extra = f"--save-every=25 --device-type={device}"
            if meta:
                steps.append(meta["step"])
                extra += f" --resume-step={meta['step']}"
            run("train", "sft_r8", "train", EXTRA=extra)
            pulse()
            meta = latest(ckpt)
        if not meta or not meta["finished"]:
            raise RuntimeError("Missing final checkpoint")
        status["trained"] = {"step": meta["step"], "checkpoint": digest(ckpt / f"ready_{meta['step']:06d}.json"), "validation": meta["validation"]}
        try:
            run("eval", "sft_r8", "eval")
        finally:
            write_json(root / "comparison.json", summary(root, r7_root))
        record("completed")
        return summary(root, r7_root)
    except BaseException as exc:
        status["error"] = str(exc)[:500]
        # The model is safe once "trained" is set: only scores are missing, and a new attempt picks them up
        record("timeout" if isinstance(exc, TimeoutError) else "failed")
        raise
