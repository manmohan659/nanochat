"""Which scores of a next-round run are finished, and reusing r6's scores from an earlier run.

r6 does not change between rounds, so its scores from an earlier run on the same questions are
copied instead of paid for again. A GSM8K file with fewer outcomes than its count is unfinished:
scripts/eval_gsm8k_items.py resumes it from where it stopped.
"""
import json
import shutil
from pathlib import Path

R6_SCORES = ("r6_mc.json", "r6_gsm8k.json")


def finished(path: Path, job: str) -> bool:
    if not path.exists():
        return False
    if job != "gsm8k":
        return True
    saved = json.loads(path.read_text())
    return len(saved.get("outcomes", [])) >= saved.get("count", 0)


def reuse_r6(source_evals: Path, target_evals: Path) -> dict:
    """Copy r6's scores that the target run does not have yet. Returns what was copied, with counts."""
    target_evals.mkdir(parents=True, exist_ok=True)
    copied = {}
    for name in R6_SCORES:
        src, dst = source_evals / name, target_evals / name
        if src.exists() and not dst.exists():
            saved = json.loads(src.read_text())
            if (saved.get("tag"), saved.get("step")) != ("d24-sft-r6", 754):
                raise ValueError(f"{src} is not r6's scores")
            shutil.copyfile(src, dst)
            copied[name] = f"{saved['total']} of {saved['count']} questions" if "outcomes" in saved else "complete"
    return copied
