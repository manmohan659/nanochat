"""
Worker for modal/diagnose.py. It runs inside the image's uv environment (/repo/.venv), where torch,
datasets and huggingface_hub are installed. Modal's own Python cannot see that environment, so
modal/diagnose.py starts this file with /repo/.venv/bin/python, the same route modal/r7.py uses.

  python -m scripts.diagnose_job --check                       # imports only, no download, no GPU
  python -m scripts.diagnose_job --deadline T --count 400 --results /results [--only r6,base]
"""
import argparse
import json
import os
import time
from pathlib import Path

HF_REPO = "ManmohanSharma/nanochat-d24"
HF_REVISION = "33279b77a6b3582ef206287d1e91101118d66b58"  # the revision the r7 run pinned
R7_RUN = "65f2c3e6e31540631f93ff74571c66a665332d6d"       # folder of Codex's r7 run on samosachaat-r7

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


def check():
    """Fail fast, before any GPU is paid for, if an import the scoring needs is missing."""
    import datasets  # noqa: F401
    import huggingface_hub  # noqa: F401
    import torch
    import nanochat.checkpoint_manager  # noqa: F401
    import scripts.diagnose_mc  # noqa: F401
    print(f"imports ok: torch {torch.__version__}, cuda build {torch.version.cuda}", flush=True)


def is_protected(real: Path, r7_root) -> bool:
    """True for files on a mounted volume. Modal resolves a mount such as /r7 to /__modal/volumes/...,
    so compare resolved paths, and keep anything under /__modal as well."""
    roots = [Path(os.path.realpath(r7_root)), Path("/__modal")]
    return any(real == root or root in real.parents for root in roots)


def fetch_files(base: Path, source: str, tag: str, step: int, origin: str, r7_root: Path) -> bool:
    from huggingface_hub import hf_hub_download
    sub = "base_checkpoints" if source == "base" else "chatsft_checkpoints"
    folder = base / sub / tag
    folder.mkdir(parents=True, exist_ok=True)
    for name in (f"model_{step:06d}.pt", f"meta_{step:06d}.json"):
        if (folder / name).exists():
            continue
        if origin == "r7":
            src = r7_root / R7_RUN / "checkpoints" / name
            if not src.exists():
                print(f"Skipping {tag}: {src} not found", flush=True)
                return False
            (folder / name).symlink_to(src)
        else:
            path = hf_hub_download(HF_REPO, f"{sub}/{tag}/{name}", revision=HF_REVISION, token=os.environ.get("HF_TOKEN"))
            (folder / name).symlink_to(path)
    return True


def score(deadline: float, count: int, only: list, results: Path, r7_root: Path) -> dict:
    from huggingface_hub import hf_hub_download
    from scripts.diagnose_mc import run
    base = Path(os.environ.setdefault("NANOCHAT_BASE_DIR", "/tmp/nanochat"))
    (base / "tokenizer").mkdir(parents=True, exist_ok=True)
    for name in ("tokenizer.pkl", "token_bytes.pt"):
        target = base / "tokenizer" / name
        if not target.exists():
            target.symlink_to(hf_hub_download(HF_REPO, f"tokenizer/{name}", revision=HF_REVISION, token=os.environ.get("HF_TOKEN")))
    done = {}
    for name, source, tag, step, origin in CHECKPOINTS:
        if only and name not in only:
            continue
        out = results / f"{name}.json"
        if out.exists():
            done[name] = "already scored"
            continue
        if time.time() > deadline - 6 * 60:
            done[name] = "skipped: not enough time left"
            continue
        try:
            if not fetch_files(base, source, tag, step, origin, r7_root):
                done[name] = "skipped: files not found"
                continue
            report = run(source, tag, step, str(out), count=count)
            report["name"] = name
            out.write_text(json.dumps(report))
            done[name] = "scored"
        except Exception as exc:  # one bad checkpoint must not stop the others
            done[name] = f"failed: {exc!s:.300}"
            print(f"{name} failed: {exc!r}", flush=True)
        print(f"{name}: {done[name]}", flush=True)
        # Free the disk: Hugging Face cache files are 4 GB each. Never touch the r7 volume.
        for path in list((base / "base_checkpoints").glob("*/*.pt")) + list((base / "chatsft_checkpoints").glob("*/*.pt")):
            real = Path(os.path.realpath(path))
            if is_protected(real, r7_root):
                continue
            try:
                real.unlink(missing_ok=True)
            except OSError as exc:  # never let cleanup stop the run before status.json is written
                print(f"could not delete {real}: {exc!r}", flush=True)
    (results / "status.json").write_text(json.dumps({"finished": time.time(), "checkpoints": done}, indent=1))
    return done


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--deadline", type=float)
    parser.add_argument("--count", type=int, default=400)
    parser.add_argument("--only", default="")
    parser.add_argument("--results", default="/results")
    parser.add_argument("--r7-root", default="/r7")
    args = parser.parse_args()
    if args.check:
        check()
    else:
        print(json.dumps(score(args.deadline, args.count, [n for n in args.only.split(",") if n],
                               Path(args.results), Path(args.r7_root))), flush=True)
