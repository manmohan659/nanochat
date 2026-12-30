"""Fixes from the shortened next round (run march-f2193cb3ec6e), tested without a GPU or Modal."""
import ast
import json
import re
from pathlib import Path

import pytest

from scripts.next_round_reuse import finished, reuse_r6

ROOT = Path(__file__).resolve().parents[1]


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def r6_gsm8k(n, count=400):
    return {"tag": "d24-sft-r6", "step": 754, "count": count, "outcomes": [0] * n, "passed": 0, "total": n}


def test_partial_gsm8k_is_not_finished_so_it_resumes(tmp_path):
    assert not finished(tmp_path / "missing.json", "mc")
    write(tmp_path / "g.json", r6_gsm8k(140))
    assert not finished(tmp_path / "g.json", "gsm8k")  # 140 of 400: eval_gsm8k_items picks up at 141
    write(tmp_path / "g.json", r6_gsm8k(400))
    assert finished(tmp_path / "g.json", "gsm8k")
    write(tmp_path / "mc.json", {"tag": "d24-sft-r6", "step": 754})
    assert finished(tmp_path / "mc.json", "mc")


def test_r6_scores_are_copied_once_and_never_overwrite(tmp_path):
    old, new = tmp_path / "old" / "evals", tmp_path / "new" / "evals"
    write(old / "r6_mc.json", {"tag": "d24-sft-r6", "step": 754, "tasks": {}})
    write(old / "r6_gsm8k.json", r6_gsm8k(140))
    write(old / "new_mc.json", {"tag": "d24-sft-next", "step": 96})  # the old model's scores stay behind
    copied = reuse_r6(old, new)
    assert copied == {"r6_mc.json": "complete", "r6_gsm8k.json": "140 of 400 questions"}
    assert sorted(p.name for p in new.iterdir()) == ["r6_gsm8k.json", "r6_mc.json"]
    write(new / "r6_gsm8k.json", r6_gsm8k(300))
    assert reuse_r6(old, new) == {}  # a newer file in the target run wins
    assert len(json.loads((new / "r6_gsm8k.json").read_text())["outcomes"]) == 300


def test_scores_of_another_model_are_refused(tmp_path):
    old = tmp_path / "old"
    write(old / "r6_mc.json", {"tag": "d24-sft-next", "step": 96})
    with pytest.raises(ValueError):
        reuse_r6(old, tmp_path / "new")


def test_reuse_missing_source_copies_nothing(tmp_path):
    assert reuse_r6(tmp_path / "nothing", tmp_path / "new") == {}


def modal_imports(path):
    tree = ast.parse(path.read_text())
    return {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("_") and not n.module.startswith("__")}


def test_recall_eval_helpers_are_in_the_next_round_image():
    # The shortened run crashed with "No module named '_load'": modal/ was not in the image.
    src = (ROOT / "modal" / "next_round.py").read_text()
    folders = re.search(r'for folder in \(([^)]*)\):', src).group(1)
    assert '"modal"' in folders
    needed, todo = set(), {"context_recall_eval"}
    path_of = lambda m: ROOT / ("scripts" if m == "context_recall_eval" else "modal") / f"{m}.py"
    while todo:
        module = todo.pop()
        for dep in modal_imports(path_of(module)) - needed:
            assert path_of(dep).exists(), f"{dep}.py missing from modal/"
            needed.add(dep)
            todo.add(dep)
    assert {"_load", "_recall", "_tokenizer", "_model"} <= needed


def test_next_round_wires_the_reuse():
    src = (ROOT / "modal" / "next_round.py").read_text()
    assert 'REUSE_R6_FROM = "march-f2193cb3ec6e"' in src
    assert "if finished(out, job):" in src
    assert "conduct.spawn(run, start, deadline, reuse_r6_from)" in src
