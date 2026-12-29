"""One bounded attempt. No network or GPU side effects at import time."""
import hashlib
import json
import os
import signal
import subprocess
import sys
import time

from scripts.r7_checkpoint import digest, latest, parts, verified, write_json

SECONDS = 180 * 60
REVISION = "33279b77a6b3582ef206287d1e91101118d66b58"
TASKS = ("ARC-Easy", "ARC-Challenge", "MMLU", "GSM8K")
LENGTHS = (2000, 4000, 8000, 14000)


def claim_attempt(claims, revision, attempt, now):
    """Reserve overlapping wall-clock slots across separate Modal apps, even on different commits."""
    key = f"{revision}/{attempt}"
    if claims.get(key) is not None:
        raise SystemExit("Already submitted. Inspect existing run before any separately approved recovery.")
    if attempt > 1:
        previous = claims.get(f"{revision}/{attempt-1}")
        if not previous or now <= previous + 600:
            raise SystemExit("Previous attempt missing or still within budget and shutdown window")
    deadline = now + SECONDS
    # Ten-minute buckets expire naturally as the clock advances. Never delete another
    # launcher's lock. A disconnect while reserving fails closed before GPU dispatch.
    for slot in range(now // 600, deadline // 600 + 1):
        if not claims.put(f"slot/{slot}", key, skip_if_exists=True):
            raise SystemExit("An R7 run has already reserved this window. Inspect the existing app.")
    if not claims.put(key, deadline, skip_if_exists=True):
        raise SystemExit("Attempt already reserved")
    return deadline


def benchmark_sample(rows):
    """Hash ordered test questions and labels, including the shuffled choice order."""
    h = hashlib.sha256()
    for row in rows:
        h.update(json.dumps(row, sort_keys=True, allow_nan=False).encode() + b"\n")
    return {"count": len(rows), "sha256": h.hexdigest()}


def check_sample(saved, task, sample):
    if sample["count"] != 400 or len(sample["sha256"]) != 64:
        raise ValueError(f"Expected exactly 400 questions for {task}")
    if saved.setdefault(task, sample) != sample:
        raise ValueError(f"Different evaluation samples for {task}")


def execute(cmd, env, log, deadline, pulse):
    if time.time() >= deadline:
        raise TimeoutError("Attempt budget exhausted")
    with log.open("ab") as out:
        proc = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        try:
            while True:
                remaining = deadline - time.time()
                if remaining <= 0:
                    raise TimeoutError("Attempt budget exhausted")
                try:
                    code = proc.wait(timeout=min(10, remaining))
                except subprocess.TimeoutExpired:
                    pulse()
                    continue
                if code:
                    raise subprocess.CalledProcessError(code, cmd)
                return
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()


def comparison(meta, results):
    """Metrics in original units. Missing pairs are never counted as zero."""
    pairs = {}
    for key, value in results.items():
        if key.startswith("r6/") and "r7/" + key[3:] in results:
            other = results["r7/" + key[3:]]
            pairs[key[3:]] = {"r6": value, "r7": other, "delta": round(other - value, 8)}
    curve = meta["validation"]
    end = curve[str(meta["step"])]
    checks = {"validation_bpb": end < curve["0"], "external_33": None}
    if "probes" in pairs:
        checks["probes"] = pairs["probes"]["r7"] == 10
    for task in TASKS:
        if task in pairs:
            checks[task] = pairs[task]["delta"] >= -0.05
    for length in (2000, 8000, 14000):
        key = f"recall_{length}"
        if key in pairs:
            checks[key] = pairs[key]["delta"] >= (0 if length == 2000 else 3)
    return {"step": meta["step"], "validation_bpb": curve, "pairs": pairs, "checks": checks,
            "decision": "failed" if False in checks.values() else "pending",
            "notes": "Held-out fractions, probes /10, recall /10, agent counts /100. "
                     "R6 above 4096 is extrapolation. Engine triggers only special-token tools. "
                     "External 33 probes unavailable. No serving or promotion decision."}


def evaluate(root, base, meta, run, commit):
    scores = root / "scores.json"
    saved = json.loads(scores.read_text()) if scores.exists() else {}
    # The verified marker binds all three files, including the actual weights.
    checkpoint = digest(root / "checkpoints" / f"ready_{meta['step']:06d}.json")
    if saved.get("checkpoint") != checkpoint:
        saved = {"checkpoint": checkpoint, "results": {}, "samples": {}}

    def report():
        return dict(comparison(meta, results), checkpoint=checkpoint, samples=saved["samples"])

    results = saved["results"]
    # Finish both sides of a pair before progressing to the next benchmark.
    for task in ("probes", "agent", "recall", *TASKS):
        for version, step in (("r6", 754), ("r7", meta["step"])):
            tag = "d24-sft-" + version
            prefix = version + "/"
            key = prefix + task
            keys = [key + f"_{n}" for n in LENGTHS] if task == "recall" else [key]
            if all(k in results for k in keys):
                continue
            out = base / "result.json"
            out.unlink(missing_ok=True)
            args = ["--tag", tag, "--step", str(step)]
            if task == "probes":
                cmd = ["scripts.eval_suite_v2"]
            elif task == "agent":
                cmd = ["scripts.eval_agent", *args, "--tasks", str(base / "r7/agent_eval.jsonl")]
            elif task == "recall":
                cmd = ["scripts.context_recall_eval", *args, "--out", str(out)]
            else:
                cmd = ["scripts.chat_eval", "-i", "sft", "-g", tag, "-s", str(step), "-a", task, "-x", "400"]
            recovery = {}
            if task in saved["samples"]:
                recovery["R7_EXPECTED_SAMPLE"] = saved["samples"][task]["sha256"]
            if task == "GSM8K":
                recovery["R7_PROGRESS"] = str(root / f"{version}-GSM8K-{checkpoint}.json")
            run(version + "-" + task, [sys.executable, "-m", *cmd], TAG=tag, STEP=str(step),
                SOURCE="sft", WITH_TOOLS="1", R7_METRICS=str(out), **recovery)
            data = json.loads(out.read_text())
            if task == "recall":
                if [(r["length"], r["total"]) for r in data["results"]] != [(n, 10) for n in LENGTHS]:
                    raise ValueError("Incomplete recall results")
                for row in data["results"]:
                    if not 0 <= row["correct"] <= row["total"]:
                        raise ValueError("Invalid recall score")
                    results[f'{key}_{row["length"]}'] = row["correct"]
                write_json(root / f"{version}-recall.json", data)
            elif task in TASKS:
                check_sample(saved["samples"], task, data["samples"][task])
                if not 0 <= data[task] <= 1:
                    raise ValueError("Invalid held-out score")
                results[key] = data[task]
            else:
                total = data.pop("total")
                if total != (10 if task == "probes" else 100):
                    raise ValueError("Unexpected evaluation size")
                if "passed" not in data or any(type(value) is not int or not 0 <= value <= total for value in data.values()):
                    raise ValueError("Invalid evaluation score")
                results[key] = data.pop("passed")
                results.update({prefix + k: v for k, v in data.items()})
            write_json(scores, saved)
            write_json(root / "comparison.json", report())
            commit()
    # Restore the report if preempted after persisting the last score.
    final = report()
    write_json(root / "comparison.json", final)
    commit()
    return final


def pipeline(root, base, commit, revision, deadline, attempt, python=sys.executable):
    root.mkdir(parents=True, exist_ok=True)
    ckpt = root / "checkpoints"
    ckpt.mkdir(exist_ok=True)
    link = base / "chatsft_checkpoints/d24-sft-r7"
    link.parent.mkdir(parents=True, exist_ok=True)
    if not link.is_symlink():
        link.symlink_to(ckpt, target_is_directory=True)
    status = {"revision": revision, "hf": REVISION, "deadline": deadline, "attempt": attempt}
    env = dict(os.environ, NANOCHAT_BASE_DIR=str(base), WORK=str(base / "r7"), PY=python,
               NPROC="1", SEQ_LEN="16384", EXTRA="", HF_REVISION=REVISION, PYTHONUNBUFFERED="1",
               HF_REPO="ManmohanSharma/nanochat-d24", SKIP_WEIGHTS="0", TORCHINDUCTOR_COMPILE_THREADS="2")
    last = 0

    def record(state):
        write_json(root / "status.json", dict(status, state=state, updated=time.time()))
        commit()

    valid_steps = []

    def pulse():
        nonlocal last
        if status["stage"] == "train":
            for marker in sorted(ckpt.glob("ready_*.json")):
                if valid_steps and marker.name <= f"ready_{valid_steps[-1]:06d}.json":
                    continue
                meta = verified(marker)
                if not meta:
                    continue
                valid_steps.append(meta["step"])
                status["snapshot"] = marker.name
                write_json(root / "validation.json", meta["validation"])
                record("running")
                last = time.time()
                # Only delete generations older than two verified, committed snapshots.
                if len(valid_steps) >= 2:
                    for old in ckpt.glob("ready_*.json"):
                        step = old.stem.removeprefix("ready_")
                        if step.isdecimal() and len(step) == 6 and int(step) < valid_steps[-2]:
                            old.unlink()
                            for name in parts(int(step)):
                                (ckpt / name).unlink(missing_ok=True)
        if time.time() - last >= 60:
            record("running")
            last = time.time()

    def run(stage, cmd, **extra):
        status["stage"] = stage
        print(f"R7 {stage} ({int(deadline-time.time())} seconds remaining)", flush=True)
        record("running")
        if cmd[0] == sys.executable:
            cmd[0] = python
        execute(cmd, dict(env, **extra), root / (stage + ".log"), deadline - 90, pulse)

    try:
        manifest = root / "inputs.json"
        run("data", ["bash", "runs/sft_r7.sh", "data"])
        inputs = {"revision": revision, "hf": REVISION}
        for name in ("r7_joint_train", "r7_joint_val", "agent_eval"):
            inputs[name] = digest(base / "r7" / (name + ".jsonl"))
        if manifest.exists() and inputs != json.loads(manifest.read_text()):
            raise ValueError("Training inputs changed")
        write_json(manifest, inputs)
        meta = latest(ckpt)
        if meta:
            valid_steps.append(meta["step"])
            status["snapshot"] = f"ready_{meta['step']:06d}.json"
        if not meta or not meta["finished"]:
            extra = "--save-every=25 --device-type=cuda"
            if meta:
                extra += f' --resume-step={meta["step"]}'
            run("train", ["bash", "runs/sft_r7.sh", "train"], EXTRA=extra)
            pulse()
            meta = latest(ckpt)
        if not meta or not meta["finished"] or meta["step"] < 1:
            raise RuntimeError("Missing final checkpoint")
        write_json(root / "validation.json", meta["validation"])
        report = evaluate(root, base, meta, run, commit)
        record("completed")
        return report
    except BaseException as exc:
        status["error"] = str(exc)[:500]
        record("timeout" if isinstance(exc, TimeoutError) else "failed")
        raise
